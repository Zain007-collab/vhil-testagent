import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from simloop.pipeline import FileCandidates, run_replay
from simloop.harness.avr_verification import SourceCompilationError
from simloop.state import BuildResult, BuildStatus

ROOT = Path(__file__).resolve().parents[1]


class Provider:
    def __init__(self, drafts):
        self.drafts = iter(drafts)
        self.feedback = []

    def next_candidate(self, feedback):
        self.feedback.append(feedback)
        return next(self.drafts, None)


def result(passed, reason):
    return {"evaluation": {"passed": passed, "reason": reason, "transitions_checked": 2}}


def test_failure_feedback_reaches_next_provider_and_report(tmp_path, monkeypatch):
    provider = Provider(["first", "second"])
    results = iter([result(False, "wrong timing"), result(True, "ok")])
    monkeypatch.setattr("simloop.pipeline.verify_avr", lambda *args: next(results))
    report = run_replay("blink", provider, tmp_path)
    assert report["status"] == "bounded_pass"
    assert provider.feedback == [None, "wrong timing"]
    assert [a["status"] for a in report["attempts"]] == ["behavior_failed", "bounded_pass"]
    assert json.loads((tmp_path / "trajectory.json").read_text()) == report


def test_attempt_limit_and_candidate_exhaustion(tmp_path, monkeypatch):
    monkeypatch.setattr("simloop.pipeline.verify_avr", lambda *args: result(False, "wrong timing"))
    first = tmp_path / "first"
    first.mkdir()
    report = run_replay("blink", Provider(["a", "b"]), first, max_attempts=1)
    assert report["status"] == "attempt_limit_reached"
    second = tmp_path / "second"
    second.mkdir()
    report = run_replay("blink", Provider(["a"]), second)
    assert report["status"] == "candidates_exhausted"


def test_verification_error_stops_without_requesting_another_candidate(tmp_path, monkeypatch):
    provider = Provider(["a", "b"])
    def failed(*args):
        raise RuntimeError("compiler unavailable")
    monkeypatch.setattr("simloop.pipeline.verify_avr", failed)
    report = run_replay("blink", provider, tmp_path)
    assert report["status"] == "error"
    assert "compiler unavailable" in report["error"]
    assert provider.feedback == [None]
    assert json.loads((tmp_path / "trajectory.json").read_text())["status"] == "error"


@pytest.mark.parametrize("retry", [True, False])
def test_source_compile_feedback_requires_opt_in(tmp_path, monkeypatch, retry):
    provider = Provider(["broken", "fixed"])
    build = BuildResult(status=BuildStatus.COMPILE_ERROR, stderr="sketch.ino:1:2: error: expected ';'")
    def verify(*args):
        if args[0] == "broken":
            raise SourceCompilationError(build)
        return result(True, "ok")
    monkeypatch.setattr("simloop.pipeline.verify_avr", verify)
    report = run_replay("blink", provider, tmp_path, retry_source_compile_errors=retry)
    if retry:
        assert report["status"] == "bounded_pass"
        assert report["attempts"][0]["status"] == "compile_failed"
        assert report["attempts"][0]["build"]["stderr"] == build.stderr
        assert "expected ';'" in provider.feedback[1]
    else:
        assert report["status"] == "error"
        assert provider.feedback == [None]


def test_tool_failure_does_not_retry_with_compile_feedback_enabled(tmp_path, monkeypatch):
    provider = Provider(["first", "second"])
    def failed(*args):
        raise RuntimeError("Compiler not found")
    monkeypatch.setattr("simloop.pipeline.verify_avr", failed)
    report = run_replay("blink", provider, tmp_path, retry_source_compile_errors=True)
    assert report["status"] == "error"
    assert provider.feedback == [None]


def test_button_suite_feedback_reaches_provider(tmp_path, monkeypatch):
    provider = Provider(["first", "second"])
    def verify(source, scenario, run_dir, deno, *, button_scenario):
        assert scenario == "button" and button_scenario == "both"
        return result(source == "second", "release_bounce: extra transition")
    monkeypatch.setattr("simloop.pipeline.verify_avr", verify)
    report = run_replay("button", provider, tmp_path, button_scenario="both")
    assert report["status"] == "bounded_pass"
    assert report["button_scenario"] == "both"
    assert provider.feedback[1] == "release_bounce: extra transition"


def test_rejects_unsupported_and_invalid_options(tmp_path):
    with pytest.raises(ValueError):
        run_replay("esp32", Provider([]), tmp_path)
    with pytest.raises(ValueError):
        run_replay("blink", Provider([]), tmp_path, max_attempts=0)


def test_file_provider_and_empty_candidate(tmp_path):
    source = tmp_path / "empty.ino"
    source.write_text(" ")
    report = run_replay("blink", FileCandidates([source]), tmp_path)
    assert report["status"] == "error"
    assert "non-empty" in report["error"]


def test_missing_candidate_records_explicit_provider_error(tmp_path):
    report = run_replay("blink", FileCandidates([tmp_path / "missing.ino"]), tmp_path)
    assert report["status"] == "error"
    assert "Candidate provider failed" in report["error"]
    assert not report["attempts"]


def test_existing_trajectory_is_not_overwritten(tmp_path):
    path = tmp_path / "trajectory.json"
    path.write_text("existing")
    with pytest.raises(FileExistsError):
        run_replay("blink", Provider([]), tmp_path)
    assert path.read_text() == "existing"


@pytest.mark.skipif(os.environ.get("SIMLOOP_TEST_AVR8JS") != "1", reason="requires Arduino CLI and AVR8js")
def test_real_replay_repairs_wrong_timing_with_supplied_draft(tmp_path):
    good = (ROOT / "data/embedbench_samples/case_001_led_blink/golden_sketch.ino").read_text()
    bad = tmp_path / "bad.ino"
    fixed = tmp_path / "fixed.ino"
    bad.write_text(good.replace("delay(500)", "delay(250)"))
    fixed.write_text(good)
    proc = subprocess.run(
        [sys.executable, str(ROOT / "replay_avr.py"), "--scenario", "blink",
         "--candidate", str(bad), "--candidate", str(fixed), "--output-dir", str(tmp_path),
         "--deno", os.environ.get("SIMLOOP_DENO", "deno")],
        capture_output=True, text=True, timeout=180,
    )
    assert proc.returncode == 0, proc.stderr
    trajectory = Path(json.loads(proc.stdout)["trajectory"])
    report = json.loads(trajectory.read_text())
    assert [a["status"] for a in report["attempts"]] == ["behavior_failed", "bounded_pass"]
    assert "outside tolerance" in report["attempts"][1]["feedback_from_previous_attempt"]


@pytest.mark.skipif(os.environ.get("SIMLOOP_TEST_AVR8JS") != "1", reason="requires Arduino CLI and AVR8js")
def test_real_source_compile_feedback_then_valid_candidate(tmp_path):
    source = (ROOT / "data/embedbench_samples/case_001_led_blink/golden_sketch.ino").read_text()
    broken = source.replace("pinMode(LED_PIN, OUTPUT);", "pinMode(LED_PIN, OUTPUT)")
    assert broken != source
    provider = Provider([broken, source])
    report = run_replay(
        "blink", provider, tmp_path, max_attempts=2, deno=os.environ.get("SIMLOOP_DENO", "deno"),
        retry_source_compile_errors=True,
    )
    assert report["status"] == "bounded_pass"
    assert [attempt["status"] for attempt in report["attempts"]] == ["compile_failed", "bounded_pass"]
    assert "sketch.ino" in provider.feedback[1]
    assert "error:" in provider.feedback[1]
