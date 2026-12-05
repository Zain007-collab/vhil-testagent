#!/usr/bin/env python3
"""Check three static RGB states for development case 22."""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))
import click

from simloop.experiments.embedbench_development import load_first_twenty
from simloop.harness.mega_case22 import verify_case22


@click.command()
@click.option("--dataset", type=click.Path(exists=True, dir_okay=False, path_type=Path), required=True)
@click.option("--sketch", type=click.Path(exists=True, dir_okay=False, path_type=Path), required=True)
@click.option("--output-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), required=True)
@click.option("--deno", default="deno", show_default=True)
@click.option("--with-transitions", is_flag=True, help="Add an independent dynamic-stimulus check.")
@click.option("--with-intermediate", is_flag=True, help="Add three independent RGB brightness checks.")
def main(dataset: Path, sketch: Path, output_dir: Path, deno: str, with_transitions: bool, with_intermediate: bool) -> None:
    try:
        case = next(case for case in load_first_twenty(dataset.read_bytes()) if case.case_id == 22)
        source = sketch.read_text(encoding="utf-8")
        run_dir = Path(tempfile.mkdtemp(prefix="embedbench-case22-", dir=output_dir)).resolve()
        try:
            report = verify_case22(
                case, source, run_dir, deno, with_transitions=with_transitions, with_intermediate=with_intermediate,
            )
        except (OSError, RuntimeError, ValueError) as exc:
            report = {"kind": "embedbench_case22_static_states", "status": "error", "error": str(exc)}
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
