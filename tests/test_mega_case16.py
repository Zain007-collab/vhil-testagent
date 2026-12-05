import os
from pathlib import Path

import pytest

from simloop.experiments.embedbench_development import DevelopmentCase, load_first_twenty
from simloop.harness.mega_case16 import case16_scenarios, verify_case16


def synthetic_case():
    parts = [
        {"id": "mega", "type": "wokwi-arduino-mega"},
        *[{"id": f"sr{i}", "type": "wokwi-74hc595"} for i in (1, 2)],
        *[{"id": f"sevseg{i}", "type": "wokwi-7segment", "attrs": {}} for i in (1, 2)],
        {"id": "btn1", "type": "wokwi-pushbutton"},
    ]
    connections = [list(pair) for pair in (
        ("mega:5V", "sr1:VCC"), ("mega:A2", "sr1:SHCP"), ("mega:A1", "sr1:STCP"),
        ("mega:A0", "sr1:DS"), ("sr1:VCC", "sr1:MR"), ("sr1:MR", "sevseg1:COM.1"),
        ("mega:GND.3", "sr1:GND"), ("sr1:GND", "sr1:OE"),
        ("sr1:SHCP", "sr2:SHCP"), ("sr1:STCP", "sr2:STCP"), ("sr1:Q7S", "sr2:DS"),
        ("sr1:VCC", "sr2:MR"), ("sr1:VCC", "sr2:VCC"), ("sr1:OE", "sr2:OE"),
        ("sevseg1:COM.1", "sevseg2:COM.1"), ("sr1:GND", "sr2:GND"),
        ("mega:GND.1", "btn1:2.r"), ("mega:2", "btn1:1.l"),
        *((f"sr{n}:Q{i}", f"sevseg{n}:{segment}")
          for n in (1, 2) for i, segment in enumerate("ABCDEFG")),
    )]
    tests = [{"state": {"sevseg1": left, "sevseg2": right}}
             for left, right in (("0", "0"), ("3", "7"), ("7", "4"), ("0", "0"))]
    return DevelopmentCase(16, "test", {"diagram": {"parts": parts, "connections": connections}}, "", tests)


def test_case16_adapter_rejects_bad_wiring_and_display():
    case = synthetic_case()
    assert len(case16_scenarios(case)) == 4
    case.diagram["diagram"]["connections"][1][0] = "mega:A3"
    with pytest.raises(ValueError, match="wiring"):
        case16_scenarios(case)
    case = synthetic_case()
    case.diagram["diagram"]["parts"][3]["attrs"]["common"] = "cathode"
    with pytest.raises(ValueError, match="common-anode"):
        case16_scenarios(case)
    case = synthetic_case()
    case.tests[1]["state"]["sevseg1"] = "5"
    with pytest.raises(ValueError, match="tests differ"):
        case16_scenarios(case)


@pytest.mark.skipif(
    os.environ.get("SIMLOOP_TEST_ARDUINO") != "1" or os.environ.get("SIMLOOP_TEST_AVR8JS") != "1",
    reason="requires Arduino AVR core and cached Deno AVR8js",
)
def test_case16_shift_register_and_button_controls(tmp_path):
    source = """
byte codes[] = {0xc0, 0xf9, 0xa4, 0xb0, 0x99, 0x92, 0x82, 0xf8, 0x80, 0x90};
int number = 0;
void display() {
  shiftOut(A0, A2, MSBFIRST, codes[number % 10]);
  shiftOut(A0, A2, MSBFIRST, codes[number / 10]);
  digitalWrite(A1, HIGH); digitalWrite(A1, LOW);
}
void setup() {
  pinMode(A0, OUTPUT); pinMode(A1, OUTPUT); pinMode(A2, OUTPUT); pinMode(2, INPUT_PULLUP); display();
}
void loop() {
  if (digitalRead(2) == LOW) {
    number += 37; if (number > 99) number = 0; display();
    while (digitalRead(2) == LOW) {}
  }
}
"""
    deno = os.environ.get("SIMLOOP_DENO", "deno")
    case = synthetic_case()
    report = verify_case16(case, source, tmp_path, deno)
    assert report["status"] == "bounded_pass", report
    assert len(report["scenarios"]) == 4
    for mutant in (
        source.replace("number += 37", "number += 27"),
        source.replace("codes[number % 10]", "codes[number / 10]"),
        source.replace("digitalWrite(A1, HIGH)", "digitalWrite(A3, HIGH)"),
        source.replace("digitalRead(2)", "digitalRead(3)"),
        "void setup() { pinMode(A0, OUTPUT); pinMode(A1, OUTPUT); pinMode(A2, OUTPUT); "
        "digitalWrite(A1, HIGH); digitalWrite(A1, LOW); } void loop() {}",
        "void setup() {} void loop() {}",
    ):
        assert verify_case16(case, mutant, tmp_path, deno)["status"] == "bounded_fail"
    partial = """
void setup() {
  pinMode(A0, OUTPUT); pinMode(A1, OUTPUT); pinMode(A2, OUTPUT);
  for (int i = 0; i < COUNT; i++) {
    digitalWrite(A2, HIGH); digitalWrite(A2, LOW);
  }
  digitalWrite(A1, HIGH); digitalWrite(A1, LOW);
}
void loop() {}
"""
    seven = verify_case16(case, partial.replace("COUNT", "7"), tmp_path, deno)
    eight = verify_case16(case, partial.replace("COUNT", "8"), tmp_path, deno)
    assert seven["trace"]["observed"][0]["sr1"] is None
    assert eight["trace"]["observed"][0]["sr1"] == 0
    assert eight["trace"]["observed"][0]["sr2"] is None


@pytest.mark.skipif(
    not os.environ.get("SIMLOOP_EMBEDBENCH_DATASET")
    or os.environ.get("SIMLOOP_TEST_ARDUINO") != "1"
    or os.environ.get("SIMLOOP_TEST_AVR8JS") != "1",
    reason="requires pinned dataset and real Arduino and AVR8js tools",
)
def test_pinned_case16_reference(tmp_path):
    data = Path(os.environ["SIMLOOP_EMBEDBENCH_DATASET"]).read_bytes()
    case = next(case for case in load_first_twenty(data) if case.case_id == 16)
    result = verify_case16(case, case.reference_source, tmp_path, os.environ.get("SIMLOOP_DENO", "deno"))
    assert result["status"] == "bounded_pass", result
