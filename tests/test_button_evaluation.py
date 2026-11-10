from simloop.harness.button_evaluation import evaluate_button
from simloop.harness.avr8js import simulate_uno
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
