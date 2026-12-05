"""Bounded button and cascaded shift-register checks for development case 16."""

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

RUNNER = Path(__file__).with_name("avr8js_mega_case16.js")
DIGITS = {
    "0": 0x40, "3": 0x30, "4": 0x19, "7": 0x78,
}


class ButtonEvent(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    time_us: int
    value: int


class DisplaySample(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    time_us: int
    sr1: int | None = Field(ge=0, le=255)
    sr2: int | None = Field(ge=0, le=255)


class Case16Trace(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    simulator: str
    applied: list[ButtonEvent]
    observed: list[DisplaySample]
    invalid_edges: int = Field(ge=0)


def simulate_case16(hex_path: Path, deno: str = "deno") -> Case16Trace:
    if not hex_path.is_file():
        raise FileNotFoundError(f"Firmware not found: {hex_path}")
    if not shutil.which(deno):
        raise FileNotFoundError(f"Deno executable not found: {deno}")
    cmd = [
        deno, "run", "--no-prompt", "--cached-only", f"--allow-read={hex_path.resolve()}",
        "--config", str(ROOT / "deno.json"), str(RUNNER), str(hex_path.resolve()),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120, cwd=ROOT)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("Mega case 16 simulation exceeded 120 seconds") from exc
    if proc.returncode:
        raise RuntimeError(f"Mega case 16 simulation failed: {proc.stderr.strip()}")
    try:
        trace = Case16Trace.model_validate_json(proc.stdout)
    except ValueError as exc:
        raise RuntimeError(f"Invalid Mega case 16 simulator output: {exc}") from exc
    events = [(200000, 0), (260000, 1), (450000, 0), (510000, 1), (700000, 0), (760000, 1)]
    samples = [100000, 350000, 600000, 850000]
    if (
        trace.simulator != "avr8js-mega-case16" or len(trace.applied) != len(events)
        or len(trace.observed) != len(samples)
        or any(event.value != value or not time <= event.time_us <= time + 1
               for event, (time, value) in zip(trace.applied, events))
        or any(not time <= sample.time_us <= time + 1 for sample, time in zip(trace.observed, samples))
    ):
        raise RuntimeError("Mega case 16 simulator output does not match the requested run")
    return trace


def case16_scenarios(case: DevelopmentCase) -> list[tuple[str, str]]:
    validate_shift_circuit(case, 16, potentiometers=0, button=True, displays=2)
    expected = [("0", "0"), ("3", "7"), ("7", "4"), ("0", "0")]
    if len(case.tests) != len(expected):
        raise ValueError("Case 16 tests differ from supported button sequence")
    for test, digits in zip(case.tests, expected):
        state = test.get("state")
        if not isinstance(state, dict) or (state.get("sevseg1"), state.get("sevseg2")) != digits:
            raise ValueError("Case 16 tests differ from supported button sequence")
    return expected


def verify_case16(case: DevelopmentCase, source: str, work_dir: Path, deno: str = "deno") -> dict:
    scenarios = case16_scenarios(case)
    build = compile_sketch(source, mock_mode=False, work_dir=work_dir, board="mega")
    report = {
        "kind": "embedbench_case16_button_sequence",
        "scope": "Three selected 60 ms presses and four display samples; incomplete Mega and circuit simulation",
        "case_id": 16, "source_sha256": hashlib.sha256(source.encode()).hexdigest(),
        "build": build.model_dump(mode="json"), "scenarios": [],
    }
    if build.status != BuildStatus.SUCCESS or not build.hex_path:
        report["status"] = "build_failed"
        return report
    trace = simulate_case16(Path(build.hex_path), deno)
    report["trace"] = trace.model_dump(mode="json")
    for sample, digits in zip(trace.observed, scenarios):
        actual = (sample.sr1, sample.sr2)
        passed = trace.invalid_edges == 0 and all(
            value is not None and value & 0x7f == DIGITS[digit]
            for value, digit in zip(actual, digits)
        )
        report["scenarios"].append({
            "time_us": sample.time_us, "expected_digits": digits, "registers": actual, "passed": passed,
        })
    report["status"] = "bounded_pass" if all(item["passed"] for item in report["scenarios"]) else "bounded_fail"
    return report
