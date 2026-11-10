#!/usr/bin/env python3
"""Export portable development matrix evidence without build artifacts."""

import hashlib
import json
import os
import re
import tempfile
from pathlib import Path

import click


def redact(value, substitutions):
    if isinstance(value, str):
        for original, replacement in substitutions:
            value = value.replace(original, replacement)
        return re.sub(r"<HOME>/\.copilot/session-state/[^/\s]+", "<SESSION>", value)
    if isinstance(value, list):
        return [redact(item, substitutions) for item in value]
    if isinstance(value, dict):
        return {key: redact(item, substitutions) for key, item in value.items()}
    return value


@click.command()
@click.option("--matrix", type=click.Path(exists=True, dir_okay=False, path_type=Path), required=True)
@click.option("--output-dir", type=click.Path(file_okay=False, path_type=Path), required=True)
def main(matrix: Path, output_dir: Path) -> None:
    """Export a completed matrix and its trajectories to a new directory."""
    try:
        root = matrix.resolve().parent
        raw_matrix = matrix.read_bytes()
        report = json.loads(raw_matrix)
        if report.get("kind") != "local_avr_development_matrix" or report.get("status") != "completed":
            raise ValueError("Only completed development matrices can be exported")
        expected = 2 * len(report["configs"]) * report["repeats"]
        if len(report["runs"]) != expected:
            raise ValueError("Matrix run count does not match configuration")
        expected_keys = {
            (scenario, config, repeat)
            for scenario in ("blink", "button")
            for config in report["configs"]
            for repeat in range(1, report["repeats"] + 1)
        }
        actual_keys = {(run["scenario"], run["config"], run["repeat"]) for run in report["runs"]}
        if actual_keys != expected_keys or len(actual_keys) != len(report["runs"]):
            raise ValueError("Matrix has missing or duplicated runs")
        if len({run["trajectory"] for run in report["runs"]}) != expected:
            raise ValueError("Matrix contains duplicated trajectory paths")
        trajectories = []
        for run in report["runs"]:
            path = (root / run["trajectory"]).resolve()
            if path.parent.parent != root or path.name != "trajectory.json":
                raise ValueError("Invalid trajectory path")
            raw = path.read_bytes()
            trajectory = json.loads(raw)
            if (
                trajectory["status"] != run["status"]
                or trajectory["scenario"] != run["scenario"]
                or len(trajectory["attempts"]) != run["attempts"]
            ):
                raise ValueError(f"Trajectory does not match matrix: {run['trajectory']}")
            trajectories.append((run["trajectory"], raw, trajectory))
        substitutions = [
            (str(root), "<RUN_DIR>"),
            (os.path.realpath(tempfile.gettempdir()), "<TEMP>"),
            (str(Path.home()), "<HOME>"),
        ]
        output_dir.mkdir(parents=False, exist_ok=False)
        (output_dir / "matrix.json").write_text(json.dumps(redact(report, substitutions), indent=2) + "\n")
        hashes = {"matrix.json": hashlib.sha256(raw_matrix).hexdigest()}
        for path, raw, trajectory in trajectories:
            target = output_dir / path
            target.parent.mkdir()
            target.write_text(json.dumps(redact(trajectory, substitutions), indent=2) + "\n")
            hashes[path] = hashlib.sha256(raw).hexdigest()
        manifest = {
            "scope": "Development-only bounded runs; paths redacted. Hashes refer to original unredacted files.",
            "original_sha256": hashes,
        }
        (output_dir / "export-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(f"Exported {len(trajectories)} development trajectories to {output_dir}")


if __name__ == "__main__":
    main()
