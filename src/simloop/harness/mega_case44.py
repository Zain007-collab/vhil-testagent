"""Bounded combined display and bar graph checks for development case 44."""

import hashlib
import shutil
import subprocess
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from simloop.experiments.embedbench_development import DevelopmentCase
from simloop.harness.compiler import compile_sketch
from simloop.harness.mega_case7 import ROOT
from simloop.harness.mega_shift_circuit import validate_shift_circuit
from simloop.state import BuildStatus

RUNNER = Path(__file__).with_name("avr8js_mega_case44.js")


class AnalogEvent(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    time_us: int
    value: float


class BarDisplaySample(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    time_us: int
    sr1: int | None = Field(ge=0, le=255)
    sr2: int | None = Field(ge=0, le=255)
    bar: list[int]


class Case44Trace(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    simulator: str
    applied: list[AnalogEvent]
    observed: list[BarDisplaySample]
    invalid_edges: int = Field(ge=0)


def simulate_case44(hex_path: Path, deno: str = "deno", *, with_extra: bool = False) -> Case44Trace:
    if not hex_path.is_file():
        raise FileNotFoundError(f"Firmware not found: {hex_path}")
    if not shutil.which(deno):
        raise FileNotFoundError(f"Deno executable not found: {deno}")
    cmd = [
        deno, "run", "--no-prompt", "--cached-only", f"--allow-read={hex_path.resolve()}",
        "--config", str(ROOT / "deno.json"), str(RUNNER), str(hex_path.resolve()),
        "extra" if with_extra else "default",
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120, cwd=ROOT)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("Mega case 44 simulation exceeded 120 seconds") from exc
    if proc.returncode:
        raise RuntimeError(f"Mega case 44 simulation failed: {proc.stderr.strip()}")
    try:
        trace = Case44Trace.model_validate_json(proc.stdout)
    except ValueError as exc:
        raise RuntimeError(f"Invalid Mega case 44 simulator output: {exc}") from exc
    events = [(500000, 1.0), (1000000, 0.0)]
    samples = [500000, 1000000, 1500000]
    if with_extra:
        events.append((1500000, 0.35))
        samples.append(2000000)
    if (
        trace.simulator != "avr8js-mega-case44" or len(trace.applied) != len(events) or len(trace.observed) != len(samples)
        or any(event.value != value or not time <= event.time_us <= time + 1
               for event, (time, value) in zip(trace.applied, events))
        or any(not time <= sample.time_us <= time + 1 or len(sample.bar) != 10
               or any(value not in (0, 1, 2) for value in sample.bar)
               for sample, time in zip(trace.observed, samples))
    ):
        raise RuntimeError("Mega case 44 simulator output does not match the requested run")
    return trace


def case44_scenarios(case: DevelopmentCase) -> list[tuple[str, list[int]]]:
    validate_shift_circuit(case, 44, potentiometers=1, button=False, displays=2, bargraph=True)
    expected = [
        {"potentiometer": "minimum position (0)", "sevseg1": "digit 0", "sevseg2": "digit 0",
         "bargraph": "all 10 LEDs off"},
        {"potentiometer": "maximum position (99)", "sevseg1": "digit 9", "sevseg2": "digit 9",
         "bargraph": "first 9 LEDs on, last LED off"},
        {"potentiometer": "minimum position (0)", "sevseg1": "digit 0", "sevseg2": "digit 0",
         "bargraph": "all 10 LEDs off"},
    ]
    if len(case.tests) != len(expected) or any(
        test.get("time") != 0.5 or test.get("state") != state for test, state in zip(case.tests, expected)
    ):
        raise ValueError("Case 44 tests differ from supported sequence")
    return [("0", [0] * 10), ("9", [1] * 9 + [0]), ("0", [0] * 10)]


def verify_case44(
    case: DevelopmentCase, source: str, work_dir: Path, deno: str = "deno", *, with_extra: bool = False,
) -> dict:
    scenarios = case44_scenarios(case)
    build = compile_sketch(source, mock_mode=False, work_dir=work_dir, board="mega")
    report = {
        "kind": "embedbench_case44_sequence",
        "scope": "One selected 0.5 s-per-state sequence and point samples; incomplete Mega and circuit simulation",
        "case_id": 44, "source_sha256": hashlib.sha256(source.encode()).hexdigest(),
        "build": build.model_dump(mode="json"), "scenarios": [],
    }
    if build.status != BuildStatus.SUCCESS or not build.hex_path:
        report["status"] = "build_failed"
        return report
    if with_extra:
        scenarios.append(("3", [1] * 3 + [0] * 7))
    trace = simulate_case44(Path(build.hex_path), deno, with_extra=with_extra)
    report["trace"] = trace.model_dump(mode="json")
    for index, (sample, (digit, bar)) in enumerate(zip(trace.observed, scenarios)):
        digits = (digit, "4") if with_extra and index == len(scenarios) - 1 else (digit, digit)
        masks = {"0": 0x40, "3": 0x30, "4": 0x19, "9": 0x10}
        passed = (
            trace.invalid_edges == 0 and sample.sr1 is not None and sample.sr2 is not None
            and sample.sr1 & 0x7f == masks[digits[0]] and sample.sr2 & 0x7f == masks[digits[1]]
            and sample.bar == bar
        )
        report["scenarios"].append({
            "kind": "additional_intermediate" if with_extra and index == len(scenarios) - 1 else "benchmark_state",
            "time_us": sample.time_us, "expected_digits": list(digits), "expected_bar": bar,
            "registers": [sample.sr1, sample.sr2], "bar": sample.bar, "passed": passed,
        })
    report["status"] = "bounded_pass" if all(item["passed"] for item in report["scenarios"]) else "bounded_fail"
    return report
