#!/usr/bin/env python3
"""Generate and compile one of the first twenty development cases locally."""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))
import click

from simloop.experiments.embedbench_compile_agent import run_case
from simloop.experiments.embedbench_development import load_first_twenty


@click.command()
@click.option("--dataset", type=click.Path(exists=True, dir_okay=False, path_type=Path), required=True)
@click.option("--case-id", type=click.IntRange(min=0), required=True)
@click.option("--output-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), required=True)
@click.option("--max-attempts", type=click.IntRange(min=1, max=5), default=3, show_default=True)
def main(dataset: Path, case_id: int, output_dir: Path, max_attempts: int) -> None:
    try:
        cases = load_first_twenty(dataset.read_bytes())
        case = next((item for item in cases if item.case_id == case_id), None)
        if case is None:
            raise ValueError("Case is not in the first 20 development cases")
        run_dir = Path(tempfile.mkdtemp(prefix=f"embedbench-dev-{case_id}-", dir=output_dir)).resolve()
        report = run_case(case, run_dir, max_attempts=max_attempts)
    except (OSError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(json.dumps({
        "case_id": case_id, "status": report["status"], "attempts": len(report["attempts"]),
        "trajectory": str(run_dir / "trajectory.json"),
    }, indent=2))
    if report["status"] != "compiled_unverified":
        if report.get("error"):
            click.echo(f"Error: {report['error']}", err=True)
        raise click.exceptions.Exit(1)


if __name__ == "__main__":
    main()
