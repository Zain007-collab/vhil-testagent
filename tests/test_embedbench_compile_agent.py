import json

import pytest

from simloop.experiments.embedbench_compile_agent import run_case
from simloop.experiments.embedbench_development import DevelopmentCase
from simloop.state import BuildResult, BuildStatus


def case():
    return DevelopmentCase(
        7, "Arduino (uno) development task",
        {"Arduino Mega": {"parts": [{"type": "wokwi-arduino-mega", "id": "mega"}]}},
        "REFERENCE MUST NOT BE IN PROMPT", [{"secret_test_marker": "NOT IN PROMPT"}],
    )


def test_compile_repair_receives_source_and_diagnostics(tmp_path, monkeypatch):
    prompts = []
    def generate(client, payload):
        prompts.append(payload["prompt"])
        return {"response": "broken" if len(prompts) == 1 else "fixed", "done": True}
    def compile_source(source, **kwargs):
        assert kwargs["board"] == "mega"
        if source == "broken":
            return BuildResult(status=BuildStatus.COMPILE_ERROR, stderr="/tmp/sketch.ino:1:2: error: expected ;")
        return BuildResult(status=BuildStatus.SUCCESS)
    monkeypatch.setattr("simloop.experiments.embedbench_compile_agent._generate", generate)
    monkeypatch.setattr("simloop.experiments.embedbench_compile_agent.compile_sketch", compile_source)
    report = run_case(case(), tmp_path)
    assert report["status"] == "compiled_unverified"
    assert [a["status"] for a in report["attempts"]] == ["compile_failed", "compile_success"]
    assert "expected ;" in prompts[1] and "broken" in prompts[1]
    assert "REFERENCE MUST NOT" not in prompts[0] and "secret_test_marker" not in prompts[0]
    assert json.loads((tmp_path / "trajectory.json").read_text()) == report


def test_missing_library_does_not_trigger_repair(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "simloop.experiments.embedbench_compile_agent._generate",
        lambda client, payload: {"response": "code", "done": True},
    )
    monkeypatch.setattr(
        "simloop.experiments.embedbench_compile_agent.compile_sketch",
        lambda *args, **kwargs: BuildResult(
            status=BuildStatus.COMPILE_ERROR, stderr="sketch.ino:1:10: fatal error: Servo.h: No such file"
        ),
    )
    report = run_case(case(), tmp_path)
    assert report["status"] == "error"
    assert len(report["attempts"]) == 1


@pytest.mark.parametrize("data", [
    {"response": "code", "done": True, "done_reason": "length"},
    {"response": "", "done": True},
    {"response": "code", "done": False},
])
def test_invalid_or_truncated_model_output_is_not_compiled(tmp_path, monkeypatch, data):
    monkeypatch.setattr("simloop.experiments.embedbench_compile_agent._generate", lambda client, payload: data)
    monkeypatch.setattr("simloop.experiments.embedbench_compile_agent.compile_sketch",
                        lambda *args, **kwargs: pytest.fail("must not compile incomplete output"))
    assert run_case(case(), tmp_path)["status"] == "error"
