#!/usr/bin/env python3
"""Run the two-sample local agent development matrix."""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))
import click

from simloop.experiments.local_matrix import run_matrix


@click.command()
@click.option("--output-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), required=True)
@click.option("--deno", default="deno", show_default=True)
@click.option("--repeats", type=click.IntRange(min=1, max=20), default=3, show_default=True)
def main(output_dir: Path, deno: str, repeats: int) -> None:
    """Run a development comparison, not a held-out benchmark."""
    try:
        run_dir = Path(tempfile.mkdtemp(prefix="local-matrix-", dir=output_dir)).resolve()
        report = run_matrix(run_dir, repeats=repeats, deno=deno)
    except (OSError, RuntimeError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(json.dumps({"status": report["status"], "runs": len(report["runs"]),
                           "report": str(run_dir / "matrix.json")}, indent=2))
    if report["status"] != "completed":
        raise click.exceptions.Exit(1)


if __name__ == "__main__":
    main()
