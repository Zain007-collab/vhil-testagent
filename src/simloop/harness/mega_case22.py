"""Static endpoint checks for the three outputs of development case 22."""

import hashlib
import json
import math
import shutil
import subprocess
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from simloop.experiments.embedbench_development import DevelopmentCase
from simloop.harness.compiler import compile_sketch
from simloop.harness.mega_case7 import ROOT, WINDOW_CYCLES
from simloop.state import BuildStatus

RUNNER = Path(__file__).with_name("avr8js_mega_case22.js")
DYNAMIC_RUNNER = Path(__file__).with_name("avr8js_mega_case22_dynamic.js")


class ChannelTrace(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    high_cycles: int = Field(ge=0)
    low_cycles: int = Field(ge=0)
    undefined_cycles: int = Field(ge=0)


class Case22Trace(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    simulator: str
    inputs: list[float]
    pins: list[int]
    start_ms: int
    end_ms: int
    channels: list[ChannelTrace]


class AnalogEvent(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    time_us: int
    values: list[int]


class ObservationWindow(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    start_ms: int
    end_ms: int
    channels: list[ChannelTrace]


class DynamicTrace(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    simulator: str
    pins: list[int]
    applied: list[AnalogEvent]
    windows: list[ObservationWindow]


def simulate_case22_transitions(hex_path: Path, deno: str = "deno") -> DynamicTrace:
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
        raise RuntimeError("Mega case 22 dynamic simulation exceeded 120 seconds") from exc
    if proc.returncode:
        raise RuntimeError(f"Mega case 22 dynamic simulation failed: {proc.stderr.strip()}")
    try:
        trace = DynamicTrace.model_validate_json(proc.stdout)
    except ValueError as exc:
        raise RuntimeError(f"Invalid Mega case 22 dynamic output: {exc}") from exc
    expected_events = [(50000, [1, 0, 0]), (150000, [1, 1, 0]), (250000, [1, 1, 1])]
    expected_windows = [(100, 150), (200, 250), (300, 350)]
    if (
        trace.simulator != "avr8js-mega-case22-dynamic" or trace.pins != [2, 3, 4]
        or len(trace.applied) != 3 or len(trace.windows) != 3
        or any(event.values != values or not time <= event.time_us <= time + 1
               for event, (time, values) in zip(trace.applied, expected_events))
        or any((window.start_ms, window.end_ms) != times or len(window.channels) != 3
               or any(c.high_cycles + c.low_cycles + c.undefined_cycles != WINDOW_CYCLES
                      for c in window.channels)
               for window, times in zip(trace.windows, expected_windows))
    ):
        raise RuntimeError("Mega case 22 dynamic simulator output does not match the requested run")
    return trace


def simulate_case22(hex_path: Path, inputs: tuple[float, float, float], deno: str = "deno") -> Case22Trace:
    if len(inputs) != 3 or any(not math.isfinite(value) or not 0 <= value <= 1 for value in inputs):
        raise ValueError("Expected three finite potentiometer values between 0 and 1")
    if not hex_path.is_file():
        raise FileNotFoundError(f"Firmware not found: {hex_path}")
    if not shutil.which(deno):
        raise FileNotFoundError(f"Deno executable not found: {deno}")
    values = [float(value) for value in inputs]
    cmd = [
        deno, "run", "--no-prompt", "--cached-only", f"--allow-read={hex_path.resolve()}",
        "--config", str(ROOT / "deno.json"), str(RUNNER), str(hex_path.resolve()), json.dumps(values),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120, cwd=ROOT)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("Mega case 22 simulation exceeded 120 seconds") from exc
    if proc.returncode:
        raise RuntimeError(f"Mega case 22 simulation failed: {proc.stderr.strip()}")
    try:
        trace = Case22Trace.model_validate_json(proc.stdout)
    except ValueError as exc:
        raise RuntimeError(f"Invalid Mega case 22 simulator output: {exc}") from exc
    if (
        trace.simulator != "avr8js-mega-case22" or trace.inputs != values or trace.pins != [2, 3, 4]
        or trace.start_ms != 50 or trace.end_ms != 100 or len(trace.channels) != 3
        or any(c.high_cycles + c.low_cycles + c.undefined_cycles != WINDOW_CYCLES for c in trace.channels)
    ):
        raise RuntimeError("Mega case 22 simulator output does not match the requested run")
    return trace


def case22_scenarios(case: DevelopmentCase) -> list[tuple[tuple[float, float, float], str]]:
    if case.case_id != 22 or len(case.diagram) != 1:
        raise ValueError("Only development case 22 is supported")
    diagram = next(iter(case.diagram.values()))
    if not isinstance(diagram, dict) or not isinstance(diagram.get("parts"), list):
        raise ValueError("Invalid case 22 diagram")
    parts = diagram["parts"]
    expected_parts = {
        "mega": "wokwi-arduino-mega", "rgb1": "wokwi-rgb-led",
        **{f"pot{i}": "wokwi-slide-potentiometer" for i in (1, 2, 3)},
    }
    if (
        len(parts) != len(expected_parts)
        or not all(isinstance(part, dict) and isinstance(part.get("id"), str) for part in parts)
        or {part["id"]: part.get("type") for part in parts} != expected_parts
    ):
        raise ValueError("Case 22 components differ from the supported circuit")
    rgb = next(part for part in parts if part["id"] == "rgb1")
    attrs = rgb.get("attrs")
    if not isinstance(attrs, dict) or attrs.get("common") != "cathode":
        raise ValueError("Case 22 requires a common-cathode RGB LED")
    expected_connections = {
        frozenset(pair) for pair in (
            *((f"pot{i}:{terminal}", target) for i in (1, 2, 3) for terminal, target in (
                ("GND", "mega:GND.1"), ("VCC", "mega:5V"), ("SIG", f"mega:A{i + 2}"),
            )),
            ("mega:GND.1", "rgb1:COM"), ("mega:2", "rgb1:R"),
            ("mega:3", "rgb1:G"), ("mega:4", "rgb1:B"),
        )
    }
    connections = diagram.get("connections")
    if (
        not isinstance(connections, list) or len(connections) != len(expected_connections)
        or not all(isinstance(c, list) and len(c) >= 2 and all(isinstance(x, str) for x in c[:2])
                   for c in connections)
        or {frozenset(c[:2]) for c in connections} != expected_connections
    ):
        raise ValueError("Case 22 wiring differs from the supported circuit")
    expected = [
        (0.5, ("max", "min", "min"), "red"),
        (1.0, ("max", "max", "min"), "yellow"),
        (1.5, ("max", "max", "max"), "white"),
    ]
    scenarios = []
    if len(case.tests) != len(expected):
        raise ValueError("Case 22 tests differ from supported static states")
    for test, (time, values, color) in zip(case.tests, expected):
        state = test.get("state")
        if (
            test.get("time") != time or not isinstance(state, dict)
            or tuple(state.get(f"pot{i}") for i in (1, 2, 3)) != values or state.get("rgb1") != color
        ):
            raise ValueError("Case 22 tests differ from supported static states")
        scenarios.append(((1.0 if values[0] == "max" else 0.0,
                           1.0 if values[1] == "max" else 0.0,
                           1.0 if values[2] == "max" else 0.0), color))
    return scenarios


def verify_case22(
    case: DevelopmentCase, source: str, work_dir: Path, deno: str = "deno", *,
    with_transitions: bool = False, with_intermediate: bool = False,
) -> dict:
    scenarios = case22_scenarios(case)
    build = compile_sketch(source, mock_mode=False, work_dir=work_dir, board="mega")
    report = {
        "kind": "embedbench_case22_static_states",
        "scope": "Three independent static states; optional added transition check, incomplete Mega simulation",
        "case_id": 22, "source_sha256": hashlib.sha256(source.encode()).hexdigest(),
        "build": build.model_dump(mode="json"), "scenarios": [],
    }
    if build.status != BuildStatus.SUCCESS or not build.hex_path:
        report["status"] = "build_failed"
        return report
    for inputs, color in scenarios:
        trace = simulate_case22(Path(build.hex_path), inputs, deno)
        duties = [channel.high_cycles / WINDOW_CYCLES for channel in trace.channels]
        passed = all(
            channel.undefined_cycles == 0 and abs(duty - expected) <= 0.01
            for channel, duty, expected in zip(trace.channels, duties, inputs)
        )
        report["scenarios"].append({
            "kind": "benchmark_static_state",
            "inputs": inputs, "expected_color": color, "duties": duties,
            "passed": passed, "trace": trace.model_dump(mode="json"),
        })
    if with_intermediate:
        for inputs in ((0.0, 0.0, 0.0), (0.25, 0.5, 0.75), (0.75, 0.25, 0.5)):
            trace = simulate_case22(Path(build.hex_path), inputs, deno)
            duties = [channel.high_cycles / WINDOW_CYCLES for channel in trace.channels]
            passed = all(
                channel.undefined_cycles == 0 and abs(duty - expected) <= 0.04
                for channel, duty, expected in zip(trace.channels, duties, inputs)
            )
            report["scenarios"].append({
                "kind": "additional_brightness", "inputs": inputs, "expected_duties": inputs,
                "tolerance": 0.04, "duties": duties, "passed": passed,
                "trace": trace.model_dump(mode="json"),
            })
    if with_transitions:
        trace = simulate_case22_transitions(Path(build.hex_path), deno)
        checks = []
        for window, (inputs, color) in zip(trace.windows, scenarios):
            duties = [channel.high_cycles / WINDOW_CYCLES for channel in window.channels]
            passed = all(
                channel.undefined_cycles == 0 and abs(duty - expected) <= 0.01
                for channel, duty, expected in zip(window.channels, duties, inputs)
            )
            checks.append({"expected_color": color, "duties": duties, "passed": passed})
        report["transition_check"] = {
            "scope": "Additional 50 ms-settle transitions, not the benchmark's timestamps",
            "checks": checks, "trace": trace.model_dump(mode="json"),
        }
    report["status"] = (
        "bounded_pass"
        if all(item["passed"] for item in report["scenarios"])
        and (not with_transitions or all(item["passed"] for item in checks))
        else "bounded_fail"
    )
    return report
