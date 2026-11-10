"""Shared, bounded verification of the two supported AVR sample scenarios."""

from pathlib import Path
from typing import Any

from simloop.harness.avr8js import simulate_uno
from simloop.harness.button_evaluation import BUTTON_STIMULI, DURATION_MS, evaluate_button
from simloop.harness.compiler import compile_sketch
from simloop.harness.trace_evaluation import evaluate_blink
from simloop.state import BuildStatus

SCENARIOS = ("blink", "button")


def verify_avr(source: str, scenario: str, output_dir: Path, deno: str = "deno") -> dict[str, Any]:
    if scenario not in SCENARIOS:
        raise ValueError(f"Unsupported AVR verification scenario: {scenario}")
    build = compile_sketch(source, mock_mode=False, work_dir=output_dir)
    if build.status != BuildStatus.SUCCESS:
        raise RuntimeError(f"Compilation failed ({build.status.value}): {build.stderr}")
    if not build.hex_path:
        raise RuntimeError("Compilation did not provide HEX firmware")

    if scenario == "blink":
        trace = simulate_uno(Path(build.hex_path), deno=deno)
        evaluation = evaluate_blink(
            [event for event in trace.events if event.time_us >= 100_000],
            pin=13, dwell_ms=500, tolerance_ms=50,
        )
        scope = "Uno pin 13 blink, 2500 ms run; first 100 ms excluded; not indefinite behavior"
    else:
        trace = simulate_uno(
            Path(build.hex_path), duration_ms=DURATION_MS, deno=deno, stimuli=BUTTON_STIMULI,
        )
        evaluation = evaluate_button(trace.events, trace.duration_ms)
        scope = "Uno pin 2 active-low button and pin 13 LED; bounded 1.5 s scenario"

    return {
        "scope": scope,
        "build": build.model_dump(mode="json"),
        "trace": trace.model_dump(mode="json"),
        "evaluation": {
            "passed": evaluation.passed,
            "reason": evaluation.reason,
            "transitions_checked": evaluation.transitions_checked,
        },
    }
