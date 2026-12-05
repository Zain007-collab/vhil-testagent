"""Reproducible bounded reference checks for selected development cases."""

import hashlib
from pathlib import Path
from typing import Any

from simloop.experiments.embedbench_development import DevelopmentCase
from simloop.harness.mega_case7 import verify_case7
from simloop.harness.mega_case16 import verify_case16
from simloop.harness.mega_case22 import verify_case22
from simloop.harness.mega_case29 import verify_case29
from simloop.harness.mega_case35_36 import verify_shift_pots
from simloop.harness.mega_case44 import verify_case44

SUPPORTED_IDS = (7, 16, 22, 29, 35, 36, 44)


def audit_reference(case: DevelopmentCase, work_dir: Path, deno: str = "deno") -> dict[str, Any]:
    if case.case_id not in SUPPORTED_IDS:
        raise ValueError(f"No bounded development adapter for case {case.case_id}")
    if case.case_id == 7:
        return verify_case7(case, case.reference_source, work_dir, deno, with_intermediate=True, with_transitions=True)
    if case.case_id == 16:
        return verify_case16(case, case.reference_source, work_dir, deno)
    if case.case_id == 22:
        return verify_case22(case, case.reference_source, work_dir, deno, with_transitions=True, with_intermediate=True)
    if case.case_id == 29:
        return verify_case29(case, case.reference_source, work_dir, deno, with_intermediate=True)
    if case.case_id in (35, 36):
        return verify_shift_pots(case, case.reference_source, work_dir, deno, with_extra=True)
    return verify_case44(case, case.reference_source, work_dir, deno, with_extra=True)


def audit_references(cases: list[DevelopmentCase], work_dir: Path, deno: str = "deno") -> dict[str, Any]:
    if not cases or len({case.case_id for case in cases}) != len(cases):
        raise ValueError("Provide at least one distinct development case")
    if any(case.case_id not in SUPPORTED_IDS for case in cases):
        raise ValueError("A selected case has no bounded development adapter")
    if not work_dir.is_dir():
        raise ValueError("work_dir must be an existing directory")
    report: dict[str, Any] = {
        "kind": "embedbench_development_bounded_reference_audit",
        "scope": "Development reference sketches only; limited simulations, not held-out or E1-E6 results",
        "cases": [],
    }
    for case in cases:
        try:
            result = audit_reference(case, work_dir, deno)
        except (OSError, RuntimeError, ValueError) as exc:
            result = {
                "case_id": case.case_id, "status": "error",
                "source_sha256": hashlib.sha256(case.reference_source.encode("utf-8")).hexdigest(),
                "error": str(exc),
            }
        report["cases"].append(result)
    report["summary"] = {
        status: sum(case["status"] == status for case in report["cases"])
        for status in ("bounded_pass", "bounded_fail", "build_failed", "error")
    }
    return report
