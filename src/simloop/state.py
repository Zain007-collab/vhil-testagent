"""Typed state contracts for SimLoop agents — Section B.8 of Phase 1 proposal."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field, field_validator


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class Platform(str, Enum):
    AVR_ATMEGA328P = "avr-atmega328p"
    ARM_CORTEX_M4 = "arm-cortex-m4"
    ESP32 = "esp32"
    RP2040 = "rp2040"


class BuildStatus(str, Enum):
    PENDING = "pending"
    SUCCESS = "success"
    COMPILE_ERROR = "compile_error"
    LINK_ERROR = "link_error"
    TIMEOUT = "timeout"


class SimStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    PASS = "pass"
    FAIL = "fail"
    TIMEOUT = "timeout"
    ERROR = "error"


class AgentPhase(str, Enum):
    INIT = "init"
    GENERATE = "generate"
    COMPILE = "compile"
    SIMULATE = "simulate"
    REPAIR = "repair"
    DONE = "done"
    FAILED = "failed"


# ---------------------------------------------------------------------------
# Hardware / task specification
# ---------------------------------------------------------------------------

class PinMapping(BaseModel):
    pin: int
    label: str
    direction: str = Field(..., pattern=r"^(input|output|analog_in|analog_out|pwm)$")
    active_low: bool = False


class ComponentSpec(BaseModel):
    id: str
    type: str                        # e.g. "led", "button", "lcd", "servo"
    connections: dict[str, Any] = Field(default_factory=dict)
    properties: dict[str, Any] = Field(default_factory=dict)


class TaskSpec(BaseModel):
    """Immutable hardware + behavioural specification for one EmbedBench task."""

    task_id: str
    title: str
    description: str
    platform: Platform = Platform.AVR_ATMEGA328P
    clock_hz: int = 16_000_000
    pins: list[PinMapping] = Field(default_factory=list)
    components: list[ComponentSpec] = Field(default_factory=list)
    behavioral_requirements: list[str] = Field(default_factory=list)
    time_budget_ms: int = 5000       # Max simulation window to verify behaviour
    golden_sketch_path: str | None = None

    @field_validator("clock_hz")
    @classmethod
    def clock_positive(cls, v: int) -> int:
        if v <= 0:
            raise ValueError("clock_hz must be positive")
        return v


# ---------------------------------------------------------------------------
# Schematic (auto-generated or hand-authored diagram.json for Wokwi)
# ---------------------------------------------------------------------------

class Schematic(BaseModel):
    """Wokwi-compatible schematic descriptor."""

    version: int = 1
    author: str = "simloop"
    editor: str = "wokwi"
    parts: list[dict[str, Any]] = Field(default_factory=list)
    connections: list[list[str]] = Field(default_factory=list)
    raw_json: str | None = None      # Serialised diagram.json blob


# ---------------------------------------------------------------------------
# Code artefacts
# ---------------------------------------------------------------------------

class CodeDraft(BaseModel):
    """One LLM-generated firmware candidate."""

    draft_id: str = Field(default_factory=lambda: str(uuid4())[:8])
    iteration: int = 0
    source_code: str
    language: str = "arduino_cpp"
    prompt_tokens: int = 0
    completion_tokens: int = 0
    generated_at: datetime = Field(default_factory=_utc_now)


# ---------------------------------------------------------------------------
# Build & simulation results
# ---------------------------------------------------------------------------

class BuildResult(BaseModel):
    status: BuildStatus = BuildStatus.PENDING
    hex_path: str | None = None
    elf_path: str | None = None
    stdout: str = ""
    stderr: str = ""
    duration_ms: float = 0.0


class GpioEvent(BaseModel):
    time_us: int
    pin: int
    value: int                       # 0 / 1 for digital, raw ADC for analog


class RunResult(BaseModel):
    """Outcome of one Wokwi simulation run."""

    run_id: str = Field(default_factory=lambda: str(uuid4())[:8])
    sim_status: SimStatus = SimStatus.PENDING
    build_result: BuildResult = Field(default_factory=BuildResult)
    gpio_trace: list[GpioEvent] = Field(default_factory=list)
    serial_output: str = ""
    assertions_passed: list[str] = Field(default_factory=list)
    assertions_failed: list[str] = Field(default_factory=list)
    duration_ms: float = 0.0
    verdict: bool = False            # True = pass@1 for this run


# ---------------------------------------------------------------------------
# Repair history
# ---------------------------------------------------------------------------

class RepairEntry(BaseModel):
    round_number: int
    error_summary: str
    repair_prompt_tokens: int = 0
    repair_completion_tokens: int = 0
    outcome: SimStatus = SimStatus.PENDING


class RepairHistory(BaseModel):
    entries: list[RepairEntry] = Field(default_factory=list)
    total_rounds: int = 0

    def add(self, entry: RepairEntry) -> None:
        self.entries.append(entry)
        self.total_rounds = len(self.entries)


# ---------------------------------------------------------------------------
# Budget tracker
# ---------------------------------------------------------------------------

class BudgetTracker(BaseModel):
    max_llm_calls: int = 10
    max_repair_rounds: int = 3
    timeout_seconds: int = 120

    llm_calls_used: int = 0
    repair_rounds_used: int = 0
    total_prompt_tokens: int = 0
    total_completion_tokens: int = 0
    started_at: datetime = Field(default_factory=_utc_now)

    def charge_llm(self, prompt_tokens: int, completion_tokens: int) -> None:
        self.llm_calls_used += 1
        self.total_prompt_tokens += prompt_tokens
        self.total_completion_tokens += completion_tokens

    @property
    def llm_budget_exceeded(self) -> bool:
        return self.llm_calls_used >= self.max_llm_calls

    @property
    def repair_budget_exceeded(self) -> bool:
        return self.repair_rounds_used >= self.max_repair_rounds


# ---------------------------------------------------------------------------
# Top-level agent state (mutable, passed between nodes)
# ---------------------------------------------------------------------------

class AgentState(BaseModel):
    """Central mutable state envelope passed through the multi-agent graph.

    Immutable fields are set once at init; mutable fields are updated in-place
    as the agent pipeline progresses.
    """

    # Identification
    session_id: str = Field(default_factory=lambda: str(uuid4()))
    task_spec: TaskSpec

    # Pipeline phase
    phase: AgentPhase = AgentPhase.INIT

    # Artefacts produced during the run
    schematic: Schematic | None = None
    code_drafts: list[CodeDraft] = Field(default_factory=list)
    current_draft: CodeDraft | None = None
    run_results: list[RunResult] = Field(default_factory=list)
    latest_run: RunResult | None = None

    # Repair
    repair_history: RepairHistory = Field(default_factory=RepairHistory)

    # Budget
    budget: BudgetTracker = Field(default_factory=BudgetTracker)

    # Metadata / diagnostics
    error_message: str | None = None
    created_at: datetime = Field(default_factory=_utc_now)
    updated_at: datetime = Field(default_factory=_utc_now)

    # Stubs for Asif's agents (populated when those nodes run)
    test_intention: dict[str, Any] = Field(default_factory=dict)
    knowledge_context: dict[str, Any] = Field(default_factory=dict)

    def touch(self) -> None:
        self.updated_at = _utc_now()

    def record_draft(self, draft: CodeDraft) -> None:
        self.code_drafts.append(draft)
        self.current_draft = draft
        self.touch()

    def record_run(self, result: RunResult) -> None:
        self.run_results.append(result)
        self.latest_run = result
        self.touch()

    @property
    def passed(self) -> bool:
        return self.latest_run is not None and self.latest_run.verdict
