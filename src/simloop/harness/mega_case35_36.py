"""Timed potentiometer and shift-register checks for development cases 35 and 36."""

import hashlib
import shutil
import subprocess
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from simloop.experiments.embedbench_development import DevelopmentCase
from simloop.harness.compiler import compile_sketch
from simloop.harness.mega_case7 import ROOT
from simloop.harness.mega_case16 import DisplaySample
from simloop.harness.mega_shift_circuit import validate_shift_circuit
from simloop.state import BuildStatus

RUNNER = Path(__file__).with_name("avr8js_mega_case35_36.js")
MASKS = {"0": 0x40, "3": 0x30, "4": 0x19, "8": 0x00, "9": 0x10}


class AnalogEvent(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    time_us: int
    values: list[float]


class ShiftTrace(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    simulator: str
    applied: list[AnalogEvent]
    observed: list[DisplaySample]
    invalid_edges: int = Field(ge=0)


def simulate_shift_pots(hex_path: Path, case_id: int, deno: str = "deno", *, with_extra: bool = False) -> ShiftTrace:
    if case_id not in (35, 36):
        raise ValueError("Only cases 35 and 36 are supported")
    if not hex_path.is_file():
        raise FileNotFoundError(f"Firmware not found: {hex_path}")
    if not shutil.which(deno):
        raise FileNotFoundError(f"Deno executable not found: {deno}")
    cmd = [
        deno, "run", "--no-prompt", "--cached-only", f"--allow-read={hex_path.resolve()}",
        "--config", str(ROOT / "deno.json"), str(RUNNER), str(hex_path.resolve()), str(case_id),
        "extra" if with_extra else "default",
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120, cwd=ROOT)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"Mega case {case_id} simulation exceeded 120 seconds") from exc
    if proc.returncode:
        raise RuntimeError(f"Mega case {case_id} simulation failed: {proc.stderr.strip()}")
    try:
        trace = ShiftTrace.model_validate_json(proc.stdout)
    except ValueError as exc:
        raise RuntimeError(f"Invalid Mega case {case_id} simulator output: {exc}") from exc
    if case_id == 35:
        events = [(500000, [1, 0]), (1000000, [0, 0])]
        samples = [500000, 1000000, 1500000]
    else:
        events = [(500000, [1, 0]), (1000000, [1, 1]), (1500000, [0, 1])]
        samples = [500000, 1000000, 1500000, 2000000]
    if with_extra:
        events.append((samples[-1], [0.35, 0] if case_id == 35 else [0.5, 0]))
        samples.append(samples[-1] + 500000)
    if (
        trace.simulator != f"avr8js-mega-case{case_id}" or len(trace.applied) != len(events)
        or len(trace.observed) != len(samples)
        or any(event.values != values or not time <= event.time_us <= time + 1
               for event, (time, values) in zip(trace.applied, events))
        or any(not time <= sample.time_us <= time + 1 for sample, time in zip(trace.observed, samples))
    ):
        raise RuntimeError(f"Mega case {case_id} simulator output does not match the requested run")
    return trace


def shift_pot_scenarios(case: DevelopmentCase) -> list[tuple[str, ...]]:
    if case.case_id == 35:
        validate_shift_circuit(case, 35, potentiometers=1, button=False, displays=2)
        expected = [
            (0.5, {"pot1": "0%", "sevseg1": "0", "sevseg2": "0"}),
            (1.0, {"pot1": "100%", "sevseg1": "9", "sevseg2": "9"}),
            (1.5, {"pot1": "0%", "sevseg1": "0", "sevseg2": "0"}),
        ]
    elif case.case_id == 36:
        validate_shift_circuit(case, 36, potentiometers=2, button=False, displays=1)
        expected = [
            (0.5, {"pot1": "0% (0)", "pot2": "0% (0)", "sevseg1": "0"}),
            (1.0, {"pot1": "100% (1023)", "pot2": "0% (0)", "sevseg1": "9"}),
            (1.5, {"pot1": "100% (1023)", "pot2": "100% (1023)", "sevseg1": "8"}),
            (2.0, {"pot1": "0% (0)", "pot2": "100% (1023)", "sevseg1": "9"}),
        ]
    else:
        raise ValueError("Only cases 35 and 36 are supported")
    if len(case.tests) != len(expected):
        raise ValueError(f"Case {case.case_id} tests differ from supported sequence")
    scenarios = []
    for test, (time, state) in zip(case.tests, expected):
        if test.get("time") != time or test.get("state") != state:
            raise ValueError(f"Case {case.case_id} tests differ from supported sequence")
        scenarios.append((state["sevseg1"], state["sevseg2"]) if case.case_id == 35 else (state["sevseg1"],))
    return scenarios


def verify_shift_pots(
    case: DevelopmentCase, source: str, work_dir: Path, deno: str = "deno", *, with_extra: bool = False,
) -> dict:
    scenarios = shift_pot_scenarios(case)
    build = compile_sketch(source, mock_mode=False, work_dir=work_dir, board="mega")
    report = {
        "kind": "embedbench_shift_pot_sequence",
        "scope": "One timed potentiometer sequence; incomplete Mega and circuit simulation",
        "case_id": case.case_id, "source_sha256": hashlib.sha256(source.encode()).hexdigest(),
        "build": build.model_dump(mode="json"), "scenarios": [],
    }
    if build.status != BuildStatus.SUCCESS or not build.hex_path:
        report["status"] = "build_failed"
        return report
    if with_extra:
        scenarios.append(("3", "4") if case.case_id == 35 else ("4",))
    trace = simulate_shift_pots(Path(build.hex_path), case.case_id, deno, with_extra=with_extra)
    report["trace"] = trace.model_dump(mode="json")
    for index, (sample, digits) in enumerate(zip(trace.observed, scenarios)):
        actual = (sample.sr1, sample.sr2)[:len(digits)]
        passed = trace.invalid_edges == 0 and all(
            value is not None and value & 0x7f == MASKS[digit]
            for value, digit in zip(actual, digits)
        )
        report["scenarios"].append({
            "kind": "additional_intermediate" if with_extra and index == len(scenarios) - 1 else "benchmark_state",
            "time_us": sample.time_us, "expected_digits": digits, "registers": actual, "passed": passed,
        })
    report["status"] = "bounded_pass" if all(item["passed"] for item in report["scenarios"]) else "bounded_fail"
    return report
