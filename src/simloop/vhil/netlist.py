"""Resolve a Wokwi diagram into the signals the vHIL harness drives and observes.

Supports the nine EmbedBench component types on an Arduino Mega. Resistors in
EmbedBench diagrams are unconnected, so wires are treated as ideal.
"""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from typing import Any

GND = ("const", 0)
VCC = ("const", 1)
_ANALOG_BASE = 54
SR_FIELDS = ("DS", "SHCP", "STCP", "MR", "OE")

Source = tuple  # ("pin", n) | ("sr", index, bit) | ("const", 0|1) | ("q7s", index)


def mega_pin(name: str) -> int | None:
    if re.fullmatch(r"\d+", name):
        return int(name)
    match = re.fullmatch(r"A(\d+)", name)
    return _ANALOG_BASE + int(match.group(1)) if match else None


class _UnionFind:
    def __init__(self) -> None:
        self.parent: dict[str, str] = {}

    def find(self, x: str) -> str:
        self.parent.setdefault(x, x)
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[ra] = rb


@dataclass
class Component:
    id: str
    type: str
    attrs: dict[str, Any]
    pins: dict[str, Source | None] = field(default_factory=dict)


@dataclass
class Button:
    id: str
    pin: int | None          # MCU pin affected by the button
    pressed_level: int | None  # level driven onto the pin while pressed


@dataclass
class Potentiometer:
    id: str
    pin: int | None          # MCU analog pin on the wiper
    inverted: bool           # VCC and GND swapped
    powered: bool


@dataclass
class Circuit:
    board: str
    components: dict[str, Component]
    buttons: dict[str, Button]
    pots: dict[str, Potentiometer]
    shift_registers: list[str]
    sr_config: str
    problems: list[str]

    def of_type(self, kind: str) -> list[Component]:
        return [c for c in self.components.values() if c.type == kind]


def parse_diagram(diagram: str | dict) -> dict:
    data = ast.literal_eval(diagram) if isinstance(diagram, str) else diagram
    if "parts" not in data:
        if len(data) != 1:
            raise ValueError("Expected a single board diagram")
        data = next(iter(data.values()))
    return data


def build_circuit(diagram: str | dict) -> Circuit:
    data = parse_diagram(diagram)
    parts = {p["id"]: p for p in data["parts"]}
    types = {pid: p["type"].replace("wokwi-", "") for pid, p in parts.items()}
    boards = [pid for pid, t in types.items() if t.startswith("arduino-")]
    if len(boards) != 1 or types[boards[0]] != "arduino-mega":
        raise ValueError("Only single Arduino Mega diagrams are supported")
    board = boards[0]
    problems: list[str] = []

    uf = _UnionFind()
    for conn in data.get("connections", []):
        a, b = conn[0], conn[1]
        for endpoint in (a, b):
            part = endpoint.split(":", 1)[0]
            if part not in parts:
                problems.append(f"connection references unknown part: {endpoint}")
        uf.union(a, b)
    # Internal connections: button contact pairs; all board grounds / supplies.
    for pid, t in types.items():
        if t == "pushbutton":
            uf.union(f"{pid}:1.l", f"{pid}:1.r")
            uf.union(f"{pid}:2.l", f"{pid}:2.r")
        if t == "7segment":
            uf.union(f"{pid}:COM.1", f"{pid}:COM.2")
    nets: dict[str, set[str]] = {}
    for node in list(uf.parent):
        nets.setdefault(uf.find(node), set()).add(node)

    def net_of(node: str) -> set[str]:
        return nets.get(uf.find(node), {node})

    srs = sorted((pid for pid, t in types.items() if t == "74hc595"), key=lambda p: list(parts).index(p))
    sr_index = {pid: i for i, pid in enumerate(srs)}

    def resolve(node: str) -> Source | None:
        """The driver of the net containing node."""
        drivers: list[Source] = []
        for member in net_of(node):
            part, _, pin = member.partition(":")
            if part == board:
                if pin.startswith("GND"):
                    drivers.append(GND)
                elif pin in ("5V", "3.3V", "VIN", "IOREF"):
                    drivers.append(VCC)
                elif (n := mega_pin(pin)) is not None:
                    drivers.append(("pin", n))
            elif part in sr_index:
                if re.fullmatch(r"Q[0-7]", pin):
                    drivers.append(("sr", sr_index[part], int(pin[1])))
                elif pin == "Q7S":
                    drivers.append(("q7s", sr_index[part]))
        unique = list(dict.fromkeys(drivers))
        if len(unique) > 1:
            problems.append(f"net with {node} has several drivers: {unique}")
            # Prefer a hard supply, then a pin.
            for kind in ("const", "pin", "sr", "q7s"):
                for d in unique:
                    if d[0] == kind:
                        return d
        return unique[0] if unique else None

    components: dict[str, Component] = {}
    buttons: dict[str, Button] = {}
    pots: dict[str, Potentiometer] = {}
    pin_names = {
        "led": ["A", "C"],
        "rgb-led": ["R", "G", "B", "COM"],
        "7segment": ["A", "B", "C", "D", "E", "F", "G", "DP", "COM.1"],
        "led-bar-graph": [f"{k}{i}" for i in range(1, 11) for k in ("A", "C")],
        "servo": ["PWM", "V+", "GND"],
    }
    for pid, t in types.items():
        attrs = dict(parts[pid].get("attrs", {}))
        if t in pin_names:
            comp = Component(pid, t, attrs)
            for pin in pin_names[t]:
                comp.pins[pin] = resolve(f"{pid}:{pin}")
            components[pid] = comp
        elif t == "pushbutton":
            sides = [resolve(f"{pid}:1.l"), resolve(f"{pid}:2.r")]
            pin = next((s[1] for s in sides if s and s[0] == "pin"), None)
            level = next((s[1] for s in sides if s and s[0] == "const"), None)
            if pin is None or level is None:
                problems.append(f"button {pid} is not wired between an MCU pin and a supply")
            buttons[pid] = Button(pid, pin, level)
        elif t == "slide-potentiometer":
            sig = resolve(f"{pid}:SIG")
            vcc, gnd = resolve(f"{pid}:VCC"), resolve(f"{pid}:GND")
            pin = sig[1] if sig and sig[0] == "pin" else None
            powered = {vcc, gnd} == {VCC, GND}
            if pin is None or not powered:
                problems.append(f"potentiometer {pid} is not wired to an analog pin and both supplies")
            pots[pid] = Potentiometer(pid, pin, inverted=(vcc == GND and gnd == VCC), powered=powered)

    def sr_field(pid: str, name: str) -> str:
        src = resolve(f"{pid}:{name}")
        if src is None:
            return "x"
        if src[0] == "pin":
            return f"p{src[1]}"
        if src[0] == "const":
            return f"c{src[1]}"
        if src[0] == "q7s":
            return f"s{src[1]}"
        return "x"

    sr_config = ";".join(",".join(sr_field(pid, f) for f in SR_FIELDS) for pid in srs)
    for pid in srs:
        if resolve(f"{pid}:VCC") != VCC or resolve(f"{pid}:GND") != GND:
            problems.append(f"shift register {pid} is not powered")
    return Circuit(board, components, buttons, pots, srs, sr_config, problems)
