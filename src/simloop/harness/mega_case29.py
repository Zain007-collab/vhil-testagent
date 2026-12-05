"""Static section endpoint checks for EmbedBench development case 29."""

import hashlib
import json
import math
import shutil
import subprocess
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from simloop.experiments.embedbench_development import DevelopmentCase
from simloop.harness.compiler import compile_sketch
from simloop.harness.mega_case7 import ROOT, WINDOW_CYCLES
from simloop.harness.mega_case22 import ChannelTrace
from simloop.state import BuildStatus

RUNNER = Path(__file__).with_name("avr8js_mega_case29.js")


class Case29Trace(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    simulator: str
    inputs: list[float]
    pins: list[int]
    start_ms: int
    end_ms: int
    channels: list[ChannelTrace]


def simulate_case29(hex_path: Path, inputs: tuple[float, float, float], deno: str = "deno") -> Case29Trace:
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
        raise RuntimeError("Mega case 29 simulation exceeded 120 seconds") from exc
    if proc.returncode:
        raise RuntimeError(f"Mega case 29 simulation failed: {proc.stderr.strip()}")
    try:
        trace = Case29Trace.model_validate_json(proc.stdout)
    except ValueError as exc:
        raise RuntimeError(f"Invalid Mega case 29 simulator output: {exc}") from exc
    if (
        trace.simulator != "avr8js-mega-case29" or trace.inputs != values or trace.pins != list(range(2, 12))
        or trace.start_ms != 50 or trace.end_ms != 100 or len(trace.channels) != 10
        or any(c.high_cycles + c.low_cycles + c.undefined_cycles != WINDOW_CYCLES for c in trace.channels)
    ):
        raise RuntimeError("Mega case 29 simulator output does not match the requested run")
    return trace


def case29_scenarios(case: DevelopmentCase) -> list[tuple[tuple[float, float, float], list[int]]]:
    if case.case_id != 29 or len(case.diagram) != 1:
        raise ValueError("Only development case 29 is supported")
    diagram = next(iter(case.diagram.values()))
    if not isinstance(diagram, dict) or not isinstance(diagram.get("parts"), list):
        raise ValueError("Invalid case 29 diagram")
    parts = diagram["parts"]
    expected_parts = {
        "mega": "wokwi-arduino-mega", "bargraph1": "wokwi-led-bar-graph",
        **{f"pot{i}": "wokwi-slide-potentiometer" for i in (1, 2, 3)},
    }
    if (
        len(parts) != len(expected_parts)
        or not all(isinstance(part, dict) and isinstance(part.get("id"), str) for part in parts)
        or {part["id"]: part.get("type") for part in parts} != expected_parts
    ):
        raise ValueError("Case 29 components differ from the supported circuit")
    expected_connections = {
        frozenset(pair) for pair in (
            *((f"pot{i}:{terminal}", target) for i in (1, 2, 3) for terminal, target in (
                ("GND", "mega:GND.1"), ("VCC", "mega:5V"), ("SIG", f"mega:A{i + 2}"),
            )),
            *((f"mega:{i + 1}", f"bargraph1:A{i}") for i in range(1, 11)),
            *(("mega:GND.1", f"bargraph1:C{i}") for i in range(1, 11)),
        )
    }
    connections = diagram.get("connections")
    if (
        not isinstance(connections, list) or len(connections) != len(expected_connections)
        or not all(isinstance(c, list) and len(c) >= 2 and all(isinstance(x, str) for x in c[:2])
                   for c in connections)
        or {frozenset(c[:2]) for c in connections} != expected_connections
    ):
        raise ValueError("Case 29 wiring differs from the supported circuit")
    expected = [
        (("0%", "0%", "100%"), "LEDs 0-2: off, LEDs 3-5: off, LEDs 6-9: on"),
        (("0%", "100%", "100%"), "LEDs 0-2: off, LEDs 3-5: on, LEDs 6-9: on"),
        (("100%", "100%", "100%"), "LEDs 0-2: on, LEDs 3-5: on, LEDs 6-9: on"),
    ]
    if len(case.tests) != len(expected):
        raise ValueError("Case 29 tests differ from supported static states")
    scenarios = []
    for test, (values, description) in zip(case.tests, expected):
        state = test.get("state")
        if (
            test.get("time") != 0.5 or not isinstance(state, dict)
            or tuple(state.get(f"pot{i}") for i in (1, 2, 3)) != values
            or state.get("bargraph1") != description
        ):
            raise ValueError("Case 29 tests differ from supported static states")
        inputs = tuple(1.0 if value == "100%" else 0.0 for value in values)
        scenarios.append(((inputs[0], inputs[1], inputs[2]),
                          [int(inputs[0])] * 3 + [int(inputs[1])] * 3 + [int(inputs[2])] * 4))
    return scenarios


def verify_case29(
    case: DevelopmentCase, source: str, work_dir: Path, deno: str = "deno", *,
    with_intermediate: bool = False,
) -> dict:
    scenarios = case29_scenarios(case)
    build = compile_sketch(source, mock_mode=False, work_dir=work_dir, board="mega")
    report = {
        "kind": "embedbench_case29_static_sections",
        "scope": "Three independent reset runs; timed transitions and full Mega behavior are not tested",
        "case_id": 29, "source_sha256": hashlib.sha256(source.encode()).hexdigest(),
        "build": build.model_dump(mode="json"), "scenarios": [],
    }
    if build.status != BuildStatus.SUCCESS or not build.hex_path:
        report["status"] = "build_failed"
        return report
    checks = [(inputs, expected, "benchmark_static_state") for inputs, expected in scenarios]
    if with_intermediate:
        checks.extend((
            ((0.0, 0.0, 0.0), [0] * 10, "additional_section_count"),
            ((0.5, 0.75, 0.5), [1, 0, 0, 1, 1, 0, 1, 1, 0, 0], "additional_section_count"),
            ((0.75, 0.5, 0.75), [1, 1, 0, 1, 0, 0, 1, 1, 1, 0], "additional_section_count"),
        ))
    for inputs, expected, kind in checks:
        trace = simulate_case29(Path(build.hex_path), inputs, deno)
        duties = [channel.high_cycles / WINDOW_CYCLES for channel in trace.channels]
        passed = all(
            channel.undefined_cycles == 0 and abs(duty - value) <= 0.01
            for channel, duty, value in zip(trace.channels, duties, expected)
        )
        report["scenarios"].append({
            "kind": kind, "inputs": inputs, "expected_leds": expected, "duties": duties,
            "passed": passed, "trace": trace.model_dump(mode="json"),
        })
    report["status"] = "bounded_pass" if all(item["passed"] for item in report["scenarios"]) else "bounded_fail"
    return report
