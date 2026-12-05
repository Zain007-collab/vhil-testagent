import json

import pytest

from simloop.experiments.embedbench_case7_agent import _feedback, run_case7_repair
from test_mega_case7 import synthetic_case


def fail_result():
    return {
        "status": "bounded_fail",
        "scenarios": [{
            "kind": "additional_brightness", "passed": False, "inputs": [1, 0, 0.5],
            "expected_duty": 0.5, "duty": 0.1,
            "trace": {"start_ms": 50, "end_ms": 100, "undefined_cycles": 0},
        }],
    }


def test_supplied_sketch_repair_uses_observations(tmp_path, monkeypatch):
    results = iter([fail_result(), {"status": "bounded_pass", "scenarios": []}])
    prompts = []
    monkeypatch.setattr(
        "simloop.experiments.embedbench_case7_agent.verify_case7",
        lambda *args, **kwargs: next(results),
    )
    def generate(client, payload):
        prompts.append(payload["prompt"])
        return {"response": "revised firmware", "done": True}
    monkeypatch.setattr("simloop.experiments.embedbench_case7_agent._generate", generate)
    report = run_case7_repair(synthetic_case(), tmp_path, initial_source="bad firmware")
    assert report["status"] == "bounded_pass"
    assert len(report["attempts"]) == 2
    assert "bad firmware" in prompts[0]
    assert "observed high duty 0.1000" in prompts[0]
    assert "expected duty 0.5" in prompts[0]
    assert "static after reset, 50-100 ms" in prompts[0]
    assert json.loads((tmp_path / "trajectory.json").read_text()) == report


def test_transition_feedback_includes_sequence_and_observation_window():
    result = fail_result()
    result["scenarios"][0]["kind"] = "additional_transition"
    result["scenarios"][0]["trace"]["start_ms"] = 200
    result["scenarios"][0]["trace"]["end_ms"] = 250
    result["dynamic_trace"] = {"applied": [
        {"time_us": 50000, "values": [1, 0, 0.25]},
        {"time_us": 150000, "values": [1, 0, 0.5]},
    ]}
    feedback = _feedback(result)
    assert "50000 us: [1, 0, 0.25]; 150000 us: [1, 0, 0.5]" in feedback
    assert "transition, 200-250 ms" in feedback


def test_missing_library_stops_without_model_request(tmp_path, monkeypatch):
    result = {"status": "build_failed", "build": {
        "status": "compile_error", "stderr": "sketch.ino:1:10: fatal error: Missing.h: No such file",
    }}
    monkeypatch.setattr("simloop.experiments.embedbench_case7_agent.verify_case7", lambda *a, **k: result)
    monkeypatch.setattr(
        "simloop.experiments.embedbench_case7_agent._generate",
        lambda *a, **k: pytest.fail("must not call model on infrastructure failure"),
    )
    report = run_case7_repair(synthetic_case(), tmp_path, initial_source="bad")
    assert report["status"] == "error"
    assert "Missing.h" in report["error"]


def test_simulation_error_is_persisted(tmp_path, monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError("simulation broke")
    monkeypatch.setattr("simloop.experiments.embedbench_case7_agent.verify_case7", fail)
    report = run_case7_repair(synthetic_case(), tmp_path, initial_source="candidate")
    assert report["status"] == "error"
    assert json.loads((tmp_path / "trajectory.json").read_text())["error"] == "simulation broke"


def test_attempt_limit_and_invalid_output(tmp_path, monkeypatch):
    monkeypatch.setattr("simloop.experiments.embedbench_case7_agent.verify_case7", lambda *a, **k: fail_result())
    report = run_case7_repair(synthetic_case(), tmp_path, initial_source="candidate", max_attempts=1)
    assert report["status"] == "attempt_limit_reached"
    other = tmp_path / "other"
    other.mkdir()
    monkeypatch.setattr(
        "simloop.experiments.embedbench_case7_agent._generate",
        lambda *a, **k: {"done": True, "response": "code", "done_reason": "length"},
    )
    assert run_case7_repair(synthetic_case(), other)["status"] == "error"
