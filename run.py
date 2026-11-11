#!/usr/bin/env python3
"""SimLoop CLI entry point.

Usage examples
--------------
# Run a single task with Baseline B0 in mock mode (no API keys needed)
python run.py --task case_001_led_blink --baseline b0 --mock

# Evaluate all sample tasks and print a summary table
python run.py --eval --baseline b0 --mock
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

# Make the src/ tree importable without installation
sys.path.insert(0, str(Path(__file__).parent / "src"))

import click
import yaml
from rich.console import Console
from rich.table import Table

from simloop.baselines.baseline_b0 import run_baseline_b0
from simloop.state import Platform, TaskSpec, PinMapping, ComponentSpec

console = Console()

SAMPLES_DIR = Path(__file__).parent / "data" / "embedbench_samples"
LOG_DIR = Path(__file__).parent / "logs"
SETTINGS_PATH = Path(__file__).parent / "config" / "settings.yaml"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _load_b0_settings(path: Path = SETTINGS_PATH) -> dict:
    """Read the baseline model settings; other settings.yaml sections are unused."""
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    model = raw.get("model") or {}
    b0 = (raw.get("baseline") or {}).get("b0") or {}
    settings = {
        "model": model.get("name"),
        "max_tokens": b0.get("max_tokens", model.get("max_tokens")),
        "temperature": b0.get("temperature", model.get("temperature")),
    }
    if not isinstance(settings["model"], str) or not settings["model"]:
        raise ValueError(f"{path}: model.name must be a non-empty string")
    if type(settings["max_tokens"]) is not int or settings["max_tokens"] < 1:
        raise ValueError(f"{path}: baseline.b0.max_tokens must be a positive integer")
    if not isinstance(settings["temperature"], (int, float)) or not 0 <= settings["temperature"] <= 1:
        raise ValueError(f"{path}: baseline.b0.temperature must be between 0 and 1")
    return settings


B0_SETTINGS = _load_b0_settings()


def _setup_logging(verbose: bool) -> None:
    LOG_DIR.mkdir(exist_ok=True)
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(LOG_DIR / "simloop.log", encoding="utf-8"),
        ],
    )


def _load_task(task_id: str) -> TaskSpec:
    spec_path = SAMPLES_DIR / task_id / "spec.json"
    if not spec_path.exists():
        raise FileNotFoundError(f"Task spec not found: {spec_path}")
    raw = json.loads(spec_path.read_text(encoding="utf-8"))

    pins = [PinMapping(**p) for p in raw.pop("pins", [])]
    components = [ComponentSpec(**c) for c in raw.pop("components", [])]
    platform = Platform(raw.pop("platform", "avr-atmega328p"))

    return TaskSpec(pins=pins, components=components, platform=platform, **raw)


def _print_result(state) -> None:
    run = state.latest_run
    verdict_label = "[green]PASS[/green]" if state.passed else "[red]FAIL[/red]"
    console.print(f"\n{'='*60}")
    console.print(f"Task:    {state.task_spec.task_id}")
    console.print(f"Phase:   {state.phase.value}")
    console.print(f"Verdict: {verdict_label}")
    if state.error_message:
        console.print(f"[red]Error:   {state.error_message}[/red]")

    if run:
        console.print(f"Sim:     {run.sim_status.value}  ({run.duration_ms:.1f} ms)")
        if run.build_result.status.value != "success" and run.build_result.stderr:
            console.print(f"[red]Build error: {run.build_result.stderr}[/red]")
        if run.assertions_passed:
            console.print("[green]  Passed:[/green]")
            for a in run.assertions_passed:
                console.print(f"    + {a}")
        if run.assertions_failed:
            console.print("[red]  Failed:[/red]")
            for a in run.assertions_failed:
                console.print(f"    - {a}")

    console.print(
        f"Budget:  {state.budget.llm_calls_used} LLM call(s)  |  "
        f"{state.budget.total_prompt_tokens} prompt tokens  |  "
        f"{state.budget.total_completion_tokens} completion tokens"
    )
    console.print("="*60)

    if state.current_draft:
        console.rule("Generated Firmware")
        console.print(state.current_draft.source_code)


from simloop.agents import test_intention, knowledge

# ---------------------------------------------------------------------------
# CLI commands
# ---------------------------------------------------------------------------

@click.command()
@click.option("--task", default="case_001_led_blink", show_default=True,
              help="Task ID (folder name under data/embedbench_samples/)")
@click.option("--baseline", default="b0", show_default=True,
              help="Baseline to run: b0")
@click.option("--mock", is_flag=True, default=False,
              help="Mock mode: skip real LLM and Wokwi API calls")
@click.option("--eval", "run_eval", is_flag=True, default=False,
              help="Evaluate all sample tasks and print a summary table")
@click.option("--with-intentions", is_flag=True, default=False,
              help="Generate test intentions after the baseline run (Gap 2)")
@click.option("--with-knowledge", is_flag=True, default=False,
              help="Run KnowledgeAgent to retrieve pinned SDK docs (Gap 3)")
@click.option("--model", default=B0_SETTINGS["model"], show_default=True,
              help="Anthropic model ID (default from config/settings.yaml)")
@click.option("--verbose", is_flag=True, default=False)
def main(
    task: str,
    baseline: str,
    mock: bool,
    run_eval: bool,
    with_intentions: bool,
    with_knowledge: bool,
    model: str,
    verbose: bool,
) -> None:
    _setup_logging(verbose)

    if baseline != "b0":
        console.print(f"[red]Unknown baseline: {baseline}. Only 'b0' is implemented.[/red]")
        sys.exit(1)

    if run_eval:
        _run_eval(mock=mock, model=model)
    else:
        _run_single(
            task_id=task,
            mock=mock,
            model=model,
            with_intentions=with_intentions,
            with_knowledge=with_knowledge
        )


def _run_single(
    task_id: str,
    mock: bool,
    model: str,
    with_intentions: bool = False,
    with_knowledge: bool = False
) -> None:
    console.print(f"[bold]SimLoop[/bold] — Baseline B0 — task: {task_id}  mock={mock}")
    try:
        task = _load_task(task_id)
    except FileNotFoundError as exc:
        console.print(f"[red]{exc}[/red]")
        sys.exit(1)

    state = run_baseline_b0(
        task=task, model=model, mock_mode=mock,
        max_tokens=B0_SETTINGS["max_tokens"], temperature=B0_SETTINGS["temperature"],
    )

    if with_intentions:
        state = test_intention.run(state)
        console.print(f"[cyan]TestIntentionAgent:[/cyan] Generated {len(state.test_intention.get('assertions', []))} intentions")

    if with_knowledge:
        try:
            state = knowledge.run(state)
        except ValueError as exc:
            raise click.ClickException(str(exc)) from exc
        console.print(f"[cyan]KnowledgeAgent:[/cyan] Retrieved SDK docs for {state.knowledge_context.get('sdk_version', 'unknown')}")

    _print_result(state)
    sys.exit(0 if state.passed else 1)


def _run_eval(mock: bool, model: str) -> None:
    console.print(f"[bold]SimLoop Evaluation[/bold] — Baseline B0 — mock={mock}")
    task_dirs = sorted(d for d in SAMPLES_DIR.iterdir() if d.is_dir())
    if not task_dirs:
        console.print("[yellow]No sample tasks found.[/yellow]")
        return

    table = Table(title="Baseline B0 Evaluation", show_lines=True)
    table.add_column("Task ID", style="cyan")
    table.add_column("Verdict")
    table.add_column("Sim Status")
    table.add_column("Passed Assertions")
    table.add_column("Failed Assertions")
    table.add_column("LLM Calls")

    passed_count = 0
    had_error = False
    for d in task_dirs:
        task_id = d.name
        try:
            task = _load_task(task_id)
        except Exception as exc:
            table.add_row(task_id, "[red]ERROR[/red]", str(exc), "-", "-", "-")
            had_error = True
            continue

        state = run_baseline_b0(
            task=task, model=model, mock_mode=mock,
            max_tokens=B0_SETTINGS["max_tokens"], temperature=B0_SETTINGS["temperature"],
        )
        run = state.latest_run
        if state.error_message:
            table.add_row(task_id, "[red]ERROR[/red]", state.error_message, "-", "-", "0")
            had_error = True
            continue

        verdict = "[green]PASS[/green]" if state.passed else "[red]FAIL[/red]"
        sim = run.sim_status.value if run else "n/a"
        ap = str(len(run.assertions_passed)) if run else "0"
        af = str(len(run.assertions_failed)) if run else "0"
        lc = str(state.budget.llm_calls_used)

        table.add_row(task_id, verdict, sim, ap, af, lc)
        if state.passed:
            passed_count += 1

    console.print(table)
    if had_error:
        console.print("\n[red]pass@1 not calculated: one or more tasks had errors.[/red]")
        sys.exit(1)
    console.print(f"\npass@1 = {passed_count}/{len(task_dirs)} = "
                  f"{100*passed_count/len(task_dirs):.1f}%")


if __name__ == "__main__":
    main()
