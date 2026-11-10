#!/usr/bin/env python3
"""Locally verify and conservatively repair literal-delay blink firmware."""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

import click

from simloop.agents.blink_repair import BlinkDelayRepair
from simloop.pipeline import run_replay


@click.command()
@click.option("--sketch", type=click.Path(exists=True, dir_okay=False, path_type=Path), required=True)
@click.option("--output-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), required=True)
@click.option("--deno", default="deno", show_default=True)
def main(sketch: Path, output_dir: Path, deno: str) -> None:
    """Verify a sketch, then optionally repair two identical literal delays."""
    try:
        run_dir = Path(tempfile.mkdtemp(prefix="avr-repair-", dir=output_dir)).resolve()
        report = run_replay(
            "blink", BlinkDelayRepair(sketch), run_dir, max_attempts=2, deno=deno,
            kind="local_automatic_blink_repair",
            provider_name="local_literal_delay_repair",
            scope="bounded AVR blink check; deterministic literal-delay repair, not LLM generation",
            candidate_actions={
                1: "Verify the supplied sketch unchanged",
                2: "Replace both identical standalone literal delay arguments with 500 ms",
            },
        )
    except (OSError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(json.dumps({
        "status": report["status"],
        "attempts": len(report["attempts"]),
        "trajectory": str(run_dir / "trajectory.json"),
    }, indent=2))
    if report["status"] != "bounded_pass":
        if report.get("error"):
            click.echo(f"Error: {report['error']}", err=True)
        raise click.exceptions.Exit(1)


if __name__ == "__main__":
    main()
