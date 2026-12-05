"""Load and audit the first twenty pinned EmbedBench development cases."""

import ast
from collections import Counter
import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from simloop.experiments.embedbench_split import DATASET_SHA256, build_split
from simloop.harness.compiler import compile_sketch


@dataclass(frozen=True)
class DevelopmentCase:
    case_id: int
    problem: str
    diagram: dict[str, Any]
    reference_source: str
    tests: list[dict[str, Any]]


def load_first_twenty(dataset_bytes: bytes) -> list[DevelopmentCase]:
    split = build_split(dataset_bytes)
    selected = split["development"][:20]
    records = {row["id"]: row for row in json.loads(dataset_bytes) if row["id"] in selected}
    if set(records) != set(selected):
        raise ValueError("Selected development cases are missing")
    cases = []
    for case_id in selected:
        row = records[case_id]
        try:
            diagram = ast.literal_eval(row["diagram"])
            parsed_tests = []
            for entry in row["test"]:
                match = re.fullmatch(r"\s*test\d+\s*:\s*(\{.*\})\s*", entry, re.DOTALL)
                parsed_tests.append(ast.literal_eval(match.group(1) if match else entry))
        except (KeyError, TypeError, ValueError, SyntaxError) as exc:
            raise ValueError(f"Cannot parse development case {case_id}: {exc}") from exc
        if (
            not isinstance(diagram, dict)
            or not isinstance(row.get("problem"), str)
            or not isinstance(row.get("sketch"), str)
            or not parsed_tests
            or not all(isinstance(test, dict) for test in parsed_tests)
        ):
            raise ValueError(f"Invalid fields in development case {case_id}")
        cases.append(DevelopmentCase(case_id, row["problem"], diagram, row["sketch"], parsed_tests))
    return cases


def audit_case(case: DevelopmentCase, work_dir: Path, compile_reference: bool) -> dict[str, Any]:
    if len(case.diagram) != 1:
        raise ValueError(f"Case {case.case_id}: expected exactly one circuit diagram")
    label, diagram = next(iter(case.diagram.items()))
    if not isinstance(diagram, dict) or not isinstance(diagram.get("parts"), list):
        raise ValueError(f"Case {case.case_id}: invalid diagram parts")
    parts = diagram["parts"]
    if not all(isinstance(part, dict) and isinstance(part.get("type"), str) for part in parts):
        raise ValueError(f"Case {case.case_id}: invalid component type")
    counts = dict(sorted(Counter(part["type"] for part in parts).items()))
    board_types = [part["type"] for part in parts if part["type"].startswith("wokwi-arduino-")]
    described_uno = bool(re.search(r"\barduino\s*\(uno\)", case.problem, re.IGNORECASE))
    result: dict[str, Any] = {
        "id": case.case_id,
        "diagram_label": label,
        "board_types": board_types,
        "description_mentions_uno": described_uno,
        "description_diagram_mismatch": described_uno and board_types != ["wokwi-arduino-uno"],
        "component_counts": counts,
        "test_count": len(case.tests),
        "source_sha256": hashlib.sha256(case.reference_source.encode("utf-8")).hexdigest(),
        "behavioral_support": "unsupported",
        "behavioral_reason": "No complete Mega circuit and benchmark-test adapter",
        "bounded_endpoint_adapter": {
            7: "case7_experimental", 16: "case16_experimental",
            22: "case22_experimental", 29: "case29_experimental",
            35: "case35_experimental", 36: "case36_experimental", 44: "case44_experimental",
        }.get(case.case_id),
    }
    if compile_reference:
        if board_types != ["wokwi-arduino-mega"]:
            raise ValueError(f"Case {case.case_id}: no supported unambiguous Mega board")
        build = compile_sketch(case.reference_source, mock_mode=False, work_dir=work_dir, board="mega")
        result["reference_build"] = build.model_dump(mode="json")
    return result


def audit_first_twenty(dataset_bytes: bytes, work_dir: Path, *, compile_reference: bool = False) -> dict[str, Any]:
    if not work_dir.is_dir():
        raise ValueError("work_dir must be an existing directory")
    cases = load_first_twenty(dataset_bytes)
    return {
        "kind": "embedbench_first_twenty_development_audit",
        "dataset_sha256": DATASET_SHA256,
        "selection": "first 20 sorted development IDs; held-out cases not audited",
        "scope": "Reference compilation and metadata audit only; no behavioral correctness evaluation",
        "cases": [audit_case(case, work_dir, compile_reference) for case in cases],
    }
