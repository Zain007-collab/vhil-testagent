import json
import pytest

from simloop.experiments.local_matrix import CONFIGS, run_matrix


def test_matrix_records_all_configurations_and_errors(tmp_path, monkeypatch):
    seen = []
    def replay(scenario, provider, directory, **kwargs):
        seen.append((scenario, kwargs["button_scenario"], kwargs["max_attempts"]))
        return {
            "status": "error" if len(seen) == 1 else "bounded_pass",
            "error": "missing tool" if len(seen) == 1 else None,
            "attempts": [{"status": "bounded_pass",
                          "provider_metadata": {"model": "local", "prompt_eval_count": 5, "eval_count": 2}}],
        }
    monkeypatch.setattr("simloop.experiments.local_matrix.run_replay", replay)
    monkeypatch.setattr("simloop.experiments.local_matrix.environment_metadata", lambda deno: {"deno": deno})
    report = run_matrix(tmp_path, repeats=2)
    assert len(report["runs"]) == 2 * len(CONFIGS) * 2
    assert report["status"] == "incomplete"
    assert report["runs"][0]["error"] == "missing tool"
    assert report["runs"][0]["successful_model_calls"] == 1
    assert report["runs"][0]["prompt_tokens"] == 5
    assert len(report["summary"]) == 2 * len(CONFIGS)
    assert report["summary"][0]["errors"] == 1
    assert report["summary"][0]["bounded_passes"] == 1
    assert all(button == "both" for scenario, button, _ in seen if scenario == "button")
    assert json.loads((tmp_path / "matrix.json").read_text()) == report


def test_invalid_or_existing_matrix_is_rejected(tmp_path):
    with pytest.raises(ValueError):
        run_matrix(tmp_path, repeats=0)
    (tmp_path / "matrix.json").write_text("existing")
    with pytest.raises(FileExistsError):
        run_matrix(tmp_path)
