"""Validate the specific shift-register circuits used by selected development cases."""

from simloop.experiments.embedbench_development import DevelopmentCase


def validate_shift_circuit(
    case: DevelopmentCase, case_id: int, *, potentiometers: int, button: bool, displays: int,
    bargraph: bool = False,
) -> None:
    if case.case_id != case_id or len(case.diagram) != 1 or displays not in (1, 2):
        raise ValueError(f"Only the specified development case {case_id} circuit is supported")
    diagram = next(iter(case.diagram.values()))
    if not isinstance(diagram, dict) or not isinstance(diagram.get("parts"), list):
        raise ValueError(f"Invalid case {case_id} diagram")
    parts = diagram["parts"]
    expected_parts = {
        "mega": "wokwi-arduino-mega",
        **{f"sr{i}": "wokwi-74hc595" for i in range(1, displays + 1)},
        **{f"sevseg{i}": "wokwi-7segment" for i in range(1, displays + 1)},
        **{f"pot{i}": "wokwi-slide-potentiometer" for i in range(1, potentiometers + 1)},
    }
    if button:
        expected_parts["btn1"] = "wokwi-pushbutton"
    if bargraph:
        expected_parts["bargraph1"] = "wokwi-led-bar-graph"
    if (
        len(parts) != len(expected_parts)
        or not all(isinstance(part, dict) and isinstance(part.get("id"), str) for part in parts)
        or {part["id"]: part.get("type") for part in parts} != expected_parts
    ):
        raise ValueError(f"Case {case_id} components differ from the supported circuit")
    for part in parts:
        if part["id"].startswith("sevseg"):
            attrs = part.get("attrs", {})
            if not isinstance(attrs, dict) or attrs.get("common", "anode") != "anode" or attrs.get("digits", "1") != "1":
                raise ValueError(f"Case {case_id} requires single-digit common-anode displays")
    connections = {
        frozenset(pair) for pair in (
            ("mega:5V", "sr1:VCC"), ("mega:A2", "sr1:SHCP"), ("mega:A1", "sr1:STCP"),
            ("mega:A0", "sr1:DS"), ("sr1:VCC", "sr1:MR"), ("sr1:MR", "sevseg1:COM.1"),
            ("mega:GND.3", "sr1:GND"), ("sr1:GND", "sr1:OE"),
            *((f"sr{n}:Q{i}", f"sevseg{n}:{segment}")
              for n in range(1, displays + 1) for i, segment in enumerate("ABCDEFG")),
            *((f"pot{i}:{terminal}", target) for i in range(1, potentiometers + 1) for terminal, target in (
                ("GND", "mega:GND.1"), ("VCC", "mega:5V"), ("SIG", f"mega:A{i + 2}"),
            )),
        )
    }
    if displays == 2:
        connections.update(frozenset(pair) for pair in (
            ("sr1:SHCP", "sr2:SHCP"), ("sr1:STCP", "sr2:STCP"), ("sr1:Q7S", "sr2:DS"),
            ("sr1:VCC", "sr2:MR"), ("sr1:VCC", "sr2:VCC"), ("sr1:OE", "sr2:OE"),
            ("sevseg1:COM.1", "sevseg2:COM.1"), ("sr1:GND", "sr2:GND"),
        ))
    if button:
        connections.update((frozenset(("mega:GND.1", "btn1:2.r")), frozenset(("mega:2", "btn1:1.l"))))
    if bargraph:
        connections.update(frozenset(pair) for pair in (
            *((f"mega:{i + 1}", f"bargraph1:A{i}") for i in range(1, 11)),
            *(("mega:GND.1", f"bargraph1:C{i}") for i in range(1, 11)),
        ))
    actual = diagram.get("connections")
    if (
        not isinstance(actual, list) or len(actual) != len(connections)
        or not all(isinstance(c, list) and len(c) >= 2 and all(isinstance(x, str) for x in c[:2])
                   for c in actual)
        or {frozenset(c[:2]) for c in actual} != connections
    ):
        raise ValueError(f"Case {case_id} wiring differs from the supported circuit")
