"""Drive a vHIL firmware process and observe EmbedBench components in virtual time."""

from __future__ import annotations

import os
import queue
import signal
import subprocess
import threading
from dataclasses import dataclass, field
from pathlib import Path

from simloop.vhil.netlist import Circuit
from simloop.vhil.sandbox import limit_resources, sandboxed_command

POLL_COST_US = 4          # digitalRead / millis() cost on a 16 MHz AVR
SERVO_MIN_US = 544
SERVO_MAX_US = 2400
BUTTON_PRESS_S = 0.15     # EmbedBench's test bot holds a button for 0.15 s
# Wokwi pushbuttons bounce by default: the contact toggles briefly before it
# settles. Deterministic pattern of (delay_us, contact_closed) after the edge.
BOUNCE_PATTERN_US = ((250, False), (250, True), (500, False), (500, True))
SEVSEG_CHARS = {
    (1, 1, 1, 1, 1, 1, 0): "0", (0, 1, 1, 0, 0, 0, 0): "1", (1, 1, 0, 1, 1, 0, 1): "2",
    (1, 1, 1, 1, 0, 0, 1): "3", (0, 1, 1, 0, 0, 1, 1): "4", (1, 0, 1, 1, 0, 1, 1): "5",
    (1, 0, 1, 1, 1, 1, 1): "6", (1, 1, 1, 0, 0, 0, 0): "7", (1, 1, 1, 1, 1, 1, 1): "8",
    (1, 1, 1, 1, 0, 1, 1): "9", (1, 1, 1, 0, 1, 1, 1): "A", (1, 1, 0, 0, 1, 1, 1): "P",
    (1, 0, 0, 1, 1, 1, 1): "E", (0, 0, 0, 0, 0, 0, 0): "",
}


class SimulationError(RuntimeError):
    pass


@dataclass
class PinSnap:
    mode: int
    level: int
    duty: float
    period_us: float


@dataclass
class Snapshot:
    time_us: int
    pins: dict[int, PinSnap] = field(default_factory=dict)
    registers: dict[int, tuple[int, bool]] = field(default_factory=dict)
    serial: str = ""
    frozen: str | None = None


def _parse_snapshot(lines: list[str]) -> Snapshot:
    header = lines[0].split()
    frozen = header[1] if header[0] == "FROZEN" else None
    snap = Snapshot(time_us=int(header[-1]), frozen=frozen)
    for line in lines[1:]:
        parts = line.split()
        if parts[0] == "P":
            snap.pins[int(parts[1])] = PinSnap(int(parts[2]), int(parts[3]), float(parts[4]), float(parts[5]))
        elif parts[0] == "R":
            snap.registers[int(parts[1])] = (int(parts[2]), parts[3] == "1")
        elif parts[0] == "T":
            snap.serial = bytes.fromhex(parts[1]).decode("utf-8", "replace")
    return snap


class Simulation:
    """One firmware run. Times are virtual seconds since reset."""

    def __init__(self, binary: Path, circuit: Circuit, *, wall_timeout_s: float = 20.0, bounce: bool = True) -> None:
        self.circuit = circuit
        self.bounce = bounce
        self.wall_timeout_s = wall_timeout_s
        env = {**os.environ, "VHIL_SR": circuit.sr_config, "VHIL_POLL_COST_US": str(POLL_COST_US),
               "VHIL_FLOATING_LEVEL": "1"}  # Wokwi reads an undriven input HIGH (calibrated on task 2)
        self._proc = subprocess.Popen(
            sandboxed_command(binary), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True, env=env, preexec_fn=limit_resources,
        )
        self._lines: queue.Queue[str | None] = queue.Queue()
        threading.Thread(target=self._pump, daemon=True).start()
        self.now_us = 0
        self.frozen: str | None = None
        self._frozen_snapshot: Snapshot | None = None
        self.serial_log = ""
        self.events: list[dict] = []
        self._pot_values: dict[str, float] = {}
        try:
            first = self._read()
        except TimeoutError:
            # Firmware that never reaches the first sync point (e.g. a loop in a
            # static initializer) is a hang, recorded like any other stall.
            self._handle_hang()
            first = "AT 0" if self.frozen else None
        if first != "AT 0":
            self._fail(f"firmware did not start (got {first!r})")
        # Released buttons, centred potentiometers at reset unless set otherwise.
        for button in circuit.buttons.values():
            self._release_command(button)
        for pot in circuit.pots.values():
            self._pot_values[pot.id] = 0.0
            self._apply_pot(pot.id)

    # ------------------------------------------------------------ process
    def _pump(self) -> None:
        assert self._proc.stdout
        for line in self._proc.stdout:
            self._lines.put(line.rstrip("\n"))
        self._lines.put(None)

    def _read(self, timeout: float | None = None) -> str | None:
        try:
            return self._lines.get(timeout=timeout or self.wall_timeout_s)
        except queue.Empty:
            raise TimeoutError from None

    def _send(self, *commands: str) -> None:
        if self.frozen:
            return
        try:
            assert self._proc.stdin
            self._proc.stdin.write("".join(c + "\n" for c in commands))
            self._proc.stdin.flush()
        except (BrokenPipeError, OSError):
            self._freeze_from_exit()

    def _fail(self, message: str) -> None:
        self.close()
        raise SimulationError(message)

    def _read_block(self, first: str) -> list[str]:
        block = [first]
        while block[-1] != "END":
            line = self._read()
            if line is None:
                break
            block.append(line)
        return block

    def _freeze_from_exit(self) -> None:
        """The process stopped: read a FROZEN report if one was written."""
        while True:
            try:
                line = self._read(timeout=2)
            except TimeoutError:
                line = None
            if line is None:
                break
            if line.startswith("FROZEN"):
                self._frozen_snapshot = _parse_snapshot(self._read_block(line))
                self.frozen = line.split()[1]
                self.serial_log += self._frozen_snapshot.serial
                return
        self.frozen = self.frozen or "exited"
        self._frozen_snapshot = self._frozen_snapshot or Snapshot(self.now_us, frozen="exited")

    def _handle_hang(self) -> None:
        if self._proc.poll() is None:
            self._proc.send_signal(signal.SIGUSR1)
        self._freeze_from_exit()

    # ------------------------------------------------------------ time
    def run_until(self, t_s: float) -> None:
        target = int(round(t_s * 1_000_000))
        if self.frozen or target <= self.now_us:
            self.now_us = max(self.now_us, target)
            return
        self._send(f"RUN {target}")
        while not self.frozen:
            try:
                line = self._read()
            except TimeoutError:
                self._handle_hang()
                break
            if line is None:
                self._freeze_from_exit()
                break
            if line.startswith("AT "):
                self.now_us = int(line.split()[1])
                if self.now_us >= target:
                    break
            elif line.startswith("FROZEN"):
                self._frozen_snapshot = _parse_snapshot(self._read_block(line))
                self.frozen = line.split()[1]
                self.serial_log += self._frozen_snapshot.serial
                break
        self.now_us = max(self.now_us, target)

    def wait(self, seconds: float) -> None:
        self.run_until(self.now_us / 1e6 + seconds)

    def snapshot(self) -> Snapshot:
        if self.frozen:
            assert self._frozen_snapshot is not None
            return self._frozen_snapshot
        self._send("SNAP")
        try:
            line = self._read()
        except TimeoutError:
            self._handle_hang()
            return self.snapshot()
        if line is None or not line.startswith("SNAP"):
            if line and line.startswith("FROZEN"):
                self._frozen_snapshot = _parse_snapshot(self._read_block(line))
                self.frozen = line.split()[1]
            else:
                self._freeze_from_exit()
            return self.snapshot()
        snap = _parse_snapshot(self._read_block(line))
        self.serial_log += snap.serial
        return snap

    def close(self) -> None:
        if self._proc.poll() is None:
            try:
                self._send("QUIT")
                self._proc.wait(timeout=2)
            except (subprocess.TimeoutExpired, OSError):
                self._proc.kill()
                self._proc.wait(timeout=5)

    def __enter__(self) -> "Simulation":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # ------------------------------------------------------------ inputs
    def _release_command(self, button) -> None:
        if button.pin is not None:
            self._send(f"IN {button.pin} 2")

    def _contact(self, button, closed: bool) -> None:
        if closed and button.pin is not None and button.pressed_level is not None:
            self._send(f"IN {button.pin} {button.pressed_level}")
        elif not closed:
            self._release_command(button)

    def _edge(self, button, closed: bool) -> None:
        self._contact(button, closed)
        if self.bounce:
            for delay_us, state in BOUNCE_PATTERN_US:
                self.run_until((self.now_us + delay_us) / 1e6)
                self._contact(button, state if closed else not state)

    def press(self, button_id: str) -> None:
        self.events.append({"t_us": self.now_us, "action": "press", "target": button_id})
        self._edge(self.circuit.buttons[button_id], True)

    def release(self, button_id: str) -> None:
        self.events.append({"t_us": self.now_us, "action": "release", "target": button_id})
        self._edge(self.circuit.buttons[button_id], False)

    def click(self, button_id: str, hold_s: float = BUTTON_PRESS_S) -> None:
        self.press(button_id)
        self.wait(hold_s)
        self.release(button_id)

    def _apply_pot(self, pot_id: str) -> None:
        pot = self.circuit.pots[pot_id]
        value = self._pot_values[pot_id]
        if pot.pin is None:
            return
        frac = (1 - value if pot.inverted else value) if pot.powered else 0.0
        self._send(f"AN {pot.pin} {frac:.6f}")

    def set_pot(self, pot_id: str, value: float) -> None:
        self._pot_values[pot_id] = min(1.0, max(0.0, float(value)))
        self.events.append({"t_us": self.now_us, "action": "set_pot", "target": pot_id, "value": value})
        self._apply_pot(pot_id)

    # ------------------------------------------------------------ outputs
    @staticmethod
    def _level(snap: Snapshot, source) -> float | None:
        """Drive level in [0, 1] of a net source, or None if undriven."""
        if source is None:
            return None
        if source[0] == "const":
            return float(source[1])
        if source[0] == "pin":
            pin = snap.pins.get(source[1])
            if pin is None or pin.mode != 2:  # VHIL_MODE_OUTPUT
                return None
            return pin.duty if pin.duty >= 0 else float(pin.level)
        if source[0] == "sr":
            latch, enabled = snap.registers.get(source[1], (0, False))
            return float((latch >> source[2]) & 1) if enabled else None
        return None

    def _diode(self, snap: Snapshot, anode, cathode) -> float:
        a, c = self._level(snap, anode), self._level(snap, cathode)
        if a is None or c is None:
            return 0.0
        return max(0.0, a - c)

    def led(self, led_id: str, snap: Snapshot | None = None) -> float:
        snap = snap or self.snapshot()
        comp = self.circuit.components[led_id]
        return self._diode(snap, comp.pins["A"], comp.pins["C"])

    def rgb(self, rgb_id: str, snap: Snapshot | None = None) -> tuple[float, float, float]:
        snap = snap or self.snapshot()
        comp = self.circuit.components[rgb_id]
        common_anode = comp.attrs.get("common") == "anode"
        values = []
        for channel in "RGB":
            if common_anode:
                values.append(self._diode(snap, comp.pins["COM"], comp.pins[channel]))
            else:
                values.append(self._diode(snap, comp.pins[channel], comp.pins["COM"]))
        return tuple(values)  # type: ignore[return-value]

    def segments(self, sevseg_id: str, snap: Snapshot | None = None) -> tuple[int, ...]:
        snap = snap or self.snapshot()
        comp = self.circuit.components[sevseg_id]
        common_cathode = comp.attrs.get("common") == "cathode"
        lit = []
        for seg in ("A", "B", "C", "D", "E", "F", "G", "DP"):
            if common_cathode:
                value = self._diode(snap, comp.pins[seg], comp.pins["COM.1"])
            else:
                value = self._diode(snap, comp.pins["COM.1"], comp.pins[seg])
            lit.append(1 if value >= 0.5 else 0)
        return tuple(lit)

    def sevseg(self, sevseg_id: str, snap: Snapshot | None = None) -> str | None:
        """Displayed character ("" when blank, None for an unrecognised pattern)."""
        seg = self.segments(sevseg_id, snap)
        char = SEVSEG_CHARS.get(seg[:7])
        if char is None:
            return None
        return char + ("." if seg[7] else "")

    def bargraph(self, bar_id: str, snap: Snapshot | None = None) -> list[float]:
        snap = snap or self.snapshot()
        comp = self.circuit.components[bar_id]
        return [self._diode(snap, comp.pins[f"A{i}"], comp.pins[f"C{i}"]) for i in range(1, 11)]

    def servo(self, servo_id: str, snap: Snapshot | None = None) -> float | None:
        snap = snap or self.snapshot()
        comp = self.circuit.components[servo_id]
        source = comp.pins["PWM"]
        if source is None or source[0] != "pin":
            return None
        pin = snap.pins.get(source[1])
        if pin is None or pin.duty < 0 or pin.period_us <= 0:
            return None
        pulse = pin.duty * pin.period_us
        angle = (pulse - SERVO_MIN_US) / (SERVO_MAX_US - SERVO_MIN_US) * 180.0
        return min(180.0, max(0.0, angle))

    def serial(self) -> str:
        self.snapshot()
        return self.serial_log
