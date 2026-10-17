"""Wokwi simulation runner.

Supports two modes:
  - Live mode: calls the Wokwi REST API with a compiled hex and diagram.json,
    polls for results, and parses the GPIO trace.
  - Mock mode: generates a synthetic GPIO trace from the source code to enable
    fully offline end-to-end testing.
"""

from __future__ import annotations

import json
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
        Wokwi API key (required in live mode).
    timeout_seconds:
        Wall-clock budget for the simulation call.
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
    return _live_simulate(task_spec, build_result, schematic, api_key, timeout_seconds)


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


# ---------------------------------------------------------------------------
# Live Wokwi API client
# ---------------------------------------------------------------------------

def _live_simulate(
    task_spec: TaskSpec,
    build_result: BuildResult,
    schematic: Schematic,
    api_key: str,
    timeout_seconds: int,
) -> RunResult:
    try:
        import httpx  # lazy import — not needed in mock mode
    except ImportError:
        return RunResult(
            sim_status=SimStatus.ERROR,
            build_result=build_result,
            assertions_failed=["httpx not installed; cannot run live simulation"],
        )

    if not api_key:
        return RunResult(
            sim_status=SimStatus.ERROR,
            build_result=build_result,
            assertions_failed=["WOKWI_API_KEY not set; cannot run live simulation"],
        )

    diagram = _build_diagram(schematic, task_spec)
    payload = {
        "firmware": build_result.hex_path or "",
        "diagram": diagram,
        "timeoutMs": task_spec.time_budget_ms,
    }

    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    base_url = "https://wokwi.com/api/v1"

    start = time.monotonic()
    try:
        with httpx.Client(timeout=timeout_seconds) as client:
            resp = client.post(f"{base_url}/simulate", json=payload, headers=headers)
            resp.raise_for_status()
            job = resp.json()
            job_id = job["id"]

            # Poll until done
            while True:
                elapsed = time.monotonic() - start
                if elapsed > timeout_seconds:
                    return RunResult(
                        sim_status=SimStatus.TIMEOUT,
                        build_result=build_result,
                        assertions_failed=["Simulation polling timed out"],
                        duration_ms=elapsed * 1000,
                    )
                poll = client.get(
                    f"{base_url}/simulate/{job_id}",
                    headers=headers,
                )
                poll.raise_for_status()
                data = poll.json()
                if data.get("status") in ("done", "error", "timeout"):
                    break
                time.sleep(0.5)

            return _parse_live_result(data, build_result, task_spec, start)

    except Exception as exc:  # noqa: BLE001
        return RunResult(
            sim_status=SimStatus.ERROR,
            build_result=build_result,
            assertions_failed=[f"Simulation API error: {exc}"],
            duration_ms=(time.monotonic() - start) * 1000,
        )


def _build_diagram(schematic: Schematic, task_spec: TaskSpec) -> dict[str, Any]:
    if schematic.raw_json:
        return json.loads(schematic.raw_json)
    return {
        "version": schematic.version,
        "author": schematic.author,
        "editor": schematic.editor,
        "parts": schematic.parts,
        "connections": schematic.connections,
    }


def _parse_live_result(
    data: dict[str, Any],
    build_result: BuildResult,
    task_spec: TaskSpec,
    start: float,
) -> RunResult:
    status_str = data.get("status", "error")
    sim_status = {
        "done": SimStatus.PASS,
        "timeout": SimStatus.TIMEOUT,
        "error": SimStatus.ERROR,
    }.get(status_str, SimStatus.FAIL)

    gpio_trace = [
        GpioEvent(time_us=e["t"], pin=e["pin"], value=e["v"])
        for e in data.get("gpioTrace", [])
    ]

    passed, failed = _evaluate_assertions(task_spec, gpio_trace, "")
    verdict = sim_status == SimStatus.PASS and len(failed) == 0

    return RunResult(
        sim_status=sim_status,
        build_result=build_result,
        gpio_trace=gpio_trace,
        serial_output=data.get("serialOutput", ""),
        assertions_passed=passed,
        assertions_failed=failed,
        duration_ms=(time.monotonic() - start) * 1000,
        verdict=verdict,
    )
