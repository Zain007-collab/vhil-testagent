"""Evaluation of observed GPIO traces, independent of any simulator."""

from dataclasses import dataclass
from itertools import pairwise

from simloop.state import GpioEvent


@dataclass(frozen=True)
class BlinkEvaluation:
    passed: bool
    reason: str
    transitions_checked: int


def evaluate_blink(
    trace: list[GpioEvent],
    *,
    pin: int,
    dwell_ms: int,
    tolerance_ms: int = 0,
    min_intervals: int = 3,
) -> BlinkEvaluation:
    """Check observed transitions on one pin; no claim is made beyond the trace."""
    if dwell_ms <= 0 or tolerance_ms < 0 or min_intervals < 1:
        raise ValueError("dwell_ms and min_intervals must be positive; tolerance_ms must be nonnegative")

    observations = [event for event in trace if event.pin == pin]
    transitions: list[GpioEvent] = []
    previous_time = -1
    for event in observations:
        if event.time_us < 0 or event.time_us < previous_time or event.value not in (0, 1):
            return BlinkEvaluation(False, "invalid or out-of-order pin observation", 0)
        previous_time = event.time_us
        if not transitions or event.value != transitions[-1].value:
            if transitions and event.time_us == transitions[-1].time_us:
                return BlinkEvaluation(False, "multiple transitions at the same time", 0)
            transitions.append(event)

    intervals = [current.time_us - previous.time_us for previous, current in pairwise(transitions)]
    if len(intervals) < min_intervals:
        return BlinkEvaluation(False, "insufficient observed transitions", len(intervals))

    lower = max(0, dwell_ms - tolerance_ms) * 1000
    upper = (dwell_ms + tolerance_ms) * 1000
    for index, interval in enumerate(intervals, 1):
        if not lower <= interval <= upper:
            return BlinkEvaluation(False, f"dwell interval {index} outside tolerance: {interval} us", index)
    return BlinkEvaluation(True, "observed dwell intervals within tolerance", len(intervals))
