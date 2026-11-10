#!/usr/bin/env python3
"""Run an exploratory local blink mutation experiment."""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

import click

from simloop.experiments.blink_mutations import run_blink_mutations


@click.command()
@click.option("--sketch", type=click.Path(exists=True, dir_okay=False, path_type=Path), required=True)
@click.option("--output-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), required=True)
@click.option("--deno", default="deno", show_default=True)
def main(sketch: Path, output_dir: Path, deno: str) -> None:
    """Run a development-only reference and mutation check."""
    try:
        source = sketch.read_text(encoding="utf-8")
        run_dir = Path(tempfile.mkdtemp(prefix="blink-mutations-", dir=output_dir)).resolve()
        report = run_blink_mutations(source, run_dir, deno)
    except (OSError, RuntimeError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(json.dumps({
        "status": report["status"],
        "summary": report["summary"],
        "report": str(run_dir / "report.json"),
    }, indent=2))
    if report["status"] != "completed":
        click.echo("Reference or verification error; inspect the saved report.", err=True)
        raise click.exceptions.Exit(1)


if __name__ == "__main__":
    main()
