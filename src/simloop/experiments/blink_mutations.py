"""Exploratory mutation checks against the fixed AVR blink scenario."""

from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path
from typing import Any

from simloop.harness.avr_verification import verify_avr
from simloop.harness.mutant_generator import generate_mutants


def _save(path: Path, report: dict[str, Any]) -> None:
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def run_blink_mutations(source: str, run_dir: Path, deno: str = "deno") -> dict[str, Any]:
    """Run reference and generated mutants; tool errors never count as detections."""
    if not source.strip():
        raise ValueError("Reference source must be non-empty")
    if not run_dir.is_dir():
        raise ValueError("run_dir must be an existing directory")
    report_path = run_dir / "report.json"
    if report_path.exists():
        raise FileExistsError(f"Report already exists: {report_path}")

    mutants = generate_mutants(source)
    if not mutants:
        raise ValueError("No mutants generated for reference source")
    candidates = [("reference", "reference", "Unmodified source", source)] + [
        (m.mutant_id, m.operator, m.description, m.mutated_code) for m in mutants
    ]
    report: dict[str, Any] = {
        "kind": "exploratory_blink_mutations",
        "split": "development_only",
        "scope": (
            "Fixed 2.5 s AVR pin 13 blink scenario; generated mutations may be "
            "equivalent or invalid; not an E1-E6 result or held-out evaluation"
        ),
        "status": "running",
        "reference_sha256": hashlib.sha256(source.encode("utf-8")).hexdigest(),
        "cases": [],
    }
    _save(report_path, report)
    for candidate_id, operator, description, code in candidates:
        case: dict[str, Any] = {
            "id": candidate_id,
            "operator": operator,
            "description": description,
            "source": code,
            "source_sha256": hashlib.sha256(code.encode("utf-8")).hexdigest(),
            "status": "running",
        }
        report["cases"].append(case)
        _save(report_path, report)
        start = time.monotonic()
        try:
            result = verify_avr(code, "blink", run_dir, deno)
            case["result"] = result
            case["status"] = "passed" if result["evaluation"]["passed"] else "behavior_failed"
        except (OSError, RuntimeError, ValueError) as exc:
            case["status"] = "error"
            case["error"] = str(exc)
        case["elapsed_ms"] = (time.monotonic() - start) * 1000
        _save(report_path, report)

    mutation_cases = report["cases"][1:]
    counts = {
        status: sum(case["status"] == status for case in mutation_cases)
        for status in ("passed", "behavior_failed", "error")
    }
    report["summary"] = {
        "reference_passed": report["cases"][0]["status"] == "passed",
        "generated_mutants": len(mutation_cases),
        "mutants_behavior_failed": counts["behavior_failed"],
        "mutants_passed": counts["passed"],
        "mutants_error": counts["error"],
    }
    report["status"] = (
        "completed" if report["summary"]["reference_passed"] and counts["error"] == 0 else "incomplete"
    )
    _save(report_path, report)
    return report
