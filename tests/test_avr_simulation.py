import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(
    os.environ.get("SIMLOOP_TEST_AVR8JS") != "1",
    reason="set SIMLOOP_TEST_AVR8JS=1 with Arduino CLI, AVR core and Deno configured",
)
@pytest.mark.parametrize(
    ("sketch", "expected", "reason"),
    [
        ("void setup(){pinMode(13,OUTPUT);} void loop(){digitalWrite(13,HIGH);delay(500);digitalWrite(13,LOW);delay(500);}", True, "within tolerance"),
        ("void setup(){pinMode(13,OUTPUT);} void loop(){digitalWrite(13,HIGH);delay(250);digitalWrite(13,LOW);delay(250);}", False, "outside tolerance"),
        ("void setup(){pinMode(12,OUTPUT);} void loop(){digitalWrite(12,HIGH);delay(500);digitalWrite(12,LOW);delay(500);}", False, "insufficient"),
        ("void setup(){pinMode(13,OUTPUT);digitalWrite(13,HIGH);} void loop(){}", False, "insufficient"),
    ],
)
def test_firmware_execution_and_behavior(tmp_path, sketch, expected, reason):
    source = tmp_path / "input.ino"
    source.write_text(sketch)
    deno = os.environ.get("SIMLOOP_DENO", "deno")
    result = subprocess.run(
        [sys.executable, str(ROOT / "verify_blink.py"), "--sketch", str(source),
         "--output-dir", str(tmp_path), "--deno", deno],
        capture_output=True, text=True, timeout=150,
    )
    assert result.returncode == (0 if expected else 1), result.stderr
    data = json.loads(result.stdout)
    assert data["evaluation"]["passed"] is expected
    assert reason in data["evaluation"]["reason"]
    assert data["trace"]["simulator"] == "avr8js"
    assert Path(data["build"]["hex_path"]).is_file()
    assert list(tmp_path.glob("simloop-build-*/blink-result.json"))


@pytest.mark.skipif(
    os.environ.get("SIMLOOP_TEST_AVR8JS") != "1",
    reason="set SIMLOOP_TEST_AVR8JS=1 with Deno and AVR8js installed",
)
def test_corrupt_firmware_is_rejected(tmp_path):
    from simloop.harness.avr8js import simulate_uno

    firmware = tmp_path / "corrupt.hex"
    firmware.write_text(":00000001FE\n")
    with pytest.raises(RuntimeError, match="checksum"):
        simulate_uno(firmware, deno=os.environ.get("SIMLOOP_DENO", "deno"))


@pytest.mark.skipif(
    os.environ.get("SIMLOOP_TEST_AVR8JS") != "1",
    reason="set SIMLOOP_TEST_AVR8JS=1 with Arduino CLI, AVR core and Deno configured",
)
@pytest.mark.parametrize("variant", ["reference", "debounce_removed", "stuck_led"])
def test_button_reference_and_faults(tmp_path, variant):
    source = (ROOT / "data/embedbench_samples/case_002_button_debounce/golden_sketch.ino").read_text()
    if variant == "debounce_removed":
        from simloop.harness.mutant_generator import apply_debounce_removal
        mutations = apply_debounce_removal(source)
        assert len(mutations) == 1
        source = mutations[0].mutated_code
    elif variant == "stuck_led":
        source = "void setup(){pinMode(13,OUTPUT);} void loop(){}"
    sketch = tmp_path / "input.ino"
    sketch.write_text(source)
    result = subprocess.run(
        [sys.executable, str(ROOT / "verify_button.py"), "--sketch", str(sketch),
         "--output-dir", str(tmp_path), "--deno", os.environ.get("SIMLOOP_DENO", "deno")],
        capture_output=True, text=True, timeout=150,
    )
    assert result.returncode == (0 if variant == "reference" else 1), result.stderr
    data = json.loads(result.stdout)
    assert data["evaluation"]["passed"] is (variant == "reference")
    assert len(data["trace"]["stimuli"]) == 9
    assert list(tmp_path.glob("simloop-build-*/button-result.json"))


@pytest.mark.skipif(
    os.environ.get("SIMLOOP_TEST_AVR8JS") != "1",
    reason="requires Arduino CLI, AVR core and Deno",
)
@pytest.mark.parametrize("variant", ["reference", "stable_release"])
def test_release_bounce_scenario_with_real_firmware(tmp_path, variant):
    if variant == "reference":
        source = (ROOT / "data/embedbench_samples/case_002_button_debounce/golden_sketch.ino").read_text()
    else:
        source = """
const int button = 2, led = 13;
bool stable = HIGH, last = HIGH, ledState = false;
unsigned long changed = 0;
void setup() { pinMode(button, INPUT_PULLUP); pinMode(led, OUTPUT); digitalWrite(led, LOW); }
void loop() {
    bool reading = digitalRead(button);
    if (reading != last) changed = millis();
    if (reading != stable && millis() - changed >= 50) {
        stable = reading;
        if (stable == LOW) { ledState = !ledState; digitalWrite(led, ledState); }
    }
    last = reading;
}
"""
    sketch = tmp_path / "input.ino"
    sketch.write_text(source)
    proc = subprocess.run(
        [sys.executable, str(ROOT / "verify_button.py"), "--sketch", str(sketch),
         "--output-dir", str(tmp_path), "--scenario", "release_bounce",
         "--deno", os.environ.get("SIMLOOP_DENO", "deno")],
        capture_output=True, text=True, timeout=150,
    )
    expected = variant == "stable_release"
    assert proc.returncode == (0 if expected else 1), proc.stderr
    report = json.loads(proc.stdout)
    assert report["button_scenario"] == "release_bounce"
    assert report["evaluation"]["passed"] is expected
    expected_times = [
        0, 200_000, 249_000, 400_000, 600_000, 610_000, 680_000, 1_000_000, 1_200_000,
    ]
    assert len(report["trace"]["stimuli"]) == len(expected_times)
    assert all(
        expected <= event["time_us"] <= expected + 1
        for expected, event in zip(expected_times, report["trace"]["stimuli"])
    )


@pytest.mark.skipif(os.environ.get("SIMLOOP_TEST_AVR8JS") != "1", reason="requires Arduino CLI and AVR8js")
def test_combined_button_check_rejects_reference_release_failure(tmp_path):
    from simloop.harness.avr_verification import verify_avr

    source = (ROOT / "data/embedbench_samples/case_002_button_debounce/golden_sketch.ino").read_text()
    report = verify_avr(source, "button", tmp_path, os.environ.get("SIMLOOP_DENO", "deno"),
                        button_scenario="both")
    assert report["checks"]["basic"]["evaluation"]["passed"]
    assert not report["checks"]["release_bounce"]["evaluation"]["passed"]
    assert not report["evaluation"]["passed"]
    assert "release_bounce" in report["evaluation"]["reason"]
    assert "610000, 0" in report["evaluation"]["reason"]
    assert "pin 13 output" in report["evaluation"]["reason"]
