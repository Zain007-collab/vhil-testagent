import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from simloop.agents.test_intention import BlinkCheckIntention, generate_intentions_from_spec
from simloop.harness.avr_verification import verify_avr
from simloop.harness.avr_verification import SourceCompilationError
from simloop.state import BuildResult, BuildStatus, TaskSpec

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "data/embedbench_samples/case_001_led_blink"


def test_legacy_agent_does_not_invent_blink_timing():
    spec = TaskSpec.model_validate_json((SAMPLE / "spec.json").read_text())
    plan = generate_intentions_from_spec(spec)
    assert not plan.expectations
    assert any("500 ms" in assertion for assertion in plan.assertions)
    assert not any("1s HIGH" in assertion for assertion in plan.assertions)


@pytest.mark.parametrize(
    "values",
    [
        {"dwell_ms": 0}, {"tolerance_ms": -1}, {"pin": 12},
        {"duration_ms": 5000}, {"startup_exclusion_ms": 0}, {"min_intervals": 1},
    ],
)
def test_unsupported_blink_intentions_fail(values):
    with pytest.raises(ValueError):
        BlinkCheckIntention(**values)


def test_button_rejects_blink_intention_before_build(tmp_path, monkeypatch):
    def unexpected_build(*args, **kwargs):
        pytest.fail("invalid intention must be rejected before compilation")

    monkeypatch.setattr("simloop.harness.avr_verification.compile_sketch", unexpected_build)
    with pytest.raises(ValueError, match="only be used"):
        verify_avr("source", "button", tmp_path, blink_intention=BlinkCheckIntention())


@pytest.mark.parametrize(
    ("stderr", "exception"),
    [
        ("/tmp/sketch/sketch.ino:4:2: error: expected ';'", SourceCompilationError),
        ("/tmp/sketch/sketch.ino:1:10: fatal error: Servo.h: No such file or directory", RuntimeError),
        ("Compiler not found: arduino-cli", RuntimeError),
        ("Error: platform arduino:avr not installed", RuntimeError),
    ],
)
def test_distinguishes_source_diagnostics_from_tool_failures(tmp_path, monkeypatch, stderr, exception):
    monkeypatch.setattr(
        "simloop.harness.avr_verification.compile_sketch",
        lambda *args, **kwargs: BuildResult(status=BuildStatus.COMPILE_ERROR, stderr=stderr),
    )
    with pytest.raises(exception) as exc:
        verify_avr("source", "blink", tmp_path)
    assert type(exc.value) is exception


@pytest.mark.skipif(os.environ.get("SIMLOOP_TEST_AVR8JS") != "1", reason="requires Arduino CLI and AVR8js")
def test_explicit_intention_changes_real_blink_verdict(tmp_path):
    source = (SAMPLE / "golden_sketch.ino").read_text().replace("delay(500)", "delay(250)")
    sketch = tmp_path / "fast.ino"
    sketch.write_text(source)
    base = [
        sys.executable, str(ROOT / "verify_blink.py"), "--sketch", str(sketch),
        "--output-dir", str(tmp_path), "--deno", os.environ.get("SIMLOOP_DENO", "deno"),
    ]
    default = subprocess.run(base, capture_output=True, text=True, timeout=150)
    explicit = subprocess.run(base + ["--dwell-ms", "250", "--tolerance-ms", "20"],
                              capture_output=True, text=True, timeout=150)
    assert default.returncode == 1, default.stderr
    assert explicit.returncode == 0, explicit.stderr
    default_report = json.loads(default.stdout)
    report = json.loads(explicit.stdout)
    assert default_report["blink_intention"]["dwell_ms"] == 500
    assert not default_report["evaluation"]["passed"]
    assert report["blink_intention"]["dwell_ms"] == 250
    assert report["blink_intention"]["tolerance_ms"] == 20
    assert report["evaluation"]["passed"]
    assert report["evaluation"]["transitions_checked"] >= 3
