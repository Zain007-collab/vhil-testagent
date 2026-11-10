import json
from click.testing import CliRunner

from export_matrix_evidence import main


def test_export_preserves_outcome_and_redacts_paths(tmp_path):
    run = tmp_path / "run"
    run.mkdir()
    (run / "blink-full-1").mkdir()
    trajectory = {"scenario": "blink", "status": "bounded_pass", "attempts": [],
                  "trace_path": str(run / "firmware.hex")}
    (run / "blink-full-1" / "trajectory.json").write_text(json.dumps(trajectory))
    matrix = {
        "kind": "local_avr_development_matrix", "status": "completed", "configs": {"full": {}}, "repeats": 1,
        "runs": [
            {"scenario": scenario, "config": config, "repeat": 1, "status": "bounded_pass", "attempts": 0,
             "trajectory": "placeholder"}
            for scenario in ("blink", "button") for config in ("full", "other")
        ],
    }
    matrix["configs"]["other"] = {}
    # Each run must have its own trajectory directory.
    for index, entry in enumerate(matrix["runs"]):
        name = f"run-{index}"
        (run / name).mkdir()
        (run / name / "trajectory.json").write_text(json.dumps({**trajectory, "scenario": entry["scenario"]}))
        entry["trajectory"] = f"{name}/trajectory.json"
    matrix_path = run / "matrix.json"
    matrix_path.write_text(json.dumps(matrix))
    output = tmp_path / "export"
    result = CliRunner().invoke(main, ["--matrix", str(matrix_path), "--output-dir", str(output)])
    assert result.exit_code == 0, result.output
    exported = json.loads((output / "run-0" / "trajectory.json").read_text())
    assert exported["status"] == "bounded_pass"
    assert exported["trace_path"] == "<RUN_DIR>/firmware.hex"
    assert len(json.loads((output / "export-manifest.json").read_text())["original_sha256"]) == 5


def test_export_rejects_running_matrix(tmp_path):
    matrix = tmp_path / "matrix.json"
    matrix.write_text(json.dumps({"kind": "local_avr_development_matrix", "status": "running"}))
    result = CliRunner().invoke(main, ["--matrix", str(matrix), "--output-dir", str(tmp_path / "out")])
    assert result.exit_code != 0
    assert not (tmp_path / "out").exists()


def test_redacts_session_id():
    from export_matrix_evidence import redact
    assert redact("<HOME>/.copilot/session-state/session-id/files/arduino", []) == "<SESSION>/files/arduino"
