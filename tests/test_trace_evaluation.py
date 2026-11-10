from simloop.harness.trace_evaluation import evaluate_blink
from simloop.state import GpioEvent


def events(values, pin=13):
    return [GpioEvent(time_us=time, pin=pin, value=value) for time, value in values]


def test_valid_blink_checks_three_consecutive_dwell_times():
    trace = events([(0, 1), (500_000, 0), (1_000_000, 1), (1_500_000, 0)])
    result = evaluate_blink(trace, pin=13, dwell_ms=500, tolerance_ms=50)
    assert result.passed
    assert result.transitions_checked == 3


def test_wrong_timing_is_rejected():
    trace = events([(0, 1), (250_000, 0), (500_000, 1), (750_000, 0)])
    result = evaluate_blink(trace, pin=13, dwell_ms=500, tolerance_ms=50)
    assert not result.passed
    assert "dwell" in result.reason


def test_tolerance_is_inclusive_and_all_intervals_are_checked():
    valid = events([(0, 1), (450_000, 0), (1_000_000, 1), (1_500_000, 0)])
    assert evaluate_blink(valid, pin=13, dwell_ms=500, tolerance_ms=50).passed
    valid.append(GpioEvent(time_us=1_900_000, pin=13, value=1))
    result = evaluate_blink(valid, pin=13, dwell_ms=500, tolerance_ms=50)
    assert not result.passed
    assert result.transitions_checked == 4


def test_one_transition_does_not_prove_blinking():
    result = evaluate_blink(events([(0, 1), (500_000, 0)]), pin=13, dwell_ms=500)
    assert not result.passed
    assert "insufficient" in result.reason


def test_unrelated_pin_and_unchanged_values_do_not_create_transitions():
    trace = events([(0, 1), (100_000, 1), (500_000, 0)])
    trace += events([(0, 0), (500_000, 1), (1_000_000, 0)], pin=2)
    result = evaluate_blink(trace, pin=13, dwell_ms=500)
    assert not result.passed
    assert "insufficient" in result.reason


def test_out_of_order_or_invalid_values_are_rejected():
    for trace in (
        events([(0, 1), (500_000, 0), (400_000, 1), (1_500_000, 0)]),
        events([(0, 1), (500_000, 2), (1_000_000, 1), (1_500_000, 0)]),
    ):
        assert not evaluate_blink(trace, pin=13, dwell_ms=500).passed


def test_invalid_parameters_raise():
    import pytest

    with pytest.raises(ValueError):
        evaluate_blink([], pin=13, dwell_ms=0)
    with pytest.raises(ValueError):
        evaluate_blink([], pin=13, dwell_ms=500, tolerance_ms=-1)
