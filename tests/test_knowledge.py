import os

import pytest

from simloop.agents.knowledge import retrieve_documentation, run
from simloop.harness.avr_verification import verify_avr
from simloop.state import AgentState, Platform, TaskSpec


@pytest.mark.parametrize("platform", [Platform.AVR_ATMEGA328P, Platform.ESP32, Platform.RP2040])
def test_supported_platforms_return_their_own_knowledge(platform):
    docs = retrieve_documentation(platform.value.upper(), ["button"])
    assert docs["platform"] == platform.value
    assert docs["sdk_version"]
    assert docs["required_headers"]
    assert ("software_debounce" in docs["snippets"]) == (platform == Platform.AVR_ATMEGA328P)


@pytest.mark.parametrize("platform", [Platform.ARM_CORTEX_M4.value, "unknown", ""])
def test_unsupported_platform_fails_without_avr_fallback(platform):
    with pytest.raises(ValueError, match="No knowledge available for platform"):
        retrieve_documentation(platform, ["button"])


def test_run_does_not_replace_state_with_wrong_platform():
    state = AgentState(task_spec=TaskSpec(
        task_id="arm", title="ARM", description="ARM task", platform=Platform.ARM_CORTEX_M4,
    ))
    with pytest.raises(ValueError, match="arm-cortex-m4"):
        run(state)
    assert state.knowledge_context == {}


def test_retrieved_collections_do_not_mutate_shared_knowledge():
    docs = retrieve_documentation(Platform.AVR_ATMEGA328P.value, [])
    docs["required_headers"].clear()
    docs["api_signatures"].clear()
    docs["guidelines"].clear()
    fresh = retrieve_documentation(Platform.AVR_ATMEGA328P.value, [])
    assert fresh["required_headers"]
    assert fresh["api_signatures"]
    assert fresh["guidelines"]


def test_cli_reports_unsupported_knowledge_without_traceback(monkeypatch):
    from click.testing import CliRunner
    import run as cli

    task = TaskSpec(task_id="arm", title="ARM", description="ARM task", platform=Platform.ARM_CORTEX_M4)
    monkeypatch.setattr(cli, "_load_task", lambda task_id: task)
    monkeypatch.setattr(cli, "run_baseline_b0", lambda **kwargs: AgentState(task_spec=task))
    result = CliRunner().invoke(cli.main, ["--mock", "--with-knowledge"])
    assert result.exit_code == 1
    assert "No knowledge available for platform: arm-cortex-m4" in result.output
    assert "Traceback" not in result.output


@pytest.mark.skipif(
    os.environ.get("SIMLOOP_TEST_AVR8JS") != "1",
    reason="requires Arduino CLI, AVR core and Deno",
)
@pytest.mark.parametrize("scenario", ["basic", "release_bounce"])
def test_actual_debounce_snippet_with_real_firmware(tmp_path, scenario):
    snippet = retrieve_documentation(Platform.AVR_ATMEGA328P.value, ["button"])["snippets"]["software_debounce"]
    assert snippet.count("// Handle confirmed press") == 1
    snippet = snippet.replace("// Handle confirmed press", "ledState = !ledState; digitalWrite(LED_PIN, ledState);")
    sketch = (
        "const int BUTTON_PIN = 2, LED_PIN = 13;\n"
        "bool ledState = false;\n"
        "void setup() { pinMode(BUTTON_PIN, INPUT_PULLUP); "
        "pinMode(LED_PIN, OUTPUT); digitalWrite(LED_PIN, LOW); }\n"
        f"void loop() {{\n{snippet}\n}}\n"
    )
    result = verify_avr(
        sketch, "button", tmp_path, os.environ.get("SIMLOOP_DENO", "deno"),
        button_scenario=scenario,
    )
    assert result["evaluation"]["passed"], result["evaluation"]["reason"]
    assert len(result["trace"]["stimuli"]) == 9
    assert result["evaluation"]["transitions_checked"] == 2
