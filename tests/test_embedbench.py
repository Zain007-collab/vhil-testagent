import shutil
from dataclasses import dataclass

import pytest

from simloop.agents.embedbench_agent import CONFIGS, generation_messages, run_agent
from simloop.agents.intention import parse_suite
from simloop.embedbench.dataset import base_paper_prompt, extract_code, load_split, load_tasks
from simloop.embedbench.plans import plan_for
from simloop.embedbench.scenario import At, Check, Click, run_scenario
from simloop.vhil.netlist import build_circuit
from simloop.vhil.simulator import Simulation
from simloop.vhil.sketch import build_sketch, generate_prototypes, relax_const_arrays

COMPILER = shutil.which("c++")
needs_compiler = pytest.mark.skipif(COMPILER is None, reason="requires a C++ compiler")


def test_dataset_and_split_are_pinned():
    tasks = load_tasks()
    split = load_split()
    assert len(tasks) == 126
    assert len(split["development"]) == 26 and len(split["test"]) == 100
    assert not set(split["development"]) & set(split["test"])


def test_base_prompt_matches_paper_format():
    messages = base_paper_prompt(load_tasks()[1])
    assert messages[0]["content"] == "You are an expert in embeded system design."
    user = messages[1]["content"]
    assert "Arduino (mega)" in user and "(uno)" not in user
    assert "['led1:A', 'mega:2']" in user
    assert user.rstrip().endswith('The package you can use is "Servo.h"')


def test_extract_code_prefers_last_arduino_block():
    response = "<think>```arduino\nwrong\n```</think>```cpp\nnot this\n```\n```arduino\nvoid setup(){}\n```"
    assert extract_code(response) == "void setup(){}\n"
    assert extract_code("no code here") is None


def test_prototypes_ignore_comments_and_defaults():
    source = "// helper\nvoid show(int d) { }\nint twice(int x = 2) { return 2 * x; }\nvoid setup() { show(1); }\n"
    prototypes, offset = generate_prototypes(source)
    assert prototypes == ["void show(int d);", "void setup();"]
    assert source[offset:].startswith("void show")


def test_relax_const_arrays_only_touches_global_arrays():
    source = "const int a[2] = {1, 2};\nconst int b = 3;\nvoid f() { const int c[1] = {0}; }\n"
    assert relax_const_arrays(source) == "int a[2] = {1, 2};\nconst int b = 3;\nvoid f() { const int c[1] = {0}; }\n"


def test_every_golden_diagram_resolves():
    for task in load_tasks().values():
        assert build_circuit(task.diagram).problems == []


def test_shift_register_and_button_wiring():
    circuit = build_circuit(load_tasks()[0].diagram)
    assert circuit.sr_config == "p54,p56,p55,c1,c0"
    assert circuit.buttons["btn_stop"].pin == 5 and circuit.buttons["btn_stop"].pressed_level == 0
    assert circuit.components["sevseg1"].pins["A"] == ("sr", 0, 0)


@needs_compiler
def test_scenario_runner_on_golden_button_task(tmp_path):
    task = load_tasks()[5]  # LED toggled by k1, initially on
    firmware = build_sketch(task.golden_sketch, tmp_path)
    steps = [At(0.5), Check(1, {"led1": "on"}), Click("k1"), At(1.5), Check(2, {"led1": "off"}),
             Click("k1"), At(2.5), Check(3, {"led1": "on"})]
    with Simulation(firmware.binary, build_circuit(task.diagram)) as sim:
        results = run_scenario(sim, steps, 3)
    assert [r.passed for r in results] == [True, True, True]


def test_plans_parse_cumulative_presses():
    plan = plan_for(load_tasks()[12])
    clicks = [sum(a.times for a in seg.actions) for seg in plan]
    assert clicks == [1, 1, 1, 20]


def test_intention_suite_validation():
    task = load_tasks()[5]
    text = """```json
{"tests": [
 {"name": "toggle", "steps": [{"wait": 0.5}, {"expect": {"led1": "on"}}, {"click": "k1"}, {"wait": 0.5}, {"expect": {"led1": "off"}}]},
 {"name": "bad", "steps": [{"click": "nope"}]}
]}
```"""
    suite = parse_suite(text, task)
    assert len(suite.tests) == 1
    assert suite.tests[0]["steps"][2] == {"click": "k1", "times": 1}
    assert suite.errors and "unknown button" in suite.errors[0]


def test_knowledge_is_inserted_before_task_section():
    task = load_tasks()[0]
    plain = generation_messages(task, knowledge=False)[1]["content"]
    grounded = generation_messages(task, knowledge=True)[1]["content"]
    assert "Component Knowledge" not in plain
    assert grounded.index("Component Knowledge") < grounded.index("### Task\n")
    knowledge = grounded.split("### Component Knowledge")[1].split("### Task")[0]
    assert "74HC595:" in knowledge and "Servo: #include" not in knowledge  # task 0 has no servo


@dataclass
class FakeCompletion:
    text: str
    thoughts: str = ""
    model: str = "fake"
    model_version: str = "fake"
    finish_reason: str = "STOP"
    prompt_tokens: int = 10
    output_tokens: int = 5
    thought_tokens: int = 0
    latency_s: float = 0.0
    attempts: int = 1


class FakeLLM:
    def __init__(self, responses):
        self.responses = list(responses)
        self.messages = []

    def complete(self, messages):
        self.messages.append(messages)
        return FakeCompletion(self.responses.pop(0))

    def settings(self):
        return {"model": "fake"}


@needs_compiler
def test_agent_repairs_after_its_own_test_fails(tmp_path):
    task = load_tasks()[5]
    suite = ('```json\n{"tests": [{"name": "starts on", "steps": [{"wait": 0.5}, {"expect": {"led1": "on"}}]}]}\n```')
    broken = "```arduino\nvoid setup(){ pinMode(2, OUTPUT); }\nvoid loop(){}\n```"
    llm = FakeLLM([suite, broken, "```arduino\n" + task.golden_sketch + "\n```"])
    trajectory = run_agent(task, llm, CONFIGS["no_knowledge"], tmp_path)
    assert trajectory["attempts"] == 2
    assert trajectory["self_verified"]
    assert "expected {'led1': 'on'}" in llm.messages[2][-1]["content"]
    assert trajectory["final_code"].strip() == task.golden_sketch.strip()


def test_calibration_expectations_and_matching():
    from simloop.embedbench.calibration import expected_from, matches
    assert expected_from("led", 0.9) == "on" and expected_from("led", 0.1) == "off"
    assert expected_from("7segment", "11111100") == "0"
    assert expected_from("7segment", "10101010") is None
    assert matches("rgb-led", [0.9, 0.0, 0.1], (1, 0, 0))
    assert not matches("servo", 90.0, 120.0)
    assert matches("led-bar-graph", [1, 0.8, 0, 0, 0, 0, 0, 0, 0, 0], [1, 1, 0, 0, 0, 0, 0, 0, 0, 0])


def test_case_alignment_allows_one_missing_test():
    from simloop.embedbench.calibration import _case_alignment
    assert _case_alignment(3, 3) == [[0, 1, 2]]
    options = _case_alignment(4, 3)
    assert len(options) == 4 and [None, 0, 1, 2] in options and [0, 1, 2, None] in options
    assert _case_alignment(4, 2) == []


def test_calibrated_scenarios_cover_every_task():
    from simloop.embedbench.scenarios import scenario_for
    for task in load_tasks().values():
        steps, n_cases = scenario_for(task)
        cases = {s.case for s in steps if isinstance(s, Check)}
        assert cases and max(cases) <= n_cases
