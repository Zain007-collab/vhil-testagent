#!/usr/bin/env python3
"""Compile and locally simulate a bounded Uno button-debounce scenario."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

import click

from simloop.harness.avr_verification import BUTTON_SCENARIOS, verify_avr


@click.command()
@click.option("--sketch", type=click.Path(exists=True, dir_okay=False, path_type=Path), required=True)
@click.option("--output-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), required=True)
@click.option("--deno", default="deno", show_default=True, help="Deno executable path")
@click.option("--scenario", type=click.Choice(BUTTON_SCENARIOS), default="basic", show_default=True)
def main(sketch: Path, output_dir: Path, deno: str, scenario: str) -> None:
    """Test active-low pin 2 input and pin 13 output for 1.5 seconds."""
    try:
        result = verify_avr(
            sketch.read_text(encoding="utf-8"), "button", output_dir, deno,
            button_scenario=scenario,
        )
        result_path = Path(result["build"]["hex_path"]).parent / "button-result.json"
        result_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        click.echo(json.dumps(result, indent=2))
        click.echo(f"Result saved: {result_path}", err=True)
        if not result["evaluation"]["passed"]:
            raise click.exceptions.Exit(1)
    except (OSError, RuntimeError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc


if __name__ == "__main__":
    main()
