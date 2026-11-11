"""Executable EmbedBench test scenarios on the vHIL simulator.

A scenario is an ordered list of steps run in one simulation, mirroring the
base paper's test bot: it applies inputs (button clicks held for 0.15 s,
potentiometer positions), advances virtual time, and checks component states.
Each Check belongs to one of the task's numbered test cases; a case passes
when all of its checks pass, giving a per-case list comparable to the base
paper's released Wokwi verdicts.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from simloop.vhil.simulator import BUTTON_PRESS_S, Simulation

# Calibrated thresholds; see experiments/calibrate_evaluator.py.
LED_ON_THRESHOLD = 0.5      # brightness fraction counted as "on"
RGB_TOLERANCE = 0.35        # per-channel tolerance for colour vectors
SERVO_TOLERANCE_DEG = 5.0

COLOURS = {
    "off": (0, 0, 0), "black": (0, 0, 0), "red": (1, 0, 0), "green": (0, 1, 0), "blue": (0, 0, 1),
    "yellow": (1, 1, 0), "cyan": (0, 1, 1), "magenta": (1, 0, 1), "purple": (1, 0, 1), "white": (1, 1, 1),
}


@dataclass
class Wait:
    seconds: float


@dataclass
class At:
    seconds: float              # absolute virtual time since reset


@dataclass
class Click:
    button: str
    times: int = 1
    gap_s: float = 0.15         # release time between repeated clicks
    hold_s: float = BUTTON_PRESS_S


@dataclass
class Press:
    button: str


@dataclass
class Release:
    button: str


@dataclass
class Pot:
    pot: str
    value: float                # 0..1 slider position


@dataclass
class ClickLit:
    """Click the button paired with whichever LED is lit (adaptive test bot step)."""
    pairs: dict[str, str]       # led id -> button id
    wrong: bool = False         # click a button that does not match instead


@dataclass
class Check:
    case: int                   # 1-based test case number
    expect: dict[str, Any] = field(default_factory=dict)
    predicate: Callable[["Observation"], bool] | None = None
    note: str = ""


@dataclass
class Sample:
    """Store an observation for later predicates (e.g. adaptive tests)."""
    name: str


Step = Wait | At | Click | Press | Release | Pot | ClickLit | Check | Sample


class Observation:
    """Component states at one instant, with access to earlier samples."""

    def __init__(self, sim: Simulation, samples: dict[str, "Observation"]) -> None:
        self.sim = sim
        self.snap = sim.snapshot()
        self.time_s = sim.now_us / 1e6
        self.samples = samples

    def led(self, cid: str) -> float:
        return self.sim.led(cid, self.snap)

    def led_on(self, cid: str) -> bool:
        return self.led(cid) >= LED_ON_THRESHOLD

    def rgb(self, cid: str) -> tuple[float, float, float]:
        return self.sim.rgb(cid, self.snap)

    def sevseg(self, cid: str) -> str | None:
        return self.sim.sevseg(cid, self.snap)

    def bar(self, cid: str) -> list[int]:
        return [1 if v >= LED_ON_THRESHOLD else 0 for v in self.sim.bargraph(cid, self.snap)]

    def servo(self, cid: str) -> float | None:
        return self.sim.servo(cid, self.snap)

    def serial(self) -> str:
        return self.sim.serial_log

    def to_dict(self) -> dict[str, Any]:
        state: dict[str, Any] = {"t": round(self.time_s, 3)}
        for comp in self.sim.circuit.components.values():
            if comp.type == "led":
                state[comp.id] = round(self.led(comp.id), 3)
            elif comp.type == "rgb-led":
                state[comp.id] = [round(v, 3) for v in self.rgb(comp.id)]
            elif comp.type == "7segment":
                state[comp.id] = self.sevseg(comp.id)
            elif comp.type == "led-bar-graph":
                state[comp.id] = self.bar(comp.id)
            elif comp.type == "servo":
                angle = self.servo(comp.id)
                state[comp.id] = None if angle is None else round(angle, 1)
        return state


def _matches(obs: Observation, cid: str, expected: Any) -> bool:
    if cid == "serial":
        return expected in obs.serial().replace("\r\n", "\n")
    comp = obs.sim.circuit.components.get(cid)
    if comp is None:
        raise KeyError(f"unknown component in check: {cid}")
    if comp.type == "led":
        if isinstance(expected, str):
            return obs.led_on(cid) == (expected == "on")
        return abs(obs.led(cid) - float(expected)) <= 0.1
    if comp.type == "rgb-led":
        target = COLOURS[expected.lower()] if isinstance(expected, str) else tuple(expected)
        return all(abs(o - e) <= RGB_TOLERANCE for o, e in zip(obs.rgb(cid), target))
    if comp.type == "7segment":
        return obs.sevseg(cid) == expected
    if comp.type == "led-bar-graph":
        if isinstance(expected, tuple) and expected and expected[0] == "count":
            return sum(obs.bar(cid)) == expected[1]
        return obs.bar(cid) == list(expected)
    if comp.type == "servo":
        angle = obs.servo(cid)
        return angle is not None and abs(angle - float(expected)) <= SERVO_TOLERANCE_DEG
    raise KeyError(f"no matcher for {comp.type}")


def click_lit(sim: Simulation, step: ClickLit) -> None:
    snap = sim.snapshot()
    lit = [led for led in step.pairs if sim.led(led, snap) >= LED_ON_THRESHOLD]
    buttons = list(step.pairs.values())
    if not lit:
        return
    target = step.pairs[lit[0]]
    if step.wrong:
        target = next(b for b in buttons if b != target)
    sim.click(target)


@dataclass
class CaseResult:
    case: int
    passed: bool
    checks: list[dict[str, Any]]


def run_scenario(sim: Simulation, steps: list[Step], n_cases: int) -> list[CaseResult]:
    outcomes: dict[int, list[dict[str, Any]]] = {i: [] for i in range(1, n_cases + 1)}
    samples: dict[str, Observation] = {}
    for step in steps:
        if isinstance(step, Wait):
            sim.wait(step.seconds)
        elif isinstance(step, At):
            sim.run_until(step.seconds)
        elif isinstance(step, Click):
            for k in range(step.times):
                if k:
                    sim.wait(step.gap_s)
                sim.click(step.button, step.hold_s)
        elif isinstance(step, Press):
            sim.press(step.button)
        elif isinstance(step, Release):
            sim.release(step.button)
        elif isinstance(step, Pot):
            sim.set_pot(step.pot, step.value)
        elif isinstance(step, ClickLit):
            click_lit(sim, step)
        elif isinstance(step, Sample):
            samples[step.name] = Observation(sim, samples)
        elif isinstance(step, Check):
            obs = Observation(sim, samples)
            failed = [cid for cid, exp in step.expect.items() if not _matches(obs, cid, exp)]
            ok = not failed
            if step.predicate is not None:
                ok = ok and bool(step.predicate(obs))
            outcomes[step.case].append({
                "t": round(obs.time_s, 3), "expect": step.expect, "observed": obs.to_dict(),
                "passed": ok, "failed": failed, "note": step.note, "frozen": sim.frozen,
            })
    return [CaseResult(i, bool(c) and all(x["passed"] for x in c), c) for i, c in outcomes.items()]
