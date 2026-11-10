"""Local AVR8js execution for Arduino Uno GPIO tests."""

import json
import shutil
import subprocess
from pathlib import Path

from pydantic import BaseModel, Field

from simloop.state import GpioEvent

ROOT = Path(__file__).resolve().parents[3]
RUNNER = Path(__file__).with_name("avr8js_runner.js")


class AvrTrace(BaseModel):
    simulator: str
    duration_ms: int
    clock_hz: int
    events: list[GpioEvent]
    stimuli: list[GpioEvent] = Field(default_factory=list)


def simulate_uno(
    hex_path: Path,
    duration_ms: int = 2500,
    deno: str = "deno",
    *,
    stimuli: list[GpioEvent] | None = None,
) -> AvrTrace:
    if not 1 <= duration_ms <= 10000:
        raise ValueError("Simulation duration must be between 1 and 10000 ms")
    if not hex_path.is_file():
        raise FileNotFoundError(f"Firmware not found: {hex_path}")
    if not shutil.which(deno):
        raise FileNotFoundError(f"Deno executable not found: {deno}")
    inputs = stimuli or []
    previous_time = -1
    for event in inputs:
        if (
            event.pin != 2 or event.value not in (0, 1)
            or event.time_us < 0 or event.time_us >= duration_ms * 1000
            or event.time_us <= previous_time
        ):
            raise ValueError("Stimuli must be ordered pin 2 digital events within the simulation window")
        previous_time = event.time_us
    cmd = [
        deno, "run", "--no-prompt", "--cached-only",
        f"--allow-read={hex_path.resolve()}", "--config", str(ROOT / "deno.json"),
        str(RUNNER), str(hex_path.resolve()), str(duration_ms),
        json.dumps([event.model_dump() for event in inputs]),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120, cwd=ROOT)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("AVR simulation exceeded 120 seconds") from exc
    if proc.returncode:
        raise RuntimeError(f"AVR simulation failed: {proc.stderr.strip()}")
    try:
        trace = AvrTrace.model_validate_json(proc.stdout)
    except ValueError as exc:
        raise RuntimeError(f"Invalid simulator output: {exc}") from exc
    if trace.simulator != "avr8js" or trace.duration_ms != duration_ms or trace.clock_hz != 16000000:
        raise RuntimeError("Simulator output metadata does not match the requested run")
    if len(trace.stimuli) != len(inputs) or any(
        actual.pin != requested.pin or actual.value != requested.value
        or not requested.time_us <= actual.time_us <= requested.time_us + 1
        for requested, actual in zip(inputs, trace.stimuli)
    ):
        raise RuntimeError("Simulator did not apply the requested stimuli")
    return trace
