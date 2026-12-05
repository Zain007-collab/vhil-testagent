import os
from pathlib import Path

import pytest

from simloop.experiments.embedbench_development import DevelopmentCase, load_first_twenty
from simloop.experiments.embedbench_case7_agent import _feedback
from simloop.harness.compiler import compile_sketch
from simloop.harness.mega_case7 import Case7Trace, case7_scenarios, endpoint_matches, simulate_case7, verify_case7
from simloop.state import BuildStatus


def synthetic_case():
    parts = [
        {"id": "mega", "type": "wokwi-arduino-mega"},
        {"id": "led1", "type": "wokwi-led"},
        *[{"id": f"pot{i}", "type": "wokwi-slide-potentiometer"} for i in (1, 2, 3)],
    ]
    connections = [
        ["mega:GND.1", "led1:C"], ["led1:A", "mega:2"],
        *[item for i in (1, 2, 3) for item in (
            [f"pot{i}:GND", "mega:GND.1"], [f"pot{i}:VCC", "mega:5V"],
            [f"pot{i}:SIG", f"mega:A{i + 2}"],
        )],
    ]
    tests = [
        {"pot1": a, "pot2": b, "pot3": c, "led1": expected}
        for a, b, c, expected in ((0, 0, 1, "off"), (1, 1, 0, "on"), (0, 1, 1, "off"),
                                  (1, 0, 0, "off"), (1, 0, 1, "on"))
    ]
    return DevelopmentCase(7, "test", {"diagram": {"parts": parts, "connections": connections}}, "", tests)


def test_adapter_rejects_wiring_and_expectation_changes():
    case = synthetic_case()
    assert len(case7_scenarios(case)) == 5
    case.diagram["diagram"]["connections"][1][1] = "mega:3"
    with pytest.raises(ValueError, match="wiring"):
        case7_scenarios(case)
    case = synthetic_case()
    case.tests[0]["led1"] = "on"
    with pytest.raises(ValueError, match="expectation"):
        case7_scenarios(case)
    case = synthetic_case()
    case.diagram["diagram"]["connections"][0][0] = []
    with pytest.raises(ValueError, match="connections"):
        case7_scenarios(case)


@pytest.mark.parametrize("inputs", [(float("nan"), 0, 0), (0, -0.1, 0), (0, 0, 1.1)])
def test_rejects_bad_analog_inputs(tmp_path, inputs):
    with pytest.raises(ValueError, match="potentiometer"):
        simulate_case7(tmp_path / "missing.hex", inputs)


@pytest.mark.parametrize(
    "high,undefined,expected,passed",
    [(8000, 0, "off", True), (8001, 0, "off", False),
     (792000, 0, "on", True), (791999, 0, "on", False), (0, 1, "off", False)],
)
def test_endpoint_thresholds(high, undefined, expected, passed):
    trace = Case7Trace(
        simulator="avr8js-mega-case7", inputs=[0.0, 0.0, 0.0], pin=2, start_ms=50, end_ms=100,
        high_cycles=high, low_cycles=800000 - high - undefined,
        undefined_cycles=undefined, transitions=0,
    )
    assert endpoint_matches(trace, expected) is passed


@pytest.mark.skipif(
    os.environ.get("SIMLOOP_TEST_ARDUINO") != "1" or os.environ.get("SIMLOOP_TEST_AVR8JS") != "1",
    reason="requires Arduino AVR core and cached Deno AVR8js",
)
def test_real_mega_pwm_adc_and_negative_controls(tmp_path):
    case = synthetic_case()
    deno = os.environ.get("SIMLOOP_DENO", "deno")
    source = """
void setup() { pinMode(2, OUTPUT); }
void loop() {
  int upper = analogRead(A3), lower = analogRead(A4), control = analogRead(A5);
  int value = upper >= lower ? (lower + (long)control * (upper - lower) / 1023) / 4 : 0;
  analogWrite(2, value);
  delay(10);
}
"""
    report = verify_case7(case, source, tmp_path, deno)
    assert report["status"] == "bounded_pass", report
    assert len(report["scenarios"]) == 5
    trace = simulate_case7(Path(report["build"]["hex_path"]), (1, 0, 0.5), deno)
    assert trace.undefined_cycles == 0
    assert 0.47 <= trace.high_cycles / 800000 <= 0.53
    assert trace.transitions > 10
    extended = verify_case7(case, source, tmp_path, deno, with_intermediate=True, with_transitions=True)
    assert extended["status"] == "bounded_pass", extended
    assert len(extended["scenarios"]) == 15
    setup_only = source.replace("void setup() { pinMode(2, OUTPUT); }\nvoid loop() {", "void setup() { pinMode(2, OUTPUT);")
    setup_only += "\nvoid loop() {}"
    assert verify_case7(case, setup_only, tmp_path, deno, with_intermediate=True)["status"] == "bounded_pass"
    transitions = verify_case7(case, setup_only, tmp_path, deno, with_transitions=True)
    assert transitions["status"] == "bounded_fail"
    assert "Transition input sequence" in _feedback(transitions)
    assert "transition, 100-150 ms" in _feedback(transitions)
    binary_only = source.replace("analogWrite(2, value)", "digitalWrite(2, value >= 128 ? HIGH : LOW)")
    assert verify_case7(case, binary_only, tmp_path, deno)["status"] == "bounded_pass"
    assert verify_case7(case, binary_only, tmp_path, deno, with_intermediate=True)["status"] == "bounded_fail"
    servo = compile_sketch(
        "#include <Servo.h>\nServo servo; void setup() { servo.attach(2); servo.write(0); } void loop() {}",
        mock_mode=False, work_dir=tmp_path, board="mega",
    )
    assert servo.status == BuildStatus.SUCCESS, servo.stderr
    assert servo.hex_path is not None
    servo_trace = simulate_case7(Path(servo.hex_path), (0, 0, 0), deno)
    assert servo_trace.undefined_cycles == 0
    assert 0.015 <= servo_trace.high_cycles / 800000 <= 0.05
    assert servo_trace.transitions >= 5
    for mutant in (
        source.replace("upper >= lower", "upper < lower"),
        source.replace("analogWrite(2, value)", "analogWrite(3, value)"),
        "void setup() { pinMode(2, OUTPUT); } void loop() { digitalWrite(2, HIGH); }",
        "void setup() { pinMode(2, OUTPUT); } void loop() { digitalWrite(2, LOW); }",
        "void setup() {} void loop() {}",
    ):
        assert verify_case7(case, mutant, tmp_path, deno)["status"] == "bounded_fail"


@pytest.mark.skipif(
    not os.environ.get("SIMLOOP_EMBEDBENCH_DATASET")
    or os.environ.get("SIMLOOP_TEST_ARDUINO") != "1"
    or os.environ.get("SIMLOOP_TEST_AVR8JS") != "1",
    reason="requires pinned dataset and real Arduino and AVR8js tools",
)
def test_pinned_case7_reference(tmp_path):
    dataset = Path(os.environ["SIMLOOP_EMBEDBENCH_DATASET"]).read_bytes()
    case = next(case for case in load_first_twenty(dataset) if case.case_id == 7)
    report = verify_case7(case, case.reference_source, tmp_path, os.environ.get("SIMLOOP_DENO", "deno"),
                          with_intermediate=True, with_transitions=True)
    assert report["status"] == "bounded_pass", report


def test_compile_failure_is_not_a_pass(tmp_path, monkeypatch):
    from simloop.state import BuildResult
    monkeypatch.setattr(
        "simloop.harness.mega_case7.compile_sketch",
        lambda *args, **kwargs: BuildResult(status=BuildStatus.COMPILE_ERROR, stderr="bad source"),
    )
    result = verify_case7(synthetic_case(), "bad source", tmp_path)
    assert result["status"] == "build_failed"
    assert not result["scenarios"]
