"""Shared, bounded verification of the two supported AVR sample scenarios."""

from pathlib import Path
from dataclasses import asdict
import re
from typing import Any

from simloop.agents.test_intention import BlinkCheckIntention
from simloop.harness.avr8js import simulate_uno
from simloop.harness.button_evaluation import (
    BUTTON_STIMULI, DURATION_MS, RELEASE_BOUNCE_STIMULI,
    evaluate_button, evaluate_release_bounce,
)
from simloop.harness.compiler import compile_sketch
from simloop.harness.trace_evaluation import evaluate_blink
from simloop.state import BuildResult, BuildStatus

SCENARIOS = ("blink", "button")
BUTTON_SCENARIOS = ("basic", "release_bounce", "both")


class SourceCompilationError(RuntimeError):
    """Compiler reported an error at a sketch source location."""

    def __init__(self, build: BuildResult) -> None:
        super().__init__(f"Compilation failed ({build.status.value}): {build.stderr}")
        self.build = build


def verify_avr(
    source: str, scenario: str, output_dir: Path, deno: str = "deno", *,
    blink_intention: BlinkCheckIntention | None = None,
    button_scenario: str = "basic",
) -> dict[str, Any]:
    if scenario not in SCENARIOS:
        raise ValueError(f"Unsupported AVR verification scenario: {scenario}")
    if scenario != "blink" and blink_intention is not None:
        raise ValueError("A blink intention can only be used with the blink scenario")
    if button_scenario not in BUTTON_SCENARIOS:
        raise ValueError(f"Unsupported button scenario: {button_scenario}")
    if scenario != "button" and button_scenario != "basic":
        raise ValueError("A button scenario can only be used with the button verifier")
    build = compile_sketch(source, mock_mode=False, work_dir=output_dir)
    if build.status != BuildStatus.SUCCESS:
        if build.status == BuildStatus.COMPILE_ERROR and re.search(
            r"(?m)^.*\bsketch\.ino:\d+(?::\d+)?: (?:fatal )?error:", build.stderr
        ):
            raise SourceCompilationError(build)
        raise RuntimeError(f"Compilation failed ({build.status.value}): {build.stderr}")
    if not build.hex_path:
        raise RuntimeError("Compilation did not provide HEX firmware")

    if scenario == "blink":
        intention = blink_intention if blink_intention is not None else BlinkCheckIntention()
        trace = simulate_uno(Path(build.hex_path), duration_ms=intention.duration_ms, deno=deno)
        evaluation = evaluate_blink(
            [event for event in trace.events if event.time_us >= intention.startup_exclusion_ms * 1000],
            pin=intention.pin, dwell_ms=intention.dwell_ms,
            tolerance_ms=intention.tolerance_ms, min_intervals=intention.min_intervals,
        )
        scope = "Uno pin 13 blink, 2500 ms run; first 100 ms excluded; not indefinite behavior"
    elif button_scenario == "both":
        checks = {}
        for name, stimuli, evaluator in (
            ("basic", BUTTON_STIMULI, evaluate_button),
            ("release_bounce", RELEASE_BOUNCE_STIMULI, evaluate_release_bounce),
        ):
            trace = simulate_uno(Path(build.hex_path), duration_ms=DURATION_MS, deno=deno, stimuli=stimuli)
            evaluation = evaluator(trace.events, trace.duration_ms)
            checks[name] = {
                "trace": trace.model_dump(mode="json"),
                "evaluation": {
                    "passed": evaluation.passed,
                    "reason": evaluation.reason,
                    "transitions_checked": evaluation.transitions_checked,
                },
            }
        failed = [name for name, check in checks.items() if not check["evaluation"]["passed"]]
        def failure_reason(name: str) -> str:
            check = checks[name]
            inputs = [(event["time_us"], event["value"]) for event in check["trace"]["stimuli"]]
            outputs = [(event["time_us"], event["value"]) for event in check["trace"]["events"]]
            return (
                f"{name}: {check['evaluation']['reason']}; "
                f"pin 2 input (time_us, value): {inputs}; pin 13 output (time_us, value): {outputs}"
            )
        return {
            "scope": "Uno pin 2 active-low button and pin 13 LED; two bounded 1.5 s scenarios",
            "build": build.model_dump(mode="json"),
            "button_scenario": "both",
            "checks": checks,
            "evaluation": {
                "passed": not failed,
                "reason": "; ".join(failure_reason(name) for name in failed)
                if failed else "both button scenarios passed",
                "transitions_checked": sum(check["evaluation"]["transitions_checked"] for check in checks.values()),
            },
        }
    else:
        stimuli = BUTTON_STIMULI if button_scenario == "basic" else RELEASE_BOUNCE_STIMULI
        trace = simulate_uno(
            Path(build.hex_path), duration_ms=DURATION_MS, deno=deno, stimuli=stimuli,
        )
        evaluator = evaluate_button if button_scenario == "basic" else evaluate_release_bounce
        evaluation = evaluator(trace.events, trace.duration_ms)
        scope = "Uno pin 2 active-low button and pin 13 LED; bounded 1.5 s scenario"

    result = {
        "scope": scope,
        "build": build.model_dump(mode="json"),
        "trace": trace.model_dump(mode="json"),
        "evaluation": {
            "passed": evaluation.passed,
            "reason": evaluation.reason,
            "transitions_checked": evaluation.transitions_checked,
        },
    }
    if scenario == "blink":
        result["blink_intention"] = asdict(intention)
    else:
        result["button_scenario"] = button_scenario
    return result
