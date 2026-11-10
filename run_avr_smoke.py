#!/usr/bin/env python3
"""Reproduce bounded AVR reference and mutant checks; not a research benchmark."""

import hashlib
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

import click

from simloop.harness.avr_verification import verify_avr
from simloop.harness.mutant_generator import apply_debounce_removal

ROOT = Path(__file__).resolve().parent
CASES = (
    ("blink_reference", "blink", "case_001_led_blink", False),
    ("button_reference", "button", "case_002_button_debounce", False),
    ("button_no_debounce", "button", "case_002_button_debounce", True),
)


@click.command()
@click.option("--output-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), required=True)
@click.option("--deno", default="deno", show_default=True)
def main(output_dir: Path, deno: str) -> None:
    """Run two golden references and one debounce-removal mutant."""
    run_dir = Path(tempfile.mkdtemp(prefix="avr-smoke-", dir=output_dir)).resolve()
    report = {
        "kind": "local_avr_smoke_test",
        "limitations": "Three bounded checks; not E1-E6 or a full task evaluation.",
        "cases": [],
    }
    all_expected = True
    for name, scenario, task, mutate in CASES:
        source_path = ROOT / "data" / "embedbench_samples" / task / "golden_sketch.ino"
        case = {
            "name": name,
            "scenario": scenario,
            "source": str(source_path.relative_to(ROOT)),
            "expected_pass": not mutate,
        }
        try:
            source = source_path.read_text(encoding="utf-8")
            if mutate:
                mutants = apply_debounce_removal(source)
                if len(mutants) != 1:
                    raise RuntimeError(f"Expected one debounce mutant, got {len(mutants)}")
                source = mutants[0].mutated_code
                case["mutation"] = mutants[0].operator
            case["source_sha256"] = hashlib.sha256(source.encode("utf-8")).hexdigest()
            result = verify_avr(source, scenario, run_dir, deno)
            case["result"] = result
            case["matched_expectation"] = result["evaluation"]["passed"] == case["expected_pass"]
        except (OSError, RuntimeError, ValueError) as exc:
            case["error"] = str(exc)
            case["matched_expectation"] = False
        report["cases"].append(case)
        all_expected = all_expected and case["matched_expectation"]
        click.echo(f"{name}: {'OK' if case['matched_expectation'] else 'ERROR'}")

    report["all_expected"] = all_expected
    report_path = run_dir / "report.json"
    try:
        report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    except OSError as exc:
        raise click.ClickException(f"Could not save report: {exc}") from exc
    click.echo(f"Report: {report_path}")
    if not all_expected:
        raise click.exceptions.Exit(1)


if __name__ == "__main__":
    main()
