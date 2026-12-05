#!/usr/bin/env python3
"""Run bounded reference checks on supported EmbedBench development cases."""

import hashlib
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))
import click

from simloop.experiments.embedbench_behavior_audit import SUPPORTED_IDS, audit_references
from simloop.experiments.embedbench_development import load_first_twenty


@click.command()
@click.option("--dataset", type=click.Path(exists=True, dir_okay=False, path_type=Path), required=True)
@click.option("--output-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), required=True)
@click.option("--case-id", "case_ids", type=click.Choice([str(i) for i in SUPPORTED_IDS]), multiple=True)
@click.option("--deno", default="deno", show_default=True)
def main(dataset: Path, output_dir: Path, case_ids: tuple[str, ...], deno: str) -> None:
    try:
        requested = [int(value) for value in case_ids] if case_ids else list(SUPPORTED_IDS)
        if len(set(requested)) != len(requested):
            raise ValueError("Each case ID must be selected at most once")
        dataset_bytes = dataset.read_bytes()
        cases = {case.case_id: case for case in load_first_twenty(dataset_bytes)}
        run_dir = Path(tempfile.mkdtemp(prefix="embedbench-behavior-audit-", dir=output_dir)).resolve()
        report = audit_references([cases[case_id] for case_id in requested], run_dir, deno)
        report["dataset_sha256"] = hashlib.sha256(dataset_bytes).hexdigest()
        path = run_dir / "audit.json"
        path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    except (OSError, ValueError, KeyError) as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(json.dumps({"summary": report["summary"], "report": str(path)}, indent=2))
    if any(report["summary"][status] for status in ("bounded_fail", "build_failed", "error")):
        raise click.exceptions.Exit(1)


if __name__ == "__main__":
    main()
