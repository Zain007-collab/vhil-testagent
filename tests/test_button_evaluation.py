from simloop.harness.button_evaluation import evaluate_button, evaluate_release_bounce
from simloop.harness.avr8js import simulate_uno
from simloop.harness.avr_verification import verify_avr
from simloop.state import GpioEvent
import pytest


def event(time_ms, value):
    return GpioEvent(time_us=time_ms * 1000, pin=13, value=value)


def test_correct_bounded_trace():
    assert evaluate_button([event(1, 0), event(551, 1), event(1151, 0)], 1500).passed


def test_rejects_bounce_and_early_or_missing_transitions():
    for trace in (
        [event(1, 0), event(200, 1), event(220, 0), event(551, 1), event(1151, 0)],
        [event(1, 0), event(501, 1), event(1101, 0)],
        [event(1, 0), event(551, 1)],
        [event(1, 0), event(551, 1), event(1151, 1)],
    ):
        assert not evaluate_button(trace, 1500).passed


def test_rejects_invalid_observations_and_short_runs():
    assert not evaluate_button([event(1, 0), event(551, 2), event(1151, 0)], 1500).passed
    assert not evaluate_button([event(1, 0), event(551, 1), event(1151, 0)], 1400).passed
    assert not evaluate_button([], 1500).passed


def test_release_scenario_checks_short_pulse_and_both_presses():
    assert evaluate_release_bounce([event(1, 0), event(450, 1), event(1050, 0)], 1500).passed
    for trace in (
        [event(1, 0), event(249, 1), event(450, 0), event(1050, 1)],
        [event(1, 0), event(450, 1), event(660, 0), event(1050, 1)],
        [event(1, 0), event(444, 1), event(1050, 0)],
        [event(1, 0), event(450, 1)],
    ):
        assert not evaluate_release_bounce(trace, 1500).passed


@pytest.mark.parametrize(("scenario", "button_scenario"), [("button", "missing"), ("blink", "release_bounce")])
def test_invalid_button_scenario_fails_before_build(tmp_path, monkeypatch, scenario, button_scenario):
    def unexpected_build(*args, **kwargs):
        pytest.fail("invalid scenario must be rejected before compilation")

    monkeypatch.setattr("simloop.harness.avr_verification.compile_sketch", unexpected_build)
    with pytest.raises(ValueError, match="button scenario"):
        verify_avr("source", scenario, tmp_path, button_scenario=button_scenario)


@pytest.mark.parametrize(
    "stimuli",
    [
        [GpioEvent(time_us=0, pin=13, value=1)],
        [GpioEvent(time_us=0, pin=2, value=2)],
        [GpioEvent(time_us=0, pin=2, value=1), GpioEvent(time_us=0, pin=2, value=0)],
        [GpioEvent(time_us=1_500_000, pin=2, value=0)],
    ],
)
def test_rejects_invalid_stimulus_before_launch(tmp_path, monkeypatch, stimuli):
    firmware = tmp_path / "firmware.hex"
    firmware.write_text("test")
    monkeypatch.setattr("simloop.harness.avr8js.shutil.which", lambda _: "/fake/deno")
    with pytest.raises(ValueError, match="Stimuli"):
        simulate_uno(firmware, duration_ms=1500, stimuli=stimuli)
