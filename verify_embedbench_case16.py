#!/usr/bin/env python3
"""Check one bounded button and display sequence for development case 16."""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))
import click

from simloop.experiments.embedbench_development import load_first_twenty
from simloop.harness.mega_case16 import verify_case16


@click.command()
@click.option("--dataset", type=click.Path(exists=True, dir_okay=False, path_type=Path), required=True)
@click.option("--sketch", type=click.Path(exists=True, dir_okay=False, path_type=Path), required=True)
@click.option("--output-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), required=True)
@click.option("--deno", default="deno", show_default=True)
def main(dataset: Path, sketch: Path, output_dir: Path, deno: str) -> None:
    try:
        case = next(case for case in load_first_twenty(dataset.read_bytes()) if case.case_id == 16)
        source = sketch.read_text(encoding="utf-8")
        run_dir = Path(tempfile.mkdtemp(prefix="embedbench-case16-", dir=output_dir)).resolve()
        try:
            report = verify_case16(case, source, run_dir, deno)
        except (OSError, RuntimeError, ValueError) as exc:
            report = {"kind": "embedbench_case16_button_sequence", "status": "error", "error": str(exc)}
        path = run_dir / "result.json"
        path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    except (OSError, ValueError, StopIteration) as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(json.dumps({"status": report["status"], "result": str(path)}, indent=2))
    if report["status"] != "bounded_pass":
        if report.get("error"):
            click.echo(f"Error: {report['error']}", err=True)
        raise click.exceptions.Exit(1)


if __name__ == "__main__":
    main()
