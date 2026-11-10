#!/usr/bin/env python3
"""Compile and locally simulate the Uno LED-blink sample."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

import click

from simloop.harness.avr_verification import verify_avr


@click.command()
@click.option("--sketch", type=click.Path(exists=True, dir_okay=False, path_type=Path), required=True)
@click.option("--output-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), required=True)
@click.option("--deno", default="deno", show_default=True, help="Deno executable path")
def main(sketch: Path, output_dir: Path, deno: str) -> None:
    """Verify 500 ms blink timing on Uno pin 13 for a 2.5 s window."""
    try:
        result = verify_avr(sketch.read_text(encoding="utf-8"), "blink", output_dir, deno)
        result_path = Path(result["build"]["hex_path"]).parent / "blink-result.json"
        result_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        click.echo(json.dumps(result, indent=2))
        click.echo(f"Result saved: {result_path}", err=True)
        if not result["evaluation"]["passed"]:
            raise click.exceptions.Exit(1)
    except (OSError, RuntimeError) as exc:
        raise click.ClickException(str(exc)) from exc


if __name__ == "__main__":
    main()
