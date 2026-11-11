"""Parse EmbedBench's semi-structured test descriptions into explicit expectations.

The dataset stores each test as text such as
"test2: {'time': 6, 'state': {'led1': 'on'}, 'description': ...}". These are
summaries of the base paper's unreleased test scripts, so parsed values are a
starting point that scenarios refine and calibrate (see scenarios.py).
"""

from __future__ import annotations

import ast
import re
from typing import Any

from simloop.embedbench.scenario import COLOURS

DONT_CARE = object()


def parse_test(text: str) -> dict[str, Any] | None:
    body = text.split(":", 1)[1].strip() if ":" in text else text
    try:
        value = ast.literal_eval(body)
    except (ValueError, SyntaxError):
        # Some descriptions contain unbalanced quotes; keep the fields before it.
        head = body.split(", 'description'", 1)[0]
        try:
            value = ast.literal_eval(head + "}")
        except (ValueError, SyntaxError):
            return None
    return value if isinstance(value, dict) else None


def test_time(test: dict[str, Any]) -> float | None:
    t = test.get("time")
    return float(t) if isinstance(t, (int, float)) else None


def test_state(test: dict[str, Any]) -> dict[str, Any]:
    if isinstance(test.get("state"), dict):
        return dict(test["state"])
    return {k: v for k, v in test.items() if k not in ("time", "description", "state")}


def _numbers(text: str) -> list[float]:
    return [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", text)]


def normalise(kind: str, value: Any) -> Any:
    """Expected value for a component type, or DONT_CARE when not checkable."""
    text = str(value).strip().lower()
    if text in ("unknown", "any", "n/a", ""):
        return DONT_CARE
    if kind == "led":
        if text.startswith("on") or "full brightness" in text or text in ("1", "high", "brightness 255", "brightness 1"):
            return "on"
        if text.startswith("off") or text in ("0", "low", "brightness 0"):
            return "off"
        return DONT_CARE
    if kind == "7segment":
        match = re.fullmatch(r"(?:digit\s*)?([0-9a-z])(\.)?", text)
        if match:
            return match.group(1).upper() + (match.group(2) or "")
        if text in ("off", "blank", "null", "none"):
            return ""
        return DONT_CARE
    if kind == "rgb-led":
        if isinstance(value, (list, tuple)) and len(value) == 3:
            return tuple(float(v) for v in value)
        nums = _numbers(text)
        if text.startswith("[") or text.startswith("("):
            if len(nums) == 3:
                return tuple(nums)
        for name in ("all off", "off"):
            if text.startswith(name):
                return COLOURS["off"]
        word = text.split()[0].strip(",(")
        if word in COLOURS:
            return COLOURS[word]
        return DONT_CARE
    if kind == "led-bar-graph":
        if isinstance(value, (list, tuple)) and len(value) == 10:
            bits = [1 if str(v).lower() in ("1", "on", "true") else 0 if str(v).lower() in ("0", "off", "false") else None
                    for v in value]
            return DONT_CARE if None in bits else bits
        if text.startswith("["):
            nums = _numbers(text)
            if len(nums) == 10:
                return [int(v) for v in nums]
        if "all" in text and "off" in text or text.startswith("0 "):
            return [0] * 10
        if "all" in text and "on" in text:
            return [1] * 10
        match = re.match(r"(\d+)\s+(?:leds?|segments?)\s+(?:lit|on)", text)
        if match:
            return ("count", int(match.group(1)))
        return DONT_CARE
    if kind == "servo":
        nums = _numbers(text)
        return nums[0] if nums else DONT_CARE
    if kind == "serial":
        return str(value)
    return DONT_CARE
