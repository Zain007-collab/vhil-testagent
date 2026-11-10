#!/usr/bin/env python3
"""Replay user-supplied drafts through real local AVR verification."""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

import click

from simloop.pipeline import FileCandidates, run_replay


@click.command()
@click.option("--scenario", type=click.Choice(["blink", "button"]), required=True)
@click.option("--candidate", type=click.Path(exists=True, dir_okay=False, path_type=Path), multiple=True, required=True)
@click.option("--output-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), required=True)
@click.option("--max-attempts", type=click.IntRange(min=1), default=3, show_default=True)
@click.option("--deno", default="deno", show_default=True)
def main(scenario: str, candidate: tuple[Path, ...], output_dir: Path, max_attempts: int, deno: str) -> None:
    """Verify candidate files in order; this does not generate or repair code."""
    try:
        run_dir = Path(tempfile.mkdtemp(prefix="avr-replay-", dir=output_dir)).resolve()
        report = run_replay(scenario, FileCandidates(list(candidate)), run_dir, max_attempts=max_attempts, deno=deno)
    except (OSError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(json.dumps({"status": report["status"], "attempts": len(report["attempts"]), "trajectory": str(run_dir / "trajectory.json")}, indent=2))
    if report["status"] != "bounded_pass":
        if report.get("error"):
            click.echo(f"Error: {report['error']}", err=True)
        raise click.exceptions.Exit(1)


if __name__ == "__main__":
    main()
