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
