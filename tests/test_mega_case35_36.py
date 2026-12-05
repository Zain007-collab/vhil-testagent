import os
from pathlib import Path

import pytest

from simloop.experiments.embedbench_development import load_first_twenty
from simloop.harness.mega_case35_36 import shift_pot_scenarios, verify_shift_pots
from test_mega_case16 import synthetic_case as shift_button_case


def synthetic_case(case_id):
    case = shift_button_case()
    diagram = case.diagram["diagram"]
    diagram["parts"] = [part for part in diagram["parts"] if part["id"] != "btn1"]
    diagram["connections"] = [c for c in diagram["connections"] if not any(x.startswith("btn1:") for x in c)]
    if case_id == 36:
        diagram["parts"] = [p for p in diagram["parts"] if p["id"] not in ("sr2", "sevseg2")]
        diagram["connections"] = [
            c for c in diagram["connections"] if not any(x.startswith(("sr2:", "sevseg2:")) for x in c)
        ]
    for i in range(1, 2 if case_id == 35 else 3):
        diagram["parts"].append({"id": f"pot{i}", "type": "wokwi-slide-potentiometer"})
        diagram["connections"].extend([
            [f"pot{i}:GND", "mega:GND.1"], [f"pot{i}:VCC", "mega:5V"],
            [f"pot{i}:SIG", f"mega:A{i + 2}"],
        ])
    if case_id == 35:
        tests = [
            {"time": time, "state": {"pot1": pot, "sevseg1": digit, "sevseg2": digit}}
            for time, pot, digit in ((0.5, "0%", "0"), (1.0, "100%", "9"), (1.5, "0%", "0"))
        ]
    else:
        tests = [
            {"time": time, "state": {"pot1": a, "pot2": b, "sevseg1": digit}}
            for time, a, b, digit in (
                (0.5, "0% (0)", "0% (0)", "0"), (1.0, "100% (1023)", "0% (0)", "9"),
                (1.5, "100% (1023)", "100% (1023)", "8"), (2.0, "0% (0)", "100% (1023)", "9"),
            )
        ]
    return type(case)(case_id, "test", case.diagram, "", tests)


@pytest.mark.parametrize("case_id", [35, 36])
def test_shift_pot_adapter_rejects_wiring_and_tests(case_id):
    case = synthetic_case(case_id)
    assert len(shift_pot_scenarios(case)) == (3 if case_id == 35 else 4)
    case.diagram["diagram"]["connections"][1][0] = "mega:A7"
    with pytest.raises(ValueError, match="wiring"):
        shift_pot_scenarios(case)
    case = synthetic_case(case_id)
    case.tests[1]["state"]["sevseg1"] = "0"
    with pytest.raises(ValueError, match="tests differ"):
        shift_pot_scenarios(case)


@pytest.mark.skipif(
    not os.environ.get("SIMLOOP_EMBEDBENCH_DATASET")
    or os.environ.get("SIMLOOP_TEST_ARDUINO") != "1"
    or os.environ.get("SIMLOOP_TEST_AVR8JS") != "1",
    reason="requires pinned dataset and real Arduino and AVR8js tools",
)
@pytest.mark.parametrize("case_id", [35, 36])
def test_pinned_shift_pot_reference_and_negative_controls(tmp_path, case_id):
    data = Path(os.environ["SIMLOOP_EMBEDBENCH_DATASET"]).read_bytes()
    case = next(case for case in load_first_twenty(data) if case.case_id == case_id)
    deno = os.environ.get("SIMLOOP_DENO", "deno")
    report = verify_shift_pots(case, case.reference_source, tmp_path, deno, with_extra=True)
    assert report["status"] == "bounded_pass", report
    for mutant in (
        case.reference_source.replace("analogRead(POT1_PIN)", "0").replace("analogRead(POT_PIN)", "0"),
        case.reference_source.replace("digitalWrite(STCP_PIN, HIGH)", "digitalWrite(STCP_PIN, LOW)"),
        "void setup() {} void loop() {}",
    ):
        assert verify_shift_pots(case, mutant, tmp_path, deno)["status"] == "bounded_fail"
    if case_id == 35:
        original = "shiftOut(DS_PIN, SHCP_PIN, MSBFIRST, onesCode);\n  shiftOut(DS_PIN, SHCP_PIN, MSBFIRST, tensCode);"
        swapped = "shiftOut(DS_PIN, SHCP_PIN, MSBFIRST, tensCode);\n  shiftOut(DS_PIN, SHCP_PIN, MSBFIRST, onesCode);"
        assert original in case.reference_source
        mutant = case.reference_source.replace(original, swapped)
        assert verify_shift_pots(case, mutant, tmp_path, deno)["status"] == "bounded_pass"
        assert verify_shift_pots(case, mutant, tmp_path, deno, with_extra=True)["status"] == "bounded_fail"
