"""A bounded button-debounce scenario for the Uno sample."""

from dataclasses import dataclass

from simloop.state import GpioEvent

BUTTON_STIMULI = [
    GpioEvent(time_us=time_ms * 1000, pin=2, value=value)
    for time_ms, value in [
        (0, 1), (200, 0), (220, 1), (240, 0), (260, 1),
        (500, 0), (700, 1), (1100, 0), (1300, 1),
    ]
]
DURATION_MS = 1500


@dataclass(frozen=True)
class ButtonEvaluation:
    passed: bool
    reason: str
    transitions_checked: int


def evaluate_button(trace: list[GpioEvent], duration_ms: int) -> ButtonEvaluation:
    """Check two confirmed presses and short pre-press bounce pulses."""
    if duration_ms < DURATION_MS:
        return ButtonEvaluation(False, "simulation window is too short", 0)
    output = [event for event in trace if event.pin == 13]
    previous = -1
    for event in output:
        if event.time_us < previous or not 0 <= event.time_us < duration_ms * 1000 or event.value not in (0, 1):
            return ButtonEvaluation(False, "invalid LED observation", 0)
        previous = event.time_us
    initial = [event for event in output if event.time_us < 100_000]
    if not initial or initial[-1].value != 0:
        return ButtonEvaluation(False, "LED initial LOW state not observed", 0)
    transitions = [event for event in output if event.time_us >= 100_000]
    if len(transitions) != 2:
        return ButtonEvaluation(False, f"expected two LED transitions, observed {len(transitions)}", len(transitions))
    for event, start_ms, expected in zip(transitions, (500, 1100), (1, 0)):
        if event.value != expected or not (start_ms + 45) * 1000 <= event.time_us <= (start_ms + 120) * 1000:
            return ButtonEvaluation(False, "LED transition has wrong value or debounce timing", len(transitions))
    return ButtonEvaluation(True, "two presses toggled once each; short pulses did not toggle", 2)
