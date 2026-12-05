#!/usr/bin/env python3
"""Repair case 7 with local-model feedback from bounded Mega simulation."""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))
import click

from simloop.experiments.embedbench_case7_agent import run_case7_repair
from simloop.experiments.embedbench_development import load_first_twenty


@click.command()
@click.option("--dataset", type=click.Path(exists=True, dir_okay=False, path_type=Path), required=True)
@click.option("--output-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), required=True)
@click.option("--initial-sketch", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--max-attempts", type=click.IntRange(1, 5), default=3, show_default=True)
@click.option("--deno", default="deno", show_default=True)
def main(dataset: Path, output_dir: Path, initial_sketch: Path | None, max_attempts: int, deno: str) -> None:
    try:
        case = next(case for case in load_first_twenty(dataset.read_bytes()) if case.case_id == 7)
        source = initial_sketch.read_text(encoding="utf-8") if initial_sketch else None
        run_dir = Path(tempfile.mkdtemp(prefix="embedbench-case7-agent-", dir=output_dir)).resolve()
        report = run_case7_repair(case, run_dir, initial_source=source, max_attempts=max_attempts, deno=deno)
    except (OSError, ValueError, StopIteration) as exc:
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
