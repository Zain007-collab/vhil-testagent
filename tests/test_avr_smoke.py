import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest
from click.testing import CliRunner

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("run_avr_smoke", ROOT / "run_avr_smoke.py")
assert spec and spec.loader
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def test_smoke_report_records_errors_and_does_not_count_them_as_mutant_detection(tmp_path, monkeypatch):
    def failed(*args, **kwargs):
        raise RuntimeError("tool unavailable")

    monkeypatch.setattr(module, "verify_avr", failed)
    result = CliRunner().invoke(module.main, ["--output-dir", str(tmp_path)])
    assert result.exit_code == 1
    report = json.loads(next(tmp_path.glob("avr-smoke-*/report.json")).read_text())
    assert not report["all_expected"]
    assert len(report["cases"]) == 3
    assert all(not case["matched_expectation"] and "tool unavailable" in case["error"] for case in report["cases"])


def test_unsupported_scenario_fails_before_build(tmp_path, monkeypatch):
    from simloop.harness.avr_verification import verify_avr

    def unexpected_build(*args, **kwargs):
        pytest.fail("unsupported scenarios must not invoke the compiler")

    monkeypatch.setattr("simloop.harness.avr_verification.compile_sketch", unexpected_build)
    with pytest.raises(ValueError, match="Unsupported"):
        verify_avr("void setup() {}", "esp32", tmp_path)


@pytest.mark.skipif(
    os.environ.get("SIMLOOP_TEST_AVR8JS") != "1",
    reason="requires Arduino CLI, AVR core and Deno",
)
def test_real_avr_smoke_workflow(tmp_path):
    proc = subprocess.run(
        [sys.executable, str(ROOT / "run_avr_smoke.py"), "--output-dir", str(tmp_path),
         "--deno", os.environ.get("SIMLOOP_DENO", "deno")],
        capture_output=True, text=True, timeout=180,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    report = json.loads(next(tmp_path.glob("avr-smoke-*/report.json")).read_text())
    assert report["all_expected"]
    assert [case["result"]["evaluation"]["passed"] for case in report["cases"]] == [True, True, False]
    for case in report["cases"]:
        assert len(case["source_sha256"]) == 64
        assert case["result"]["trace"]["events"]
