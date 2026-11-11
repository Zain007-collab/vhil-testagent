"""Gap 2: test intentions derived from the problem description.

The model writes executable acceptance tests from the task text only (it
never sees the benchmark's hidden tests). Tests are validated against the
circuit, run in the sandboxed simulator, and their failures become repair
feedback. Weak suites are a false-green risk, measured in experiment E4.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from simloop.embedbench.dataset import Task
from simloop.embedbench.scenario import COLOURS, Check, Click, Pot, Press, Release, Step, Wait

INTENTION_INSTRUCTIONS = """### Task
Do not write firmware. Write executable acceptance tests for the problem above, derived only from the Problem Description.
Each test starts from power-on/reset and is a list of steps executed in order:
- {"wait": seconds}                      advance simulated time
- {"click": "<button id>", "times": n}   press for 0.15 s and release, n times (0.15 s apart)
- {"press": "<button id>"} / {"release": "<button id>"}   for long presses
- {"pot": "<potentiometer id>", "value": v}   slider position from 0.0 (minimum) to 1.0 (maximum)
- {"expect": {...}}                      check component states at the current time
Expectation values: led "on"/"off"; rgb-led [r, g, b] with each 0 or 1 (or a colour name: red, green, blue, yellow, cyan, magenta, white, off); 7segment the displayed character such as "3" (or "" for blank); led-bar-graph a list of ten 0/1 values for segments 1..10; servo an angle in degrees; "serial" a substring of the serial output so far.
Rules: use only the component ids listed in Components Usage; expect only behaviour the description states; leave at least 0.5 s after an input before an expectation; keep the total simulated time under 30 s; write 3 to 6 tests that cover initialisation and every rule.
Return only JSON in a ```json code block: {"tests": [{"name": "...", "steps": [...]}]}"""


@dataclass
class IntentionSuite:
    tests: list[dict[str, Any]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def usable(self) -> bool:
        return bool(self.tests)


def intention_messages(base_messages: list[dict[str, str]]) -> list[dict[str, str]]:
    user = base_messages[-1]["content"]
    problem = user.split("### Task", 1)[0]  # problem, components, connections; not the code-writing task
    return [base_messages[0], {"role": "user", "content": problem + INTENTION_INSTRUCTIONS}]


def _json_block(text: str) -> Any:
    text = text.split("</think>")[-1]
    match = re.findall(r"```(?:json)?\s*\n(.*?)```", text, re.S)
    candidate = match[-1] if match else text[text.find("{"): text.rfind("}") + 1]
    return json.loads(candidate)


def parse_suite(text: str, task: Task) -> IntentionSuite:
    suite = IntentionSuite()
    try:
        data = _json_block(text)
    except (ValueError, json.JSONDecodeError) as exc:
        suite.errors.append(f"invalid JSON: {exc}")
        return suite
    types = {p["id"]: p["type"].replace("wokwi-", "") for p in task.diagram["parts"]}
    for i, test in enumerate((data or {}).get("tests", [])[:8], 1):
        try:
            steps = [validate_step(s, types) for s in test.get("steps", [])]
        except (ValueError, TypeError, KeyError) as exc:
            suite.errors.append(f"test {i}: {exc}")
            continue
        total = sum(s.get("wait", 0) for s in steps) + sum(0.3 * s.get("times", 1) for s in steps if "click" in s)
        if not any("expect" in s for s in steps) or total > 60:
            suite.errors.append(f"test {i}: no expectation or longer than 60 s")
            continue
        suite.tests.append({"name": str(test.get("name", f"test {i}"))[:80], "steps": steps})
    return suite


def validate_step(step: dict[str, Any], types: dict[str, str]) -> dict[str, Any]:
    if "wait" in step:
        return {"wait": max(0.0, min(30.0, float(step["wait"])))}
    if "click" in step:
        if types.get(step["click"]) != "pushbutton":
            raise ValueError(f"unknown button {step['click']}")
        return {"click": step["click"], "times": max(1, min(50, int(step.get("times", 1))))}
    for key in ("press", "release"):
        if key in step:
            if types.get(step[key]) != "pushbutton":
                raise ValueError(f"unknown button {step[key]}")
            return {key: step[key]}
    if "pot" in step:
        if types.get(step["pot"]) != "slide-potentiometer":
            raise ValueError(f"unknown potentiometer {step['pot']}")
        return {"pot": step["pot"], "value": max(0.0, min(1.0, float(step["value"])))}
    if "expect" in step:
        expect = {}
        for cid, value in dict(step["expect"]).items():
            if cid == "serial":
                expect["serial"] = str(value)
                continue
            kind = types.get(cid)
            if kind == "led":
                expect[cid] = "on" if str(value).lower() in ("on", "1", "high", "true") else "off"
            elif kind == "rgb-led":
                expect[cid] = COLOURS[value.lower()] if isinstance(value, str) else tuple(float(v) for v in value)
            elif kind == "7segment":
                expect[cid] = str(value).strip().upper()
            elif kind == "led-bar-graph":
                bits = [int(bool(v)) for v in value]
                if len(bits) != 10:
                    raise ValueError("bar graph expectation needs ten values")
                expect[cid] = bits
            elif kind == "servo":
                expect[cid] = float(value)
            else:
                raise ValueError(f"cannot expect state of {cid}")
        return {"expect": expect}
    raise ValueError(f"unknown step {step}")


def to_steps(test: dict[str, Any]) -> list[Step]:
    steps: list[Step] = []
    for s in test["steps"]:
        if "wait" in s:
            steps.append(Wait(s["wait"]))
        elif "click" in s:
            steps.append(Click(s["click"], times=s["times"]))
        elif "press" in s:
            steps.append(Press(s["press"]))
        elif "release" in s:
            steps.append(Release(s["release"]))
        elif "pot" in s:
            steps.append(Pot(s["pot"], s["value"]))
        elif "expect" in s:
            steps.append(Check(1, s["expect"]))
    return steps
