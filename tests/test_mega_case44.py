import os
from pathlib import Path

import pytest

from simloop.experiments.embedbench_development import load_first_twenty
from simloop.harness.mega_case44 import case44_scenarios, verify_case44
from test_mega_case35_36 import synthetic_case as shift_pot_case


def synthetic_case():
    case = shift_pot_case(35)
    diagram = case.diagram["diagram"]
    diagram["parts"].append({"id": "bargraph1", "type": "wokwi-led-bar-graph"})
    diagram["connections"].extend([
        *[[f"mega:{i + 1}", f"bargraph1:A{i}"] for i in range(1, 11)],
        *[["mega:GND.1", f"bargraph1:C{i}"] for i in range(1, 11)],
    ])
    states = [
        {"potentiometer": "minimum position (0)", "sevseg1": "digit 0", "sevseg2": "digit 0",
         "bargraph": "all 10 LEDs off"},
        {"potentiometer": "maximum position (99)", "sevseg1": "digit 9", "sevseg2": "digit 9",
         "bargraph": "first 9 LEDs on, last LED off"},
        {"potentiometer": "minimum position (0)", "sevseg1": "digit 0", "sevseg2": "digit 0",
         "bargraph": "all 10 LEDs off"},
    ]
    return type(case)(44, "test", case.diagram, "", [{"time": 0.5, "state": state} for state in states])


def test_case44_rejects_wiring_and_expectation_changes():
    case = synthetic_case()
    assert len(case44_scenarios(case)) == 3
    case.diagram["diagram"]["connections"][-1][1] = "bargraph1:C9"
    with pytest.raises(ValueError, match="wiring"):
        case44_scenarios(case)
    case = synthetic_case()
    case.tests[1]["state"]["bargraph"] = "all on"
    with pytest.raises(ValueError, match="tests differ"):
        case44_scenarios(case)


@pytest.mark.skipif(
    not os.environ.get("SIMLOOP_EMBEDBENCH_DATASET")
    or os.environ.get("SIMLOOP_TEST_ARDUINO") != "1"
    or os.environ.get("SIMLOOP_TEST_AVR8JS") != "1",
    reason="requires pinned dataset and real Arduino and AVR8js tools",
)
def test_pinned_case44_reference_failure_and_corrected_control(tmp_path):
    data = Path(os.environ["SIMLOOP_EMBEDBENCH_DATASET"]).read_bytes()
    case = next(case for case in load_first_twenty(data) if case.case_id == 44)
    deno = os.environ.get("SIMLOOP_DENO", "deno")
    report = verify_case44(case, case.reference_source, tmp_path, deno, with_extra=True)
    assert report["status"] == "bounded_fail"
    assert [scenario["passed"] for scenario in report["scenarios"]] == [True, False, True, True]
    assert report["scenarios"][1]["bar"] == [1] * 10
    original = "map(value, 0, 99, 0, 10)"
    assert original in case.reference_source
    corrected = case.reference_source.replace(original, "value / 10")
    report = verify_case44(case, corrected, tmp_path, deno, with_extra=True)
    assert report["status"] == "bounded_pass", report
    wrong_pot = corrected.replace("analogRead(A3)", "0")
    assert verify_case44(case, wrong_pot, tmp_path, deno)["status"] == "bounded_fail"
    original = "shiftOut(DS_PIN, SHCP_PIN, MSBFIRST, segmentCodes[ones]);\n  shiftOut(DS_PIN, SHCP_PIN, MSBFIRST, segmentCodes[tens]);"
    swapped = "shiftOut(DS_PIN, SHCP_PIN, MSBFIRST, segmentCodes[tens]);\n  shiftOut(DS_PIN, SHCP_PIN, MSBFIRST, segmentCodes[ones]);"
    assert original in corrected
    mutant = corrected.replace(original, swapped)
    assert verify_case44(case, mutant, tmp_path, deno)["status"] == "bounded_pass"
    assert verify_case44(case, mutant, tmp_path, deno, with_extra=True)["status"] == "bounded_fail"
