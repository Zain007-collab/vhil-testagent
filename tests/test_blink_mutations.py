import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from simloop.experiments.blink_mutations import run_blink_mutations

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "data/embedbench_samples/case_001_led_blink/golden_sketch.ino"


def test_reports_behavior_results_and_saves_exact_sources(tmp_path, monkeypatch):
    results = iter([True, False, True, False])
    monkeypatch.setattr(
        "simloop.experiments.blink_mutations.verify_avr",
        lambda *args: {"evaluation": {"passed": next(results), "reason": "observed"}},
    )
    report = run_blink_mutations(SAMPLE.read_text(), tmp_path)
    assert report["status"] == "completed"
    assert report["split"] == "development_only"
    assert report["summary"] == {
        "reference_passed": True, "generated_mutants": 3,
        "mutants_behavior_failed": 2, "mutants_passed": 1, "mutants_error": 0,
    }
    assert all(case["source"] and case["source_sha256"] for case in report["cases"])
    assert json.loads((tmp_path / "report.json").read_text()) == report


def test_tool_errors_are_not_counted_as_detected(tmp_path, monkeypatch):
    def failed(*args):
        raise RuntimeError("compiler unavailable")

    monkeypatch.setattr("simloop.experiments.blink_mutations.verify_avr", failed)
    report = run_blink_mutations(SAMPLE.read_text(), tmp_path)
    assert report["status"] == "incomplete"
    assert report["summary"]["mutants_behavior_failed"] == 0
    assert report["summary"]["mutants_error"] == 3
    assert "compiler unavailable" in report["cases"][0]["error"]


def test_rejects_empty_missing_mutants_and_existing_report(tmp_path):
    with pytest.raises(ValueError, match="non-empty"):
        run_blink_mutations(" ", tmp_path)
    with pytest.raises(ValueError, match="No mutants"):
        run_blink_mutations("void setup() {}", tmp_path)
    (tmp_path / "report.json").write_text("existing")
    with pytest.raises(FileExistsError):
        run_blink_mutations(SAMPLE.read_text(), tmp_path)
    assert (tmp_path / "report.json").read_text() == "existing"


@pytest.mark.skipif(os.environ.get("SIMLOOP_TEST_AVR8JS") != "1", reason="requires Arduino CLI and AVR8js")
def test_real_blink_mutation_experiment(tmp_path):
    proc = subprocess.run(
        [sys.executable, str(ROOT / "experiment_blink_mutations.py"), "--sketch", str(SAMPLE),
         "--output-dir", str(tmp_path), "--deno", os.environ.get("SIMLOOP_DENO", "deno")],
        capture_output=True, text=True, timeout=180,
    )
    assert proc.returncode == 0, proc.stderr
    report = json.loads(Path(json.loads(proc.stdout)["report"]).read_text())
    assert report["summary"]["reference_passed"]
    assert report["summary"]["generated_mutants"] == 3
    assert report["summary"]["mutants_behavior_failed"] == 3
    assert report["summary"]["mutants_error"] == 0
    assert all(case["result"]["trace"]["simulator"] == "avr8js" for case in report["cases"])
