"""Local model generation with compile-only feedback on selected development cases."""

import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any

import httpx

from simloop.agents.local_blink import MODEL, MODEL_DIGEST, _generate
from simloop.baselines.baseline_b0 import _strip_fences
from simloop.experiments.embedbench_development import DevelopmentCase
from simloop.harness.compiler import compile_sketch
from simloop.state import BuildStatus

SYSTEM = (
    "Generate complete Arduino Mega 2560 firmware for the supplied task and circuit. "
    "Return only the complete Arduino C++ sketch, without markdown or explanations. "
    "The firmware must define setup() and loop(). Use only Arduino AVR core libraries "
    "and Servo.h; do not invent or depend on other libraries."
)


def _save(path: Path, report: dict[str, Any]) -> None:
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    os.replace(temp, path)


def run_case(case: DevelopmentCase, run_dir: Path, *, max_attempts: int = 3) -> dict[str, Any]:
    if not run_dir.is_dir() or max_attempts < 1:
        raise ValueError("An existing run directory and positive attempt limit are required")
    if (run_dir / "trajectory.json").exists():
        raise FileExistsError("Trajectory already exists")
    if len(case.diagram) != 1:
        raise ValueError("Expected one circuit diagram")
    diagram = next(iter(case.diagram.values()))
    if not isinstance(diagram, dict) or not isinstance(diagram.get("parts"), list):
        raise ValueError("Invalid circuit diagram")
    boards = [part["type"] for part in diagram["parts"] if part.get("type", "").startswith("wokwi-arduino-")]
    if boards != ["wokwi-arduino-mega"]:
        raise ValueError("Only diagram-specified Arduino Mega development cases are supported")
    report: dict[str, Any] = {
        "kind": "embedbench_development_compile_only",
        "case_id": case.case_id,
        "board": "arduino:avr:mega",
        "model": MODEL,
        "model_digest": MODEL_DIGEST,
        "scope": "Development case; compilation only, no simulation or behavioral correctness verdict",
        "status": "running",
        "attempts": [],
    }
    report_path = run_dir / "trajectory.json"
    _save(report_path, report)
    prompt = (
        "Implement this development task for the Mega 2560 in the provided circuit diagram. "
        "The board in the diagram takes precedence over any conflicting board label in the task text.\n\n"
        f"Task:\n{case.problem}\n\nCircuit diagram:\n{json.dumps(diagram, sort_keys=True)}"
    )
    previous_source = None
    feedback = None
    for index in range(1, max_attempts + 1):
        current_prompt = prompt
        if feedback is not None:
            current_prompt += f"\n\nPrevious sketch:\n{previous_source}\n\nCompiler feedback:\n{feedback}\nFix and return the entire sketch."
        payload = {
            "model": MODEL, "system": SYSTEM, "prompt": current_prompt, "stream": False,
            "options": {"temperature": 0, "seed": 42, "num_predict": 2048},
        }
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
        attempt = {
            "number": index, "prompt": current_prompt, "system": SYSTEM, "options": payload["options"],
            "raw_response": data["response"], "source": source,
            "source_sha256": hashlib.sha256(source.encode()).hexdigest(),
            "feedback_from_previous_attempt": feedback,
            "prompt_tokens": data.get("prompt_eval_count"), "output_tokens": data.get("eval_count"),
            "status": "compiling",
        }
        report["attempts"].append(attempt)
        _save(report_path, report)
        try:
            build = compile_sketch(source, mock_mode=False, work_dir=run_dir, board="mega")
        except OSError as exc:
            attempt["status"] = "error"
            report["status"] = "error"
            report["error"] = f"Compilation infrastructure error: {exc}"
            break
        attempt["build"] = build.model_dump(mode="json")
        if build.status == BuildStatus.SUCCESS:
            attempt["status"] = "compile_success"
            report["status"] = "compiled_unverified"
            break
        if build.status != BuildStatus.COMPILE_ERROR or not re.search(
            r"(?m)^.*\bsketch\.ino:\d+(?::\d+)?: error:", build.stderr
        ):
            attempt["status"] = "error"
            report["status"] = "error"
            report["error"] = f"Compilation infrastructure or unclassified error: {build.stderr}"
            break
        attempt["status"] = "compile_failed"
        previous_source = source
        feedback = build.stderr
        _save(report_path, report)
    else:
        report["status"] = "attempt_limit_reached"
    _save(report_path, report)
    return report
