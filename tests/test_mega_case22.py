import os
from pathlib import Path

import pytest

from simloop.experiments.embedbench_development import DevelopmentCase, load_first_twenty
from simloop.harness.mega_case22 import case22_scenarios, simulate_case22, verify_case22


def synthetic_case():
    parts = [
        {"id": "mega", "type": "wokwi-arduino-mega"},
        {"id": "rgb1", "type": "wokwi-rgb-led", "attrs": {"common": "cathode"}},
        *[{"id": f"pot{i}", "type": "wokwi-slide-potentiometer"} for i in (1, 2, 3)],
    ]
    connections = [
        *[pair for i in (1, 2, 3) for pair in (
            [f"pot{i}:GND", "mega:GND.1"], [f"pot{i}:VCC", "mega:5V"],
            [f"pot{i}:SIG", f"mega:A{i + 2}"],
        )],
        ["mega:GND.1", "rgb1:COM"], ["mega:2", "rgb1:R"], ["mega:3", "rgb1:G"], ["mega:4", "rgb1:B"],
    ]
    tests = [
        {"time": time, "state": {"pot1": a, "pot2": b, "pot3": c, "rgb1": color}}
        for time, a, b, c, color in (
            (0.5, "max", "min", "min", "red"), (1.0, "max", "max", "min", "yellow"),
            (1.5, "max", "max", "max", "white"),
        )
    ]
    return DevelopmentCase(22, "test", {"diagram": {"parts": parts, "connections": connections}}, "", tests)


def test_case22_adapter_rejects_changes():
    case = synthetic_case()
    assert len(case22_scenarios(case)) == 3
    case.diagram["diagram"]["parts"][1]["attrs"]["common"] = "anode"
    with pytest.raises(ValueError, match="common-cathode"):
        case22_scenarios(case)
    case = synthetic_case()
    case.diagram["diagram"]["connections"][-1][0] = "mega:6"
    with pytest.raises(ValueError, match="wiring"):
        case22_scenarios(case)
    case = synthetic_case()
    case.tests[1]["state"]["rgb1"] = "blue"
    with pytest.raises(ValueError, match="tests differ"):
        case22_scenarios(case)


@pytest.mark.skipif(
    os.environ.get("SIMLOOP_TEST_ARDUINO") != "1" or os.environ.get("SIMLOOP_TEST_AVR8JS") != "1",
    reason="requires Arduino AVR core and cached Deno AVR8js",
)
def test_case22_real_reference_and_wrong_channel_controls(tmp_path):
    source = """
void setup() { pinMode(2, OUTPUT); pinMode(3, OUTPUT); pinMode(4, OUTPUT); }
void loop() {
  analogWrite(2, analogRead(A3) / 4);
  analogWrite(3, analogRead(A4) / 4);
  analogWrite(4, analogRead(A5) / 4);
  delay(20);
}
"""
    deno = os.environ.get("SIMLOOP_DENO", "deno")
    case = synthetic_case()
    report = verify_case22(case, source, tmp_path, deno)
    assert report["status"] == "bounded_pass", report
    assert len(report["scenarios"]) == 3
    dynamic = verify_case22(case, source, tmp_path, deno, with_transitions=True, with_intermediate=True)
    assert dynamic["status"] == "bounded_pass", dynamic
    assert len(dynamic["scenarios"]) == 6
    assert all(check["passed"] for check in dynamic["transition_check"]["checks"])
    trace = simulate_case22(Path(report["build"]["hex_path"]), (0.25, 0.5, 0.75), deno)
    for channel, expected in zip(trace.channels, (0.25, 0.5, 0.75)):
        assert channel.undefined_cycles == 0
        assert abs(channel.high_cycles / 800000 - expected) < 0.04
    for mutant in (
        source.replace("analogRead(A4)", "analogRead(A5)"),
        source.replace("analogWrite(4, analogRead(A5) / 4);", ""),
        "void setup() { pinMode(2, OUTPUT); pinMode(3, OUTPUT); pinMode(4, OUTPUT); } "
        "void loop() { digitalWrite(2, HIGH); digitalWrite(3, HIGH); digitalWrite(4, HIGH); }",
        "void setup() {} void loop() {}",
    ):
        assert verify_case22(case, mutant, tmp_path, deno)["status"] == "bounded_fail"
    setup_only = """
void setup() {
  analogWrite(2, analogRead(A3) / 4);
  analogWrite(3, analogRead(A4) / 4);
  analogWrite(4, analogRead(A5) / 4);
}
void loop() {}
"""
    assert verify_case22(case, setup_only, tmp_path, deno)["status"] == "bounded_pass"
    assert verify_case22(case, setup_only, tmp_path, deno, with_transitions=True)["status"] == "bounded_fail"
    binary = source.replace("analogRead(A3) / 4", "analogRead(A3) > 511 ? 255 : 0").replace(
        "analogRead(A4) / 4", "analogRead(A4) > 511 ? 255 : 0"
    ).replace("analogRead(A5) / 4", "analogRead(A5) > 511 ? 255 : 0")
    assert verify_case22(case, binary, tmp_path, deno)["status"] == "bounded_pass"
    assert verify_case22(case, binary, tmp_path, deno, with_intermediate=True)["status"] == "bounded_fail"


@pytest.mark.skipif(
    not os.environ.get("SIMLOOP_EMBEDBENCH_DATASET")
    or os.environ.get("SIMLOOP_TEST_ARDUINO") != "1"
    or os.environ.get("SIMLOOP_TEST_AVR8JS") != "1",
    reason="requires pinned dataset and real Arduino and AVR8js tools",
)
def test_pinned_case22_reference(tmp_path):
    data = Path(os.environ["SIMLOOP_EMBEDBENCH_DATASET"]).read_bytes()
    case = next(case for case in load_first_twenty(data) if case.case_id == 22)
    report = verify_case22(case, case.reference_source, tmp_path, os.environ.get("SIMLOOP_DENO", "deno"),
                           with_transitions=True, with_intermediate=True)
    assert report["status"] == "bounded_pass", report
