import hashlib
import json
import os
from pathlib import Path

import pytest

from simloop.experiments import embedbench_split
from simloop.experiments.embedbench_development import audit_first_twenty, load_first_twenty


def fixture_dataset(monkeypatch):
    rows = [{"id": i} for i in range(126)]
    initial = json.dumps(rows).encode()
    monkeypatch.setattr(embedbench_split, "DATASET_SHA256", hashlib.sha256(initial).hexdigest())
    development = embedbench_split.build_split(initial)["development"]
    for row in rows:
        if row["id"] in development[:20]:
            row.update({
                "problem": "Arduino (uno) task",
                "diagram": repr({"Arduino Mega": {"parts": [{"type": "wokwi-arduino-mega"}]}}),
                "sketch": "void setup() {} void loop() {}",
                "test": ["test1: {'time': 1, 'state': {'led': 'on'}}"],
            })
    data = json.dumps(rows).encode()
    monkeypatch.setattr(embedbench_split, "DATASET_SHA256", hashlib.sha256(data).hexdigest())
    return data, development[:20]


def test_loads_only_twenty_development_cases(monkeypatch):
    data, selected = fixture_dataset(monkeypatch)
    cases = load_first_twenty(data)
    assert [case.case_id for case in cases] == selected
    assert all(case.tests[0]["state"] == {"led": "on"} for case in cases)


def test_audit_marks_unsupported_and_reports_board_mismatch(monkeypatch, tmp_path):
    data, selected = fixture_dataset(monkeypatch)
    report = audit_first_twenty(data, tmp_path)
    assert [case["id"] for case in report["cases"]] == selected
    assert all(case["description_diagram_mismatch"] for case in report["cases"])
    assert all(case["behavioral_support"] == "unsupported" for case in report["cases"])
    assert [case["id"] for case in report["cases"] if case["bounded_endpoint_adapter"]] == [7, 16, 22, 29, 35, 36, 44]
    assert all("reference_build" not in case for case in report["cases"])


def test_loader_rejects_bad_checksum_and_invalid_development_test(monkeypatch):
    data, selected = fixture_dataset(monkeypatch)
    with pytest.raises(ValueError, match="checksum"):
        load_first_twenty(data + b" ")
    records = json.loads(data)
    records[selected[0]]["test"] = ["test1: __import__('os').system('false')"]
    altered = json.dumps(records).encode()
    monkeypatch.setattr(embedbench_split, "DATASET_SHA256", hashlib.sha256(altered).hexdigest())
    with pytest.raises(ValueError, match="Cannot parse development case"):
        load_first_twenty(altered)


@pytest.mark.skipif(
    not os.environ.get("SIMLOOP_EMBEDBENCH_DATASET"),
    reason="set SIMLOOP_EMBEDBENCH_DATASET to the pinned upstream dataset",
)
def test_pinned_development_case_metadata(tmp_path):
    data = Path(os.environ["SIMLOOP_EMBEDBENCH_DATASET"]).read_bytes()
    report = audit_first_twenty(data, tmp_path)
    assert len(report["cases"]) == 20
    assert all(case["board_types"] == ["wokwi-arduino-mega"] for case in report["cases"])
    assert all(case["description_diagram_mismatch"] for case in report["cases"])
