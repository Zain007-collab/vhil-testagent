import os
from pathlib import Path

import pytest

from simloop.experiments.embedbench_development import DevelopmentCase, load_first_twenty
from simloop.harness.mega_case29 import case29_scenarios, verify_case29


def synthetic_case():
    parts = [
        {"id": "mega", "type": "wokwi-arduino-mega"},
        {"id": "bargraph1", "type": "wokwi-led-bar-graph"},
        *[{"id": f"pot{i}", "type": "wokwi-slide-potentiometer"} for i in (1, 2, 3)],
    ]
    connections = [
        *[pair for i in (1, 2, 3) for pair in (
            [f"pot{i}:GND", "mega:GND.1"], [f"pot{i}:VCC", "mega:5V"],
            [f"pot{i}:SIG", f"mega:A{i + 2}"],
        )],
        *[[f"mega:{i + 1}", f"bargraph1:A{i}"] for i in range(1, 11)],
        *[["mega:GND.1", f"bargraph1:C{i}"] for i in range(1, 11)],
    ]
    tests = [
        {"time": 0.5, "state": {"pot1": a, "pot2": b, "pot3": c, "bargraph1": description}}
        for a, b, c, description in (
            ("0%", "0%", "100%", "LEDs 0-2: off, LEDs 3-5: off, LEDs 6-9: on"),
            ("0%", "100%", "100%", "LEDs 0-2: off, LEDs 3-5: on, LEDs 6-9: on"),
            ("100%", "100%", "100%", "LEDs 0-2: on, LEDs 3-5: on, LEDs 6-9: on"),
        )
    ]
    return DevelopmentCase(29, "test", {"diagram": {"parts": parts, "connections": connections}}, "", tests)


def test_case29_adapter_rejects_changes():
    case = synthetic_case()
    assert len(case29_scenarios(case)) == 3
    case.diagram["diagram"]["connections"][-1][1] = "bargraph1:C9"
    with pytest.raises(ValueError, match="wiring"):
        case29_scenarios(case)
    case = synthetic_case()
    case.tests[1]["state"]["bargraph1"] = "all on"
    with pytest.raises(ValueError, match="tests differ"):
        case29_scenarios(case)


@pytest.mark.skipif(
    os.environ.get("SIMLOOP_TEST_ARDUINO") != "1" or os.environ.get("SIMLOOP_TEST_AVR8JS") != "1",
    reason="requires Arduino AVR core and cached Deno AVR8js",
)
def test_case29_real_firmware_and_negative_controls(tmp_path):
    source = """
void setup() { for (int i = 2; i < 12; i++) pinMode(i, OUTPUT); }
void loop() {
  int a = analogRead(A3), b = analogRead(A4), c = analogRead(A5);
  for (int i = 2; i < 5; i++) digitalWrite(i, a > 500);
  for (int i = 5; i < 8; i++) digitalWrite(i, b > 500);
  for (int i = 8; i < 12; i++) digitalWrite(i, c > 500);
}
"""
    deno = os.environ.get("SIMLOOP_DENO", "deno")
    case = synthetic_case()
    assert verify_case29(case, source, tmp_path, deno)["status"] == "bounded_pass"
    assert verify_case29(case, source, tmp_path, deno, with_intermediate=True)["status"] == "bounded_fail"
    for mutant in (
        source.replace("i < 12; i++) digitalWrite(i, c", "i < 11; i++) digitalWrite(i, c"),
        source.replace("b > 500", "a > 500"),
        "void setup() { for (int i=2;i<12;i++) { pinMode(i, OUTPUT); digitalWrite(i, HIGH); } } void loop() {}",
        "void setup() {} void loop() {}",
    ):
        assert verify_case29(case, mutant, tmp_path, deno)["status"] == "bounded_fail"
    unsupported_pwm = source.replace("digitalWrite(i, c > 500)", "analogWrite(i, 128)")
    with pytest.raises(RuntimeError, match="Unsupported Mega peripheral"):
        verify_case29(case, unsupported_pwm, tmp_path, deno)


@pytest.mark.skipif(
    not os.environ.get("SIMLOOP_EMBEDBENCH_DATASET")
    or os.environ.get("SIMLOOP_TEST_ARDUINO") != "1"
    or os.environ.get("SIMLOOP_TEST_AVR8JS") != "1",
    reason="requires pinned dataset and real Arduino and AVR8js tools",
)
def test_pinned_case29_reference(tmp_path):
    data = Path(os.environ["SIMLOOP_EMBEDBENCH_DATASET"]).read_bytes()
    case = next(case for case in load_first_twenty(data) if case.case_id == 29)
    result = verify_case29(case, case.reference_source, tmp_path, os.environ.get("SIMLOOP_DENO", "deno"),
                           with_intermediate=True)
    assert result["status"] == "bounded_pass", result
