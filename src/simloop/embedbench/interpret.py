"""Draft executable scenarios from EmbedBench's semi-structured test descriptions.

The base paper's test bot runs one simulation per task, applies the inputs a
test names (button clicks held for 0.15 s, potentiometer positions), waits
until the test's time (or for a settle delay when no time is given), and
reads component states. This module reproduces that procedure from the
description fields; tasks whose descriptions are not machine-readable get a
hand-written scenario in scenarios.py instead.
"""

from __future__ import annotations

import re
from typing import Any

from simloop.embedbench.dataset import Task
from simloop.embedbench.description import DONT_CARE, normalise, parse_test, test_state, test_time
from simloop.embedbench.scenario import At, Check, Click, Pot, Press, Release, Step, Wait

ORDINALS = {"once": 1, "one": 1, "twice": 2, "two": 2, "three": 3, "thrice": 3, "four": 4, "five": 5,
            "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
OUTPUT_TYPES = {"led", "rgb-led", "7segment", "led-bar-graph", "servo"}
ALIASES = {
    "rgb_led": "rgb-led", "rgb": "rgb-led", "bargraph": "led-bar-graph", "bar": "led-bar-graph",
    "bargraph_segments": "led-bar-graph", "potentiometer": "slide-potentiometer", "pot": "slide-potentiometer",
    "pot_pos": "slide-potentiometer", "button": "pushbutton", "btn": "pushbutton",
}


class Unsupported(ValueError):
    """The description cannot be interpreted without a hand-written scenario."""


def pot_value(value: Any) -> float | None:
    """Slider position in [0, 1], or None for 'not moved'."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        v = float(value)
        return v if v <= 1 else min(1.0, v / 1023)
    text = str(value).strip().lower()
    if any(w in text for w in ("not moved", "default", "unchanged", "untouched", "initial", "same", "remain")):
        return None
    if re.search(r"\bmax|\bhigh|\bfull\b|\btop\b", text):
        return 1.0
    if re.search(r"\bmin|\blow\b|\bbottom\b", text):
        return 0.0
    nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", text)]
    if not nums:
        raise Unsupported(f"potentiometer value: {value!r}")
    v = nums[0]
    if "%" in text:
        return v / 100
    return v if v <= 1 else min(1.0, v / 1023)


def button_action(value: Any) -> tuple[str, float] | None:
    """('total', n) for cumulative presses, ('click', n), ('hold', seconds) or None."""
    text = str(value).strip().lower()
    if any(w in text for w in ("not pressed", "idle", "released", "unpressed", "inactive")) or text in ("0", "no"):
        return None
    hold = re.search(r"(?:held|hold|pressed)\D*?(\d+(?:\.\d+)?)\s*(?:s\b|sec|second)", text)
    if hold:
        return ("hold", float(hold.group(1)))
    count = re.search(r"(\d+)\s*times?", text)
    if count:
        return ("total", int(count.group(1)))
    for word, n in ORDINALS.items():
        if re.search(rf"\b{word}\b", text):
            return ("total", n)
    if any(w in text for w in ("pressed", "clicked", "click", "press", "active", "1")):
        return ("click", 1)
    raise Unsupported(f"button value: {value!r}")


def _resolve(task: Task, key: str) -> list[tuple[str, str]]:
    """(component id, type) pairs that a state key refers to."""
    types = {p["id"]: p["type"].replace("wokwi-", "") for p in task.diagram["parts"]}
    if key in types:
        return [(key, types[key])]
    kind = ALIASES.get(key.lower())
    if kind:
        ids = [cid for cid, t in types.items() if t == kind]
        if len(ids) == 1:
            return [(ids[0], kind)]
    match = re.fullmatch(r"(\w+?)_(?:value|state)", key)
    if match and match.group(1) in types:
        return [(match.group(1), types[match.group(1)])]
    return []


def _flatten(task: Task, state: dict[str, Any]) -> dict[str, tuple[str, Any]]:
    out: dict[str, tuple[str, Any]] = {}
    for key, value in state.items():
        if isinstance(value, dict):
            for k, v in value.items():
                for cid, kind in _resolve(task, k):
                    out[cid] = (kind, v)
            continue
        if key == "serial":
            out["serial"] = ("serial", value)
            continue
        resolved = _resolve(task, key)
        if not resolved:
            raise Unsupported(f"unknown state key: {key!r}")
        for cid, kind in resolved:
            out[cid] = (kind, value)
    return out


def draft_steps(task: Task, *, settle_s: float, click_gap_s: float = 0.15) -> list[Step]:
    """Scenario from the task's test descriptions; raises Unsupported when ambiguous."""
    steps: list[Step] = []
    presses: dict[str, int] = {}
    for index, text in enumerate(task.tests, 1):
        test = parse_test(text)
        if test is None:
            raise Unsupported(f"test {index} is not parseable")
        time = test_time(test)
        if time is None and test.get("time") not in (None, "initial"):
            raise Unsupported(f"test {index} has a relative time: {test.get('time')!r}")
        flat = _flatten(task, test_state(test))
        acted = False
        expect: dict[str, Any] = {}
        for cid, (kind, value) in flat.items():
            if kind == "slide-potentiometer":
                v = pot_value(value)
                if v is not None:
                    steps.append(Pot(cid, v))
                    acted = True
            elif kind == "pushbutton":
                action = button_action(value)
                if action is None:
                    continue
                if action[0] == "hold":
                    steps += [Press(cid), Wait(action[1]), Release(cid)]
                    presses[cid] = presses.get(cid, 0) + 1
                else:
                    n = action[1] - presses.get(cid, 0) if action[0] == "total" else action[1]
                    if n < 0:
                        raise Unsupported(f"test {index}: press count decreases for {cid}")
                    if n:
                        steps.append(Click(cid, times=int(n), gap_s=click_gap_s))
                        presses[cid] = presses.get(cid, 0) + int(n)
                acted = True
            elif kind in OUTPUT_TYPES or kind == "serial":
                expected = normalise(kind, value)
                if expected is not DONT_CARE:
                    expect[cid] = expected
            else:
                raise Unsupported(f"test {index}: unsupported component type {kind}")
        if not expect:
            raise Unsupported(f"test {index} has no checkable expectation")
        if time is not None:
            steps.append(At(time))
        elif acted or index > 1:
            steps.append(Wait(settle_s))
        else:
            steps.append(Wait(settle_s))
        steps.append(Check(index, expect))
    return steps
