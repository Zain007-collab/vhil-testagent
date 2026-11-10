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

RELEASE_BOUNCE_STIMULI = [
    GpioEvent(time_us=time_ms * 1000, pin=2, value=value)
    for time_ms, value in [
        (0, 1), (200, 0), (249, 1), (400, 0), (600, 1),
        (610, 0), (680, 1), (1000, 0), (1200, 1),
    ]
]


@dataclass(frozen=True)
class ButtonEvaluation:
    passed: bool
    reason: str
    transitions_checked: int


def evaluate_button(trace: list[GpioEvent], duration_ms: int) -> ButtonEvaluation:
    """Check two confirmed presses and short pre-press bounce pulses."""
    return _evaluate(trace, duration_ms, (500, 1100), "two presses toggled once each; short pulses did not toggle")


def evaluate_release_bounce(trace: list[GpioEvent], duration_ms: int) -> ButtonEvaluation:
    """Check one 49 ms pulse and a release that is not stable before bouncing low."""
    return _evaluate(
        trace, duration_ms, (400, 1000),
        "49 ms pulse ignored and release bounce did not cause an extra toggle",
    )


def _evaluate(
    trace: list[GpioEvent], duration_ms: int, press_times_ms: tuple[int, int], success: str,
) -> ButtonEvaluation:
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
    for event, start_ms, expected in zip(transitions, press_times_ms, (1, 0)):
        if event.value != expected or not (start_ms + 45) * 1000 <= event.time_us <= (start_ms + 120) * 1000:
            return ButtonEvaluation(False, "LED transition has wrong value or debounce timing", len(transitions))
    return ButtonEvaluation(True, success, 2)
