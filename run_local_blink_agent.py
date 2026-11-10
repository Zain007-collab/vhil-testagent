#!/usr/bin/env python3
"""Run a local model with bounded AVR sample verification."""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

import click

from simloop.agents.local_blink import LocalBlinkProvider
from simloop.pipeline import run_replay
from simloop.state import TaskSpec

ROOT = Path(__file__).resolve().parent
SPECS = {
    "blink": ROOT / "data/embedbench_samples/case_001_led_blink/spec.json",
    "button": ROOT / "data/embedbench_samples/case_002_button_debounce/spec.json",
}


@click.command()
@click.option("--output-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), required=True)
@click.option("--deno", default="deno", show_default=True)
@click.option("--max-attempts", type=click.IntRange(min=1, max=5), default=3, show_default=True)
@click.option("--with-knowledge", is_flag=True)
@click.option("--with-intention", is_flag=True)
@click.option("--initial-sketch", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--scenario", type=click.Choice(["blink", "button"]), default="blink", show_default=True)
def main(
    output_dir: Path, deno: str, max_attempts: int, with_knowledge: bool,
    with_intention: bool, initial_sketch: Path | None, scenario: str,
) -> None:
    """Generate and repair an included AVR sample using a localhost model."""
    try:
        task = TaskSpec.model_validate_json(SPECS[scenario].read_text(encoding="utf-8"))
        source = initial_sketch.read_text(encoding="utf-8") if initial_sketch else None
        provider = LocalBlinkProvider(
            task, with_knowledge=with_knowledge, with_intention=with_intention,
            initial_source=source, scenario=scenario,
        )
        run_dir = Path(tempfile.mkdtemp(prefix=f"local-{scenario}-agent-", dir=output_dir)).resolve()
        report = run_replay(
            scenario, provider, run_dir, max_attempts=max_attempts, deno=deno,
            kind=f"local_{scenario}_model_agent", provider_name="ollama_qwen2_5_coder_3b",
            scope=f"included {scenario} task; bounded AVR checks; retries recognized compiler diagnostics",
            candidate_metadata=provider.candidate_metadata,
            retry_source_compile_errors=True,
            button_scenario="both" if scenario == "button" else "basic",
        )
    except (OSError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(json.dumps({
        "status": report["status"], "attempts": len(report["attempts"]),
        "trajectory": str(run_dir / "trajectory.json"),
    }, indent=2))
    if report["status"] != "bounded_pass":
        if report.get("error"):
            click.echo(f"Error: {report['error']}", err=True)
        raise click.exceptions.Exit(1)


if __name__ == "__main__":
    main()
