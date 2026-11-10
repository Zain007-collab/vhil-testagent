"""Wokwi simulation runner.

Supports two modes:
  - Live mode: unavailable until simulator integration is verified.
  - Mock mode: generates a synthetic GPIO trace from the source code to enable
    fully offline end-to-end testing.
"""

from __future__ import annotations

import re
import time
from typing import Any

from simloop.state import (
    BuildResult,
    BuildStatus,
    GpioEvent,
    RunResult,
    Schematic,
    SimStatus,
    TaskSpec,
)


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def run_simulation(
    task_spec: TaskSpec,
    build_result: BuildResult,
    schematic: Schematic,
    source_code: str = "",
    mock_mode: bool = True,
    api_key: str = "",
    timeout_seconds: int = 60,
) -> RunResult:
    """Run the firmware against the Wokwi simulator.

    Parameters
    ----------
    task_spec:
        Hardware and behavioural requirements for the task.
    build_result:
        Output of the compiler harness.
    schematic:
        Wokwi diagram descriptor.
    source_code:
        Original C++ source (used by mock mode only).
    mock_mode:
        Skip real API call; synthesise a trace from the source text.
    api_key:
        Reserved for future live integration.
    timeout_seconds:
        Reserved for future live integration.
    """
    if build_result.status != BuildStatus.SUCCESS:
        return RunResult(
            sim_status=SimStatus.FAIL,
            build_result=build_result,
            assertions_failed=["Build did not succeed; simulation skipped"],
            verdict=False,
        )

    if mock_mode:
        return _mock_simulate(task_spec, build_result, source_code)
    return RunResult(
        sim_status=SimStatus.ERROR,
        build_result=build_result,
        assertions_failed=["Live simulation is not yet implemented or verified"],
        verdict=False,
    )


# ---------------------------------------------------------------------------
# Mock simulator
# ---------------------------------------------------------------------------

# Heuristics that map source patterns → likely GPIO events for common tasks
_BLINK_PATTERN = re.compile(
    r"digitalWrite\s*\(\s*(?P<pin>\d+)\s*,\s*(?P<val>HIGH|LOW)\s*\)",
    re.IGNORECASE,
)
_DELAY_PATTERN = re.compile(r"delay\s*\(\s*(?P<ms>\d+)\s*\)")


def _mock_simulate(
    task_spec: TaskSpec,
    build_result: BuildResult,
    source_code: str,
) -> RunResult:
    start = time.monotonic()
    gpio_trace: list[GpioEvent] = []
    time_us = 0

    # Parse digitalWrite / delay sequences to build a synthetic GPIO trace
    tokens = _tokenise_calls(source_code)
    for tok in tokens:
        if tok["kind"] == "delay":
            time_us += tok["ms"] * 1000
        elif tok["kind"] == "digital_write":
            gpio_trace.append(GpioEvent(
                time_us=time_us,
                pin=tok["pin"],
                value=1 if tok["value"] == "HIGH" else 0,
            ))

    # Evaluate task assertions against the trace
    passed, failed = _evaluate_assertions(task_spec, gpio_trace, source_code)

    duration_ms = (time.monotonic() - start) * 1000
    verdict = len(failed) == 0 and len(passed) > 0

    return RunResult(
        sim_status=SimStatus.PASS if verdict else SimStatus.FAIL,
        build_result=build_result,
        gpio_trace=gpio_trace,
        serial_output="[mock] Serial output not available in mock mode",
        assertions_passed=passed,
        assertions_failed=failed,
        duration_ms=duration_ms,
        verdict=verdict,
    )


def _tokenise_calls(source: str) -> list[dict[str, Any]]:
    """Extract digitalWrite / delay calls in textual order."""
    events: list[tuple[int, dict[str, Any]]] = []

    for m in _BLINK_PATTERN.finditer(source):
        events.append((m.start(), {
            "kind": "digital_write",
            "pin": int(m.group("pin")),
            "value": m.group("val").upper(),
        }))

    for m in _DELAY_PATTERN.finditer(source):
        events.append((m.start(), {
            "kind": "delay",
            "ms": int(m.group("ms")),
        }))

    events.sort(key=lambda x: x[0])
    return [e[1] for e in events]


def _evaluate_assertions(
    task_spec: TaskSpec,
    gpio_trace: list[GpioEvent],
    source_code: str,
) -> tuple[list[str], list[str]]:
    passed: list[str] = []
    failed: list[str] = []

    for req in task_spec.behavioral_requirements:
        req_lower = req.lower()
        ok = _check_requirement(req_lower, gpio_trace, source_code)
        (passed if ok else failed).append(req)

    # If no requirements defined, treat non-empty trace as a weak pass
    if not task_spec.behavioral_requirements:
        if gpio_trace:
            passed.append("GPIO activity detected (no formal assertions defined)")
        else:
            failed.append("No GPIO activity detected and no formal assertions defined")

    return passed, failed


def _check_requirement(
    req: str,
    gpio_trace: list[GpioEvent],
    source_code: str,
) -> bool:
    """Heuristic requirement checker for mock mode."""
    src_lower = source_code.lower()

    if "blink" in req or "toggle" in req:
        highs = [e for e in gpio_trace if e.value == 1]
        lows = [e for e in gpio_trace if e.value == 0]
        return len(highs) >= 1 and len(lows) >= 1

    if "debounce" in req or "button" in req:
        return "digitalread" in src_lower and "millis" in src_lower

    if "delay" in req:
        return "delay" in src_lower

    if "setup" in req:
        return "void setup()" in source_code

    if "loop" in req:
        return "void loop()" in source_code

    # Default: presence of key term in source
    keyword = req.split()[0]
    return keyword in src_lower
