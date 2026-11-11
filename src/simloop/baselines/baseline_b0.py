"""Baseline B0: single-shot LLM greedy firmware generation.

Reproduces the EmbedAgent prompt-and-eval flow:
  1. Build a structured prompt from TaskSpec.
  2. Call the LLM once (temperature=0, greedy).
  3. Compile the response with the harness.
  4. Run simulation.
  5. Log and return pass@1 verdict.

This is the control baseline against which multi-agent SimLoop improvements
will be measured in subsequent deliverables.
"""

from __future__ import annotations

import json
import logging
import os
import re
from pathlib import Path

from simloop.harness.compiler import compile_sketch
from simloop.harness.wokwi_runner import run_simulation
from simloop.state import (
    AgentPhase,
    AgentState,
    BuildStatus,
    CodeDraft,
    Platform,
    RunResult,
    Schematic,
    SimStatus,
    TaskSpec,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Prompt template
# ---------------------------------------------------------------------------

_SYSTEM_PROMPT = """\
You are an expert embedded systems engineer. Generate correct, minimal Arduino C++ firmware.
Return ONLY the raw C++ source code — no markdown fences, no explanation, no comments beyond
what is functionally necessary. The code must include void setup() and void loop().\
"""

_USER_TEMPLATE = """\
Generate Arduino firmware for the following hardware task.

## Task: {title}
{description}

## Platform
- MCU: {platform}
- Clock: {clock_hz} Hz

## Pin Mapping
{pin_table}

## Behavioural Requirements
{requirements}

Output only the complete .ino source code.\
"""


def _build_prompt(task: TaskSpec) -> str:
    pin_lines = "\n".join(
        f"- Pin {p.pin}: {p.label} ({p.direction}{'  active-low' if p.active_low else ''})"
        for p in task.pins
    )
    req_lines = "\n".join(f"- {r}" for r in task.behavioral_requirements)
    return _USER_TEMPLATE.format(
        title=task.title,
        description=task.description,
        platform=task.platform.value,
        clock_hz=f"{task.clock_hz:,}",
        pin_table=pin_lines or "No pins defined",
        requirements=req_lines or "No explicit requirements",
    )


# ---------------------------------------------------------------------------
# LLM call
# ---------------------------------------------------------------------------

def _call_llm(
    prompt: str,
    model: str,
    max_tokens: int,
    api_key: str,
    temperature: float = 0.0,
) -> tuple[str, int, int]:
    """Call Anthropic API and return (source_code, prompt_tokens, completion_tokens)."""
    try:
        import anthropic
    except ImportError as exc:
        raise RuntimeError(
            "anthropic package not installed. Run: pip install anthropic"
        ) from exc

    client = anthropic.Anthropic(api_key=api_key)
    message = client.messages.create(
        model=model,
        max_tokens=max_tokens,
        temperature=temperature,
        system=_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": prompt}],
    )
    raw = message.content[0].text
    source = _strip_fences(raw)
    return source, message.usage.input_tokens, message.usage.output_tokens


def _strip_fences(text: str) -> str:
    """Remove markdown code fences if the model added them despite instructions."""
    text = text.strip()
    fenced = re.fullmatch(r"```(?:cpp|arduino|c\+\+)?\n(.*?)```", text, re.DOTALL)
    if fenced:
        return fenced.group(1).strip()
    return text


# ---------------------------------------------------------------------------
# Mock LLM (for --mock mode without API key)
# ---------------------------------------------------------------------------

def _mock_llm(prompt: str, task: TaskSpec) -> tuple[str, int, int]:
    """Return a syntactically valid template sketch without calling any API."""
    pins_setup = "\n".join(
        f"    pinMode({p.pin}, {'INPUT_PULLUP' if p.direction == 'input' else 'OUTPUT'});"
        for p in task.pins
    )
    output_pins = [p for p in task.pins if p.direction == "output"]
    loop_body = ""
    if output_pins:
        pin = output_pins[0].pin
        loop_body = (
            f"    digitalWrite({pin}, HIGH);\n"
            f"    delay(500);\n"
            f"    digitalWrite({pin}, LOW);\n"
            f"    delay(500);"
        )
    else:
        loop_body = "    delay(100);"

    source = (
        f"void setup() {{\n{pins_setup}\n}}\n\n"
        f"void loop() {{\n{loop_body}\n}}"
    )
    fake_prompt_tokens = len(prompt.split())
    fake_completion_tokens = len(source.split())
    return source, fake_prompt_tokens, fake_completion_tokens


# ---------------------------------------------------------------------------
# Default schematic builder
# ---------------------------------------------------------------------------

def _default_schematic(task: TaskSpec) -> Schematic:
    parts = [{"id": c.id, "type": c.type, **c.properties} for c in task.components]
    connections = [
        [f"{c.id}:{k}", v]
        for c in task.components
        for k, v in c.connections.items()
    ]
    return Schematic(parts=parts, connections=connections)


# ---------------------------------------------------------------------------
# Public runner
# ---------------------------------------------------------------------------

def run_baseline_b0(
    task: TaskSpec,
    model: str = "claude-sonnet-4-6",
    max_tokens: int = 2048,
    temperature: float = 0.0,
    mock_mode: bool = False,
    api_key: str = "",
    wokwi_api_key: str = "",
    wokwi_timeout: int = 60,
) -> AgentState:
    """Execute Baseline B0 end-to-end and return the final AgentState.

    Parameters
    ----------
    task:
        Hardware specification for the task.
    model:
        Anthropic model identifier.
    max_tokens:
        Token budget for the generation call.
    temperature:
        Sampling temperature for the generation call (0.0 = greedy).
    mock_mode:
        If True, skip real LLM and Wokwi API calls.
    api_key:
        Anthropic API key (falls back to ANTHROPIC_API_KEY env var).
    wokwi_api_key:
        Wokwi API key (falls back to WOKWI_API_KEY env var).
    wokwi_timeout:
        Simulation timeout in seconds.
    """
    api_key = api_key or os.environ.get("ANTHROPIC_API_KEY", "")
    wokwi_api_key = wokwi_api_key or os.environ.get("WOKWI_API_KEY", "")

    state = AgentState(task_spec=task)
    if not mock_mode:
        missing_keys = [
            name for name, value in (
                ("ANTHROPIC_API_KEY", api_key),
                ("WOKWI_API_KEY", wokwi_api_key),
            ) if not value
        ]
        if missing_keys:
            state.error_message = f"Live mode requires: {', '.join(missing_keys)}."
        else:
            state.error_message = (
                "Live execution is not yet implemented: the simulator integration "
                "is not verified. Use --mock for offline smoke tests."
            )
        state.phase = AgentPhase.FAILED
        logger.error("[B0] %s", state.error_message)
        return state

    state.phase = AgentPhase.GENERATE

    # 1. Prompt construction
    prompt = _build_prompt(task)
    logger.info("[B0] Generating firmware for task: %s", task.task_id)

    # 2. LLM call (or mock)
    try:
        if mock_mode:
            source, pt, ct = _mock_llm(prompt, task)
            logger.info("[B0] Mock LLM used (mock_mode=%s, api_key_set=%s)", mock_mode, bool(api_key))
        else:
            source, pt, ct = _call_llm(prompt, model, max_tokens, api_key, temperature)
            logger.info("[B0] LLM call succeeded (%d prompt tokens, %d completion tokens)", pt, ct)
    except Exception as exc:
        logger.error("[B0] LLM call failed: %s", exc)
        state.phase = AgentPhase.FAILED
        state.error_message = str(exc)
        return state

    state.budget.charge_llm(pt, ct)
    draft = CodeDraft(source_code=source, prompt_tokens=pt, completion_tokens=ct)
    state.record_draft(draft)
    logger.info("[B0] Draft generated (%d chars)", len(source))

    # 3. Compile
    state.phase = AgentPhase.COMPILE
    build_result = compile_sketch(source, task.platform, mock_mode=mock_mode)
    logger.info("[B0] Build status: %s", build_result.status.value)
    if build_result.status != BuildStatus.SUCCESS:
        logger.warning("[B0] Compile errors:\n%s", build_result.stderr)

    # 4. Simulate
    state.phase = AgentPhase.SIMULATE
    schematic = _default_schematic(task)
    state.schematic = schematic

    run_result = run_simulation(
        task_spec=task,
        build_result=build_result,
        schematic=schematic,
        source_code=source,
        mock_mode=mock_mode,
        api_key=wokwi_api_key,
        timeout_seconds=wokwi_timeout,
    )
    state.record_run(run_result)
    logger.info("[B0] Simulation: %s | verdict: %s", run_result.sim_status.value, run_result.verdict)

    # 5. Finalise
    state.phase = AgentPhase.DONE if run_result.verdict else AgentPhase.FAILED
    return state
