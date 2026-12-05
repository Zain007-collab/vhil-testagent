import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from simloop.experiments.embedbench_behavior_audit import audit_references
from test_mega_case7 import synthetic_case


def test_audit_records_errors_and_continues(tmp_path, monkeypatch):
    case = synthetic_case()
    def fail(*args, **kwargs):
        raise RuntimeError("simulator unavailable")
    monkeypatch.setattr("simloop.experiments.embedbench_behavior_audit.audit_reference", fail)
    report = audit_references([case], tmp_path)
    assert report["cases"][0]["error"] == "simulator unavailable"
    assert report["summary"] == {"bounded_pass": 0, "bounded_fail": 0, "build_failed": 0, "error": 1}


def test_audit_rejects_duplicate_and_unsupported(tmp_path):
    case = synthetic_case()
    with pytest.raises(ValueError, match="distinct"):
        audit_references([case, case], tmp_path)
    unsupported = type(case)(101, case.problem, case.diagram, case.reference_source, case.tests)
    with pytest.raises(ValueError, match="no bounded"):
        audit_references([unsupported], tmp_path)


def test_audit_cli_reports_failed_reference(tmp_path, monkeypatch):
    from audit_embedbench_behavior import main
    case = synthetic_case()
    dataset = tmp_path / "dataset.json"
    dataset.write_text("test")
    monkeypatch.setattr("audit_embedbench_behavior.load_first_twenty", lambda _: [case])
    monkeypatch.setattr(
        "simloop.experiments.embedbench_behavior_audit.audit_reference",
        lambda *args: {"case_id": 7, "status": "bounded_fail"},
    )
    result = CliRunner().invoke(main, ["--dataset", str(dataset), "--output-dir", str(tmp_path), "--case-id", "7"])
    assert result.exit_code == 1
    output = json.loads(result.output)
    assert output["summary"]["bounded_fail"] == 1
    assert json.loads(Path(output["report"]).read_text())["cases"][0]["status"] == "bounded_fail"
