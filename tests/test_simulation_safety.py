from unittest.mock import patch

from simloop.harness.wokwi_runner import run_simulation
from simloop.state import BuildResult, BuildStatus, Schematic, SimStatus, TaskSpec


def test_direct_live_simulation_fails_closed():
    task = TaskSpec(task_id="test", title="Test", description="Test")
    build = BuildResult(status=BuildStatus.SUCCESS)
    with patch("httpx.Client", side_effect=AssertionError("network must not be used")):
        result = run_simulation(task, build, Schematic(), mock_mode=False, api_key="placeholder")
    assert result.sim_status == SimStatus.ERROR
    assert not result.verdict
    assert "not yet implemented" in result.assertions_failed[0]
