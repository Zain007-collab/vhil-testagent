import json
import os
from pathlib import Path
import re
import subprocess
import sys

import pytest

from simloop.agents.blink_repair import BlinkDelayRepair

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "void setup() {}\nvoid loop() {\n  delay(250);\n  delay(250);\n}\n"
FEEDBACK = "dwell interval 1 outside tolerance: 250010 us"


def test_repairs_only_after_matching_observation(tmp_path):
    source = tmp_path / "input.ino"
    source.write_text(SOURCE)
    agent = BlinkDelayRepair(source)
    assert agent.next_candidate(None) == SOURCE
    assert agent.next_candidate(FEEDBACK) == SOURCE.replace("250", "500")
    assert agent.next_candidate(FEEDBACK) is None


@pytest.mark.parametrize(
    "source,feedback",
    [
        (SOURCE, "insufficient observed transitions"),
        (SOURCE.replace("delay(250);", "delay(value);"), FEEDBACK),
        (SOURCE.replace("delay(250);", "delay(500);", 1), FEEDBACK),
        (SOURCE + "// delay(10);\n", FEEDBACK),
        (SOURCE.replace("250", "500"), FEEDBACK),
        (SOURCE + "void extra(){delay(250);}\n", FEEDBACK),
    ],
)
def test_refuses_ambiguous_or_unrelated_changes(tmp_path, source, feedback):
    path = tmp_path / "input.ino"
    path.write_text(source)
    agent = BlinkDelayRepair(path)
    agent.next_candidate(None)
    assert agent.next_candidate(feedback) is None


@pytest.mark.skipif(os.environ.get("SIMLOOP_TEST_AVR8JS") != "1", reason="requires Arduino CLI and AVR8js")
def test_real_automatic_feedback_repair(tmp_path):
    original = (ROOT / "data/embedbench_samples/case_001_led_blink/golden_sketch.ino").read_text()
    initial = tmp_path / "fast.ino"
    initial.write_text(original.replace("delay(500)", "delay(250)"))
    proc = subprocess.run(
        [sys.executable, str(ROOT / "repair_blink.py"), "--sketch", str(initial),
         "--output-dir", str(tmp_path), "--deno", os.environ.get("SIMLOOP_DENO", "deno")],
        capture_output=True, text=True, timeout=180,
    )
    assert proc.returncode == 0, proc.stderr
    report = json.loads(Path(json.loads(proc.stdout)["trajectory"]).read_text())
    assert report["kind"] == "local_automatic_blink_repair"
    assert report["provider"] == "local_literal_delay_repair"
    assert [attempt["status"] for attempt in report["attempts"]] == ["behavior_failed", "bounded_pass"]
    assert re.fullmatch(r"dwell interval \d+ outside tolerance: \d+ us",
                        report["attempts"][1]["feedback_from_previous_attempt"])
    assert "delay(500)" in report["attempts"][1]["source"]
    assert "Replace both" in report["attempts"][1]["action"]


@pytest.mark.skipif(os.environ.get("SIMLOOP_TEST_AVR8JS") != "1", reason="requires Arduino CLI and AVR8js")
def test_real_unsupported_sketch_is_not_reported_as_pass(tmp_path):
    original = (ROOT / "data/embedbench_samples/case_001_led_blink/golden_sketch.ino").read_text()
    initial = tmp_path / "unequal.ino"
    initial.write_text(original.replace("delay(500)", "delay(250)", 1))
    proc = subprocess.run(
        [sys.executable, str(ROOT / "repair_blink.py"), "--sketch", str(initial),
         "--output-dir", str(tmp_path), "--deno", os.environ.get("SIMLOOP_DENO", "deno")],
        capture_output=True, text=True, timeout=180,
    )
    assert proc.returncode == 1
    report = json.loads(Path(json.loads(proc.stdout)["trajectory"]).read_text())
    assert report["status"] == "candidates_exhausted"
    assert [attempt["status"] for attempt in report["attempts"]] == ["behavior_failed"]
