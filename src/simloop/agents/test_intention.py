"""Test Intention Agent — Muhammad Asif (23I-0648).

Section B.8 & Gap 2: Derives structured, testable intentions from task requirements
before code generation. Translates natural language requirements into deterministic
stimulus sequences, component state expectations, and dwell-time assertions.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any
from pydantic import BaseModel, Field

from simloop.state import AgentState, TaskSpec

logger = logging.getLogger(__name__)

@dataclass(frozen=True)
class BlinkCheckIntention:
    """Explicit parameters for the bounded Uno pin 13 blink check."""

    dwell_ms: int = 500
    tolerance_ms: int = 50
    pin: int = 13
    startup_exclusion_ms: int = 100
    duration_ms: int = 2500
    min_intervals: int = 3

    def __post_init__(self) -> None:
        if self.pin != 13:
            raise ValueError("The local blink simulator observes only pin 13")
        if self.dwell_ms <= 0 or self.tolerance_ms < 0:
            raise ValueError("Blink dwell must be positive and tolerance nonnegative")
        if self.duration_ms != 2500 or self.startup_exclusion_ms != 100 or self.min_intervals != 3:
            raise ValueError("Only the fixed 2.5 s blink observation scenario is supported")


class StimulusEvent(BaseModel):
    """A simulated hardware stimulus applied during Wokwi execution."""
    time_ms: int
    target_component: str
    action: str              # e.g., "press", "release", "set_analog", "wait"
    value: int | float | str = 0
    duration_ms: int = 0


class ExpectedState(BaseModel):
    """Expected component state at a given observation checkpoint."""
    time_ms: int
    target_component: str
    property_name: str       # e.g., "state", "color", "value", "pin_level"
    expected_value: Any
    tolerance_ms: int = 50   # timing tolerance window
    dwell_time_ms: int = 2000 # 2s hold rule per EmbedBench specification


class TestIntentionPlan(BaseModel):
    """Complete structured intention plan generated for a task."""
    task_id: str
    stimuli: list[StimulusEvent] = Field(default_factory=list)
    expectations: list[ExpectedState] = Field(default_factory=list)
    assertions: list[str] = Field(default_factory=list)
    generated_by: str = "TestIntentionAgent-v1.0"


def generate_intentions_from_spec(spec: TaskSpec) -> TestIntentionPlan:
    """Derive deterministic test intentions from a TaskSpec."""
    plan = TestIntentionPlan(task_id=spec.task_id)

    # 1. Inspect components and build initial stimulus/expectation chains
    has_button = any(c.type == "button" for c in spec.components)
    has_led = any(c.type in ("led", "rgb-led") for c in spec.components)
    has_7seg = any(c.type in ("7segment", "seven-segment") for c in spec.components)

    curr_time = 500  # allow 500ms initial MCU boot settle time

    # Base boot assertion
    plan.assertions.append(f"MCU boots on {spec.platform.value} within 500ms")

    if has_button and has_led:
        btn = next(c for c in spec.components if c.type == "button")
        led = next(c for c in spec.components if c.type in ("led", "rgb-led"))

        # Initial steady state: LED OFF before button press
        plan.expectations.append(
            ExpectedState(
                time_ms=curr_time,
                target_component=led.id,
                property_name="state",
                expected_value=0,
                dwell_time_ms=1000
            )
        )
        plan.assertions.append(f"{led.id} initial state is LOW (0)")

        # Stimulus 1: Press button (with debounce dwell)
        curr_time += 1000
        plan.stimuli.append(
            StimulusEvent(
                time_ms=curr_time,
                target_component=btn.id,
                action="press",
                value=1,
                duration_ms=150
            )
        )
        curr_time += 200
        plan.expectations.append(
            ExpectedState(
                time_ms=curr_time,
                target_component=led.id,
                property_name="state",
                expected_value=1,
                dwell_time_ms=2000
            )
        )
        plan.assertions.append(f"{led.id} toggles to HIGH (1) upon {btn.id} press with debounce filter")

        # Stimulus 2: Second press (toggle back off)
        curr_time += 2200
        plan.stimuli.append(
            StimulusEvent(
                time_ms=curr_time,
                target_component=btn.id,
                action="press",
                value=1,
                duration_ms=150
            )
        )
        curr_time += 200
        plan.expectations.append(
            ExpectedState(
                time_ms=curr_time,
                target_component=led.id,
                property_name="state",
                expected_value=0,
                dwell_time_ms=2000
            )
        )
        plan.assertions.append(f"{led.id} toggles to LOW (0) upon subsequent {btn.id} press")

    elif has_led:
        led = next(c for c in spec.components if c.type in ("led", "rgb-led"))
        plan.assertions.append(
            f"No executable LED behavior inferred for {led.id}; requirements need explicit validation"
        )
        for idx, req in enumerate(spec.behavioral_requirements):
            plan.assertions.append(f"Req #{idx + 1}: {req}")

    elif has_7seg:
        disp = next(c for c in spec.components if c.type in ("7segment", "seven-segment"))
        for digit in [0, 1, 2]:
            plan.expectations.append(
                ExpectedState(
                    time_ms=curr_time,
                    target_component=disp.id,
                    property_name="value",
                    expected_value=digit,
                    dwell_time_ms=1000
                )
            )
            curr_time += 1000
            plan.assertions.append(f"{disp.id} sequentially displays digit {digit}")

    else:
        # Fallback generic requirement assertions
        for idx, req in enumerate(spec.behavioral_requirements):
            plan.assertions.append(f"Req #{idx + 1}: {req}")
            plan.expectations.append(
                ExpectedState(
                    time_ms=curr_time,
                    target_component="system",
                    property_name="status",
                    expected_value="active",
                    dwell_time_ms=spec.time_budget_ms
                )
            )

    return plan


def run(state: AgentState) -> AgentState:
    """Populate state.test_intention from state.task_spec.

    Inputs:  state.task_spec (behavioral requirements, components, pinout)
    Outputs: state.test_intention (serialized TestIntentionPlan)
    """
    logger.info("TestIntentionAgent: Generating structured intentions for %s", state.task_spec.task_id)
    plan = generate_intentions_from_spec(state.task_spec)
    state.test_intention = plan.model_dump()
    state.touch()
    return state
