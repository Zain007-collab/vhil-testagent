"""Bounded local-model repair using the experimental case 7 verifier."""

import hashlib
import re
from pathlib import Path
from typing import Any

import httpx

from simloop.agents.local_blink import MODEL, MODEL_DIGEST, _generate
from simloop.baselines.baseline_b0 import _strip_fences
from simloop.experiments.embedbench_compile_agent import SYSTEM, _save
from simloop.experiments.embedbench_development import DevelopmentCase
from simloop.harness.mega_case7 import case7_scenarios, verify_case7


def _feedback(result: dict[str, Any]) -> str:
    if result["status"] == "build_failed":
        build = result["build"]
        if build["status"] == "compile_error" and re.search(
            r"(?m)^.*\bsketch\.ino:\d+(?::\d+)?: error:", build["stderr"]
        ):
            return f"Compiler error:\n{build['stderr']}"
        raise RuntimeError(f"Compilation infrastructure or unclassified error: {build['stderr']}")
    if result["status"] != "bounded_fail":
        raise RuntimeError(f"Unexpected verification status: {result['status']}")
    lines = []
    if any(not check["passed"] and check["kind"] == "additional_transition" for check in result["scenarios"]):
        events = result["dynamic_trace"]["applied"]
        sequence = "; ".join(f"{event['time_us']} us: {event['values']}" for event in events)
        lines.append(f"Transition input sequence (pot1,pot2,pot3): {sequence}")
    for check in result["scenarios"]:
        if not check["passed"]:
            expected = check.get("expected", f"duty {check.get('expected_duty')}")
            window = check["trace"]
            context = "transition" if check["kind"] == "additional_transition" else "static after reset"
            lines.append(
                f"{context}, {window['start_ms']}-{window['end_ms']} ms, "
                f"pot1,pot2,pot3={check['inputs']}: expected {expected}; "
                f"observed high duty {check['duty']:.4f}, "
                f"undefined cycles {window['undefined_cycles']}"
            )
    if not lines:
        raise RuntimeError("Failed verification contained no failing scenarios")
    return "Bounded simulation observations:\n" + "\n".join(lines)


def run_case7_repair(
    case: DevelopmentCase, run_dir: Path, *, initial_source: str | None = None,
    max_attempts: int = 3, deno: str = "deno",
) -> dict[str, Any]:
    case7_scenarios(case)
    if not run_dir.is_dir() or not 1 <= max_attempts <= 5:
        raise ValueError("An existing run directory and an attempt limit from 1 to 5 are required")
    path = run_dir / "trajectory.json"
    if path.exists():
        raise FileExistsError("Trajectory already exists")
    if initial_source is not None and not initial_source.strip():
        raise ValueError("Initial sketch must not be empty")
    report: dict[str, Any] = {
        "kind": "embedbench_case7_local_repair", "case_id": 7,
        "model": MODEL, "model_digest": MODEL_DIGEST,
        "scope": "Development-only, eleven static checks and four transition windows; incomplete Mega simulation",
        "status": "running", "attempts": [],
    }
    _save(path, report)
    prompt = (
        "Implement this development task for Arduino Mega 2560; the circuit diagram specifies Mega "
        "despite the task's Uno label. The circuit has an LED connected from digital PWM pin 2 "
        "to ground, and three potentiometer signals on A3, A4, and A5 respectively. "
        "It contains no servo. Use analogWrite on the LED output, not the Servo library. "
        "Arduino map() returns an integer, so avoid using it to represent 0-to-1 fractional values.\n\n"
        f"Task:\n{case.problem}"
    )
    previous_source = None
    feedback = None
    for index in range(1, max_attempts + 1):
        current_prompt = prompt
        if feedback is not None:
            current_prompt += f"\n\nPrevious sketch:\n{previous_source}\n\n{feedback}\nFix and return the entire sketch."
        if index == 1 and initial_source is not None:
            source = initial_source
            metadata = {"action": "verify_supplied_sketch"}
        else:
            options = {"temperature": 0, "seed": 42, "num_predict": 2048}
            payload = {"model": MODEL, "system": SYSTEM, "prompt": current_prompt, "stream": False, "options": options}
            try:
                with httpx.Client(trust_env=False, timeout=300) as client:
                    data = _generate(client, payload)
                if not isinstance(data.get("response"), str) or data.get("done") is not True:
                    raise RuntimeError("Local model returned an invalid or incomplete response")
                source = _strip_fences(data["response"])
                if not source.strip() or data.get("done_reason") == "length":
                    raise RuntimeError("Local model returned empty or truncated firmware")
            except (httpx.HTTPError, OSError, RuntimeError, ValueError) as exc:
                report["status"] = "error"
                report["error"] = f"Model request failed: {exc}"
                break
            metadata = {
                "action": "generate" if feedback is None else "repair",
                "system": SYSTEM, "prompt": current_prompt, "options": options,
                "raw_response": data["response"], "prompt_tokens": data.get("prompt_eval_count"),
                "output_tokens": data.get("eval_count"),
            }
        attempt = {
            "number": index, "source": source, "source_sha256": hashlib.sha256(source.encode()).hexdigest(),
            "feedback_from_previous_attempt": feedback, "model": metadata, "status": "verifying",
        }
        report["attempts"].append(attempt)
        _save(path, report)
        try:
            result = verify_case7(case, source, run_dir, deno, with_intermediate=True, with_transitions=True)
            attempt["verification"] = result
            if result["status"] == "bounded_pass":
                attempt["status"] = "bounded_pass"
                report["status"] = "bounded_pass"
                break
            feedback = _feedback(result)
        except (OSError, RuntimeError, ValueError) as exc:
            attempt["status"] = "error"
            report["status"] = "error"
            report["error"] = str(exc)
            break
        attempt["status"] = result["status"]
        previous_source = source
        _save(path, report)
    else:
        report["status"] = "attempt_limit_reached"
    _save(path, report)
    return report
