"""Bounded local ATmega2560 simulation for EmbedBench development case 7."""

import hashlib
import json
import math
import shutil
import subprocess
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from simloop.experiments.embedbench_development import DevelopmentCase
from simloop.harness.compiler import compile_sketch
from simloop.state import BuildStatus

ROOT = Path(__file__).resolve().parents[3]
RUNNER = Path(__file__).with_name("avr8js_mega_case7.js")
DYNAMIC_RUNNER = Path(__file__).with_name("avr8js_mega_case7_dynamic.js")
WINDOW_CYCLES = 50 * 16000


class Case7Trace(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    simulator: str
    inputs: list[float]
    pin: int
    start_ms: int
    end_ms: int
    high_cycles: int = Field(ge=0)
    low_cycles: int = Field(ge=0)
    undefined_cycles: int = Field(ge=0)
    transitions: int = Field(ge=0)


class AnalogEvent(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    time_us: int
    values: list[float]


class ObservationWindow(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    start_ms: int
    end_ms: int
    high_cycles: int = Field(ge=0)
    low_cycles: int = Field(ge=0)
    undefined_cycles: int = Field(ge=0)


class DynamicTrace(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    simulator: str
    pin: int
    applied: list[AnalogEvent]
    windows: list[ObservationWindow]


def simulate_case7_transitions(hex_path: Path, deno: str = "deno") -> DynamicTrace:
    if not hex_path.is_file():
        raise FileNotFoundError(f"Firmware not found: {hex_path}")
    if not shutil.which(deno):
        raise FileNotFoundError(f"Deno executable not found: {deno}")
    cmd = [
        deno, "run", "--no-prompt", "--cached-only", f"--allow-read={hex_path.resolve()}",
        "--config", str(ROOT / "deno.json"), str(DYNAMIC_RUNNER), str(hex_path.resolve()),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120, cwd=ROOT)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("Mega case 7 dynamic simulation exceeded 120 seconds") from exc
    if proc.returncode:
        raise RuntimeError(f"Mega case 7 dynamic simulation failed: {proc.stderr.strip()}")
    try:
        trace = DynamicTrace.model_validate_json(proc.stdout)
    except ValueError as exc:
        raise RuntimeError(f"Invalid Mega case 7 dynamic output: {exc}") from exc
    events = [
        (50000, [1, 0, 0.25]), (150000, [1, 0, 0.5]),
        (250000, [0.25, 0.75, 0.5]), (350000, [1, 1, 0]),
    ]
    windows = [(100, 150), (200, 250), (300, 350), (400, 450)]
    if (
        trace.simulator != "avr8js-mega-case7-dynamic" or trace.pin != 2
        or len(trace.applied) != len(events) or len(trace.windows) != len(windows)
        or any(event.values != values or not time <= event.time_us <= time + 1
               for event, (time, values) in zip(trace.applied, events))
        or any((window.start_ms, window.end_ms) != times
               or window.high_cycles + window.low_cycles + window.undefined_cycles != WINDOW_CYCLES
               for window, times in zip(trace.windows, windows))
    ):
        raise RuntimeError("Mega case 7 dynamic simulator output does not match the requested run")
    return trace


def simulate_case7(hex_path: Path, inputs: tuple[float, float, float], deno: str = "deno") -> Case7Trace:
    if len(inputs) != 3 or any(not math.isfinite(value) or not 0 <= value <= 1 for value in inputs):
        raise ValueError("Expected three finite potentiometer values between 0 and 1")
    if not hex_path.is_file():
        raise FileNotFoundError(f"Firmware not found: {hex_path}")
    if not shutil.which(deno):
        raise FileNotFoundError(f"Deno executable not found: {deno}")
    values = [float(value) for value in inputs]
    cmd = [
        deno, "run", "--no-prompt", "--cached-only",
        f"--allow-read={hex_path.resolve()}", "--config", str(ROOT / "deno.json"),
        str(RUNNER), str(hex_path.resolve()), json.dumps(values),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120, cwd=ROOT)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("Mega case 7 simulation exceeded 120 seconds") from exc
    if proc.returncode:
        raise RuntimeError(f"Mega case 7 simulation failed: {proc.stderr.strip()}")
    try:
        trace = Case7Trace.model_validate_json(proc.stdout)
    except ValueError as exc:
        raise RuntimeError(f"Invalid Mega case 7 simulator output: {exc}") from exc
    if (
        trace.simulator != "avr8js-mega-case7" or trace.inputs != values or trace.pin != 2
        or trace.start_ms != 50 or trace.end_ms != 100
        or trace.high_cycles + trace.low_cycles + trace.undefined_cycles != WINDOW_CYCLES
    ):
        raise RuntimeError("Mega case 7 simulator output does not match the requested run")
    return trace


def case7_scenarios(case: DevelopmentCase) -> list[tuple[tuple[float, float, float], str]]:
    if case.case_id != 7 or len(case.diagram) != 1:
        raise ValueError("Only development case 7 is supported")
    diagram = next(iter(case.diagram.values()))
    expected_parts = {
        "mega": "wokwi-arduino-mega", "led1": "wokwi-led",
        "pot1": "wokwi-slide-potentiometer", "pot2": "wokwi-slide-potentiometer",
        "pot3": "wokwi-slide-potentiometer",
    }
    if not isinstance(diagram, dict) or not isinstance(diagram.get("parts"), list):
        raise ValueError("Invalid case 7 diagram")
    parts = diagram["parts"]
    if not all(isinstance(part, dict) and isinstance(part.get("id"), str) for part in parts):
        raise ValueError("Invalid case 7 parts")
    if len(parts) != len(expected_parts) or {p["id"]: p.get("type") for p in parts} != expected_parts:
        raise ValueError("Case 7 components differ from the supported circuit")
    connections = diagram.get("connections")
    if not isinstance(connections, list) or not all(
        isinstance(c, list) and len(c) >= 2 and all(isinstance(x, str) for x in c[:2]) for c in connections
    ):
        raise ValueError("Invalid case 7 connections")
    pairs = {frozenset(c[:2]) for c in connections}
    expected_pairs = {
        frozenset(pair) for pair in (
            ("mega:GND.1", "led1:C"), ("led1:A", "mega:2"),
            ("pot1:GND", "mega:GND.1"), ("pot1:VCC", "mega:5V"), ("pot1:SIG", "mega:A3"),
            ("pot2:GND", "mega:GND.1"), ("pot2:VCC", "mega:5V"), ("pot2:SIG", "mega:A4"),
            ("pot3:GND", "mega:GND.1"), ("pot3:VCC", "mega:5V"), ("pot3:SIG", "mega:A5"),
        )
    }
    if len(connections) != len(expected_pairs) or pairs != expected_pairs:
        raise ValueError("Case 7 wiring differs from the supported circuit")
    expected = {
        (0.0, 0.0, 1.0): "off", (1.0, 1.0, 0.0): "on",
        (0.0, 1.0, 1.0): "off", (1.0, 0.0, 0.0): "off", (1.0, 0.0, 1.0): "on",
    }
    scenarios = []
    for test in case.tests:
        values = tuple(test.get(f"pot{i}") for i in (1, 2, 3))
        if any(type(value) not in (int, float) or value not in (0, 1) for value in values):
            raise ValueError("Unsupported case 7 test inputs")
        key = (float(values[0]), float(values[1]), float(values[2]))
        if expected.get(key) != test.get("led1"):
            raise ValueError("Unsupported case 7 expectation")
        scenarios.append((key, test["led1"]))
    if len(scenarios) != len(expected) or dict(scenarios) != expected:
        raise ValueError("Case 7 tests differ from the supported endpoint scenarios")
    return scenarios


def endpoint_matches(trace: Case7Trace, expected: str) -> bool:
    if expected not in ("on", "off"):
        raise ValueError(f"Unsupported endpoint expectation: {expected}")
    if trace.high_cycles + trace.low_cycles + trace.undefined_cycles != WINDOW_CYCLES:
        raise ValueError("Invalid endpoint observation window")
    if trace.undefined_cycles:
        return False
    return trace.high_cycles <= WINDOW_CYCLES // 100 if expected == "off" else (
        trace.high_cycles >= WINDOW_CYCLES * 99 // 100
    )


INTERMEDIATE_CASES = (
    ((1.0, 0.0, 0.25), 0.25),
    ((1.0, 0.0, 0.5), 0.5),
    ((1.0, 0.0, 0.75), 0.75),
    ((0.75, 0.25, 0.5), 0.5),
    ((0.75, 0.75, 0.0), 0.75),
    ((0.25, 0.75, 0.5), 0.0),
)


def verify_case7(
    case: DevelopmentCase, source: str, work_dir: Path, deno: str = "deno", *,
    with_intermediate: bool = False, with_transitions: bool = False,
) -> dict:
    scenarios = case7_scenarios(case)
    build = compile_sketch(source, mock_mode=False, work_dir=work_dir, board="mega")
    report = {
        "kind": "embedbench_case7_bounded_endpoints",
        "scope": (
            "Five benchmark endpoints and six extra static brightness checks in an incomplete Mega simulation"
            if with_intermediate else
            "Five static endpoint tests in an incomplete Mega simulation; not a correctness proof"
        ),
        "case_id": 7,
        "source_sha256": hashlib.sha256(source.encode("utf-8")).hexdigest(),
        "build": build.model_dump(mode="json"),
        "scenarios": [],
    }
    if build.status != BuildStatus.SUCCESS or not build.hex_path:
        report["status"] = "build_failed"
        return report
    for inputs, expected in scenarios:
        trace = simulate_case7(Path(build.hex_path), inputs, deno)
        duty = trace.high_cycles / WINDOW_CYCLES
        passed = endpoint_matches(trace, expected)
        report["scenarios"].append({
            "kind": "benchmark_endpoint",
            "inputs": inputs, "expected": expected, "duty": duty, "passed": passed,
            "trace": trace.model_dump(mode="json"),
        })
    if with_intermediate:
        for inputs, expected in INTERMEDIATE_CASES:
            trace = simulate_case7(Path(build.hex_path), inputs, deno)
            duty = trace.high_cycles / WINDOW_CYCLES
            report["scenarios"].append({
                "kind": "additional_brightness", "inputs": inputs, "expected_duty": expected,
                "tolerance": 0.04, "duty": duty,
                "passed": trace.undefined_cycles == 0 and abs(duty - expected) <= 0.04,
                "trace": trace.model_dump(mode="json"),
            })
    if with_transitions:
        trace = simulate_case7_transitions(Path(build.hex_path), deno)
        report["dynamic_trace"] = trace.model_dump(mode="json")
        for event, window, expected in zip(trace.applied, trace.windows, (0.25, 0.5, 0.0, 1.0)):
            duty = window.high_cycles / WINDOW_CYCLES
            report["scenarios"].append({
                "kind": "additional_transition", "inputs": event.values, "expected_duty": expected,
                "tolerance": 0.04, "duty": duty,
                "passed": window.undefined_cycles == 0 and abs(duty - expected) <= 0.04,
                "trace": window.model_dump(mode="json"),
            })
    report["status"] = "bounded_pass" if all(item["passed"] for item in report["scenarios"]) else "bounded_fail"
    return report
