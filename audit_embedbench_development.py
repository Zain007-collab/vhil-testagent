#!/usr/bin/env python3
"""Audit first twenty development cases without evaluating the held-out split."""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))
import click

from simloop.experiments.embedbench_development import audit_first_twenty


@click.command()
@click.option("--dataset", type=click.Path(exists=True, dir_okay=False, path_type=Path), required=True)
@click.option("--output-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), required=True)
@click.option("--compile-reference", is_flag=True, help="Compile reference sketches for diagram-specified Mega.")
def main(dataset: Path, output_dir: Path, compile_reference: bool) -> None:
    try:
        run_dir = Path(tempfile.mkdtemp(prefix="embedbench-dev-audit-", dir=output_dir)).resolve()
        report = audit_first_twenty(dataset.read_bytes(), run_dir, compile_reference=compile_reference)
        path = run_dir / "audit.json"
        path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    except (OSError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc
    statuses = [case["reference_build"]["status"] for case in report["cases"]] if compile_reference else []
    click.echo(json.dumps({
        "cases": len(report["cases"]),
        "behaviorally_supported": sum(case["behavioral_support"] != "unsupported" for case in report["cases"]),
        "reference_build_success": statuses.count("success"),
        "reference_build_other": len(statuses) - statuses.count("success"),
        "report": str(path),
    }, indent=2))
    if compile_reference and any(status != "success" for status in statuses):
        raise click.exceptions.Exit(1)


if __name__ == "__main__":
    main()
