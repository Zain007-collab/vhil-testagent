"""Bounded local firmware verification loop with explicit candidate providers."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any, Protocol

from simloop.harness.avr_verification import SCENARIOS, verify_avr


class CandidateProvider(Protocol):
    def next_candidate(self, feedback: str | None) -> str | None:
        """Return the next draft, or None when no further draft is available."""


class FileCandidates:
    """Replay user-provided drafts; this is not an LLM or automatic repair."""

    def __init__(self, paths: list[Path]) -> None:
        self._paths = iter(paths)

    def next_candidate(self, feedback: str | None) -> str | None:
        path = next(self._paths, None)
        return None if path is None else path.read_text(encoding="utf-8")


def _save_report(path: Path, report: dict[str, Any]) -> None:
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def run_replay(
    scenario: str,
    provider: CandidateProvider,
    run_dir: Path,
    *,
    max_attempts: int = 3,
    deno: str = "deno",
    kind: str = "local_candidate_replay",
    provider_name: str = "user_supplied_candidates",
    scope: str = "bounded AVR scenarios only; no LLM generation or automatic repair",
    candidate_actions: dict[int, str] | None = None,
) -> dict[str, Any]:
    """Verify supplied drafts in order; retry only failed behavioral checks."""
    if scenario not in SCENARIOS:
        raise ValueError(f"Unsupported scenario: {scenario}")
    if max_attempts < 1:
        raise ValueError("max_attempts must be at least one")
    if not run_dir.is_dir():
        raise ValueError("run_dir must be an existing directory")
    report_path = run_dir / "trajectory.json"
    if report_path.exists():
        raise FileExistsError(f"Trajectory already exists: {report_path}")
    report: dict[str, Any] = {
        "kind": kind,
        "scenario": scenario,
        "provider": provider_name,
        "status": "running",
        "max_attempts": max_attempts,
        "scope": scope,
        "attempts": [],
    }
    _save_report(report_path, report)
    feedback: str | None = None

    for index in range(1, max_attempts + 1):
        try:
            source = provider.next_candidate(feedback)
        except (OSError, ValueError, RuntimeError) as exc:
            report["status"] = "error"
            report["error"] = f"Candidate provider failed: {exc}"
            break
        if source is None:
            report["status"] = "candidates_exhausted"
            break
        if not isinstance(source, str) or not source.strip():
            report["status"] = "error"
            report["error"] = "Candidate must be non-empty firmware text"
            break
        attempt: dict[str, Any] = {
            "number": index,
            "feedback_from_previous_attempt": feedback,
            "source": source,
            "source_sha256": hashlib.sha256(source.encode("utf-8")).hexdigest(),
            "status": "verifying",
        }
        if candidate_actions and index in candidate_actions:
            attempt["action"] = candidate_actions[index]
        report["attempts"].append(attempt)
        _save_report(report_path, report)
        try:
            result = verify_avr(source, scenario, run_dir, deno)
        except (OSError, RuntimeError, ValueError) as exc:
            attempt["status"] = "error"
            attempt["error"] = str(exc)
            report["status"] = "error"
            report["error"] = str(exc)
            break
        attempt["result"] = result
        if result["evaluation"]["passed"]:
            attempt["status"] = "bounded_pass"
            report["status"] = "bounded_pass"
            break
        attempt["status"] = "behavior_failed"
        feedback = result["evaluation"]["reason"]
        _save_report(report_path, report)
    else:
        report["status"] = "attempt_limit_reached"

    _save_report(report_path, report)
    return report
