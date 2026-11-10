import os
from pathlib import Path
import subprocess
import sys

import pytest

from simloop.baselines.baseline_b0 import run_baseline_b0
from simloop.harness.compiler import compile_sketch
from simloop.state import AgentPhase, BuildStatus, Platform, TaskSpec


@pytest.fixture
def task():
    return TaskSpec(task_id="test", title="Test", description="Test task")


@pytest.mark.parametrize(
    ("anthropic_key", "wokwi_key", "missing"),
    [
        ("", "", "ANTHROPIC_API_KEY"),
        ("present", "", "WOKWI_API_KEY"),
        ("", "present", "ANTHROPIC_API_KEY"),
    ],
)
def test_live_mode_requires_both_keys(monkeypatch, task, anthropic_key, wokwi_key, missing):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("WOKWI_API_KEY", raising=False)
    monkeypatch.setattr(
        "simloop.baselines.baseline_b0._call_llm",
        lambda *args: pytest.fail("missing keys must be detected before API calls"),
    )

    state = run_baseline_b0(
        task, mock_mode=False, api_key=anthropic_key, wokwi_api_key=wokwi_key
    )

    assert state.phase == AgentPhase.FAILED
    assert missing in state.error_message
    assert state.current_draft is None
    assert state.budget.llm_calls_used == 0


def test_live_mode_reports_unimplemented_pipeline_before_api_call(monkeypatch, task):
    def unexpected_call(*args, **kwargs):
        pytest.fail("live mode must not call the API before the pipeline is ready")

    monkeypatch.setattr("simloop.baselines.baseline_b0._call_llm", unexpected_call)
    state = run_baseline_b0(task, api_key="present", wokwi_api_key="present")

    assert state.phase == AgentPhase.FAILED
    assert "not yet implemented" in state.error_message
    assert state.budget.llm_calls_used == 0


def test_real_compiler_does_not_fall_back_to_mock(monkeypatch, tmp_path):
    monkeypatch.setattr("simloop.harness.compiler._toolchain_available", lambda _: False)

    result = compile_sketch(
        "void setup() {} void loop() {}", Platform.AVR_ATMEGA328P,
        mock_mode=False, work_dir=tmp_path,
    )

    assert result.status == BuildStatus.COMPILE_ERROR
    assert "arduino-cli" in result.stderr


@pytest.mark.parametrize("evaluate", [False, True])
def test_cli_live_mode_reports_missing_keys_and_exits_nonzero(evaluate):
    root = Path(__file__).resolve().parents[1]
    env = os.environ.copy()
    env.pop("ANTHROPIC_API_KEY", None)
    env.pop("WOKWI_API_KEY", None)
    args = [sys.executable, str(root / "run.py")]
    if evaluate:
        args.append("--eval")

    result = subprocess.run(args, cwd=root, env=env, capture_output=True, text=True)

    assert result.returncode != 0
    assert "ANTHROPIC_API_KEY" in result.stdout
    assert "WOKWI_API_KEY" in result.stdout
    if evaluate:
        assert "pass@1 not calculated" in result.stdout
