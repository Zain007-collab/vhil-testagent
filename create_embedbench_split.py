#!/usr/bin/env python3
"""Create a deterministic split of the pinned upstream EmbedBench dataset."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))
import click

from simloop.experiments.embedbench_split import write_split


@click.command()
@click.option("--dataset", type=click.Path(exists=True, dir_okay=False, path_type=Path), required=True)
@click.option("--output", type=click.Path(dir_okay=False, path_type=Path), required=True)
def main(dataset: Path, output: Path) -> None:
    try:
        write_split(dataset, output)
    except (OSError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(f"Saved fixed development/test split to {output}")


if __name__ == "__main__":
    main()
