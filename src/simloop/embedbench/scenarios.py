"""Calibrated hidden evaluation scenarios (data/embedbench/scenarios.json)."""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Any

from simloop.embedbench.calibration import SCENARIOS_PATH
from simloop.embedbench.dataset import Task
from simloop.embedbench.scenario import At, Check, Click, ClickLit, Pot, Press, Release, Step, Wait
from simloop.embedbench.calibration import norm_serial

_ACTIONS = {"Click": Click, "Pot": Pot, "Press": Press, "Release": Release, "Wait": Wait, "ClickLit": ClickLit}


@lru_cache(maxsize=1)
def load_specs() -> dict[int, dict[str, Any]]:
    data = json.loads(SCENARIOS_PATH.read_text(encoding="utf-8"))
    return {int(k): v for k, v in data["scenarios"].items()}


def _expect(raw: dict[str, list]) -> dict[str, Any]:
    out = {}
    for cid, (kind, value) in raw.items():
        out[cid] = tuple(value) if kind == "rgb-led" else value
    return out


def _serial_predicate(expected: str):
    return lambda obs: norm_serial(obs.serial()) == expected


def scenario_for(task: Task) -> tuple[list[Step], int]:
    spec = load_specs().get(task.id)
    if spec is None:
        raise KeyError(f"no calibrated scenario for task {task.id}")
    steps: list[Step] = []
    if spec["mode"] == "timeline":
        for c in spec["checks"]:
            steps += [At(c["t"]), Check(c["case"], _expect(c["expect"]))]
        return steps, spec["n_cases"]
    for seg in spec["segments"]:
        steps.append(At(seg["start_s"]))
        for a in seg["actions"]:
            steps.append(_ACTIONS[a["type"]](**{k: v for k, v in a.items() if k != "type"}))
        check = seg["check"]
        if check is None:
            steps.append(Wait(seg["window_s"]))
            continue
        steps += [Wait(check["offset"]), Check(check["case"], _expect(check["expect"]))]
        rest = seg["window_s"] - check["offset"]
        steps.append(Wait(max(0.0, rest)))
        if check.get("serial") is not None:
            steps.append(Check(check["case"], {}, predicate=_serial_predicate(check["serial"]), note="serial log"))
    return steps, spec["n_cases"]
