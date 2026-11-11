"""Evaluate an Arduino sketch on an EmbedBench task with the vHIL simulator.

The verdict format mirrors the base paper's released Wokwi results:
status "pass" only when every test case passes, and `msg` lists one 0/1 per
test case. Build failures and simulator faults are recorded explicitly.
"""

from __future__ import annotations

import tempfile
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any

from simloop.embedbench.dataset import Task
from simloop.embedbench.scenario import Step, run_scenario
from simloop.vhil.netlist import build_circuit
from simloop.vhil.simulator import Simulation, SimulationError
from simloop.vhil.sketch import SketchBuildError, build_sketch


def evaluate_sketch(
    task: Task, source: str | None, *, steps: list[Step] | None = None, work_dir: Path | None = None,
) -> dict[str, Any]:
    from simloop.embedbench.scenarios import scenario_for  # local import: scenarios imports this package

    n_cases = len(task.tests) if steps is None else max((getattr(s, "case", 0) for s in steps), default=0)
    if steps is None:
        steps, n_cases = scenario_for(task)
    result: dict[str, Any] = {"task_id": task.id, "status": "fail", "msg": [0] * n_cases}
    if source is None or not source.strip():
        result.update(status="no_code", error="no code block found in the response")
        return result
    started = time.monotonic()
    with tempfile.TemporaryDirectory(dir=work_dir) as tmp:
        try:
            firmware = build_sketch(source, Path(tmp))
        except SketchBuildError as exc:
            result.update(status="build_error", error=exc.diagnostics[:4000])
            return result
        result["build_s"] = round(time.monotonic() - started, 3)
        circuit = build_circuit(task.diagram)
        try:
            with Simulation(firmware.binary, circuit) as sim:
                cases = run_scenario(sim, steps, n_cases)
                result["frozen"] = sim.frozen
                result["inputs"] = sim.events
        except SimulationError as exc:
            result.update(status="sim_error", error=str(exc))
            return result
    result["msg"] = [int(c.passed) for c in cases]
    result["cases"] = [asdict(c) for c in cases]
    result["status"] = "pass" if all(result["msg"]) else "fail"
    result["elapsed_s"] = round(time.monotonic() - started, 3)
    return result
