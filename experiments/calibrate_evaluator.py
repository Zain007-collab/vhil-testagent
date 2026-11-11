#!/usr/bin/env python3
"""Reconstruct and validate the hidden EmbedBench checks (writes data/embedbench/scenarios.json).

Steps: fetch the base paper's released Setting-1 programs and Wokwi verdicts at
a pinned commit, trace every program (and the golden sketches) in the sandboxed
vHIL simulator, fit each check against the verdicts, and report
leave-one-model-out agreement to results/evaluator_agreement.json.

Runs third-party generated firmware natively under the vHIL sandbox
(src/simloop/vhil/sandbox.py). Takes about 30 minutes on 6 cores.
"""

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import click  # noqa: E402

from simloop.embedbench import calibration as cal  # noqa: E402
from simloop.embedbench.dataset import DATASET_SHA256, load_tasks  # noqa: E402


@click.command()
@click.option("--work-dir", type=click.Path(file_okay=False, path_type=Path), default=ROOT / "output" / "calibration",
              show_default=True, help="Where traces are cached (Git-ignored)")
@click.option("--workers", type=click.IntRange(1, 32), default=6, show_default=True)
def main(work_dir: Path, workers: int) -> None:
    work_dir.mkdir(parents=True, exist_ok=True)
    started = time.time()
    hashes = cal.fetch_base_results()
    items = cal.build_corpus()
    corpus = {(i["model"], i["id"]): i for i in items}
    traces_path = work_dir / "traces.jsonl"
    click.echo(f"tracing {len(items)} programs (cached in {traces_path})")
    cal.trace_corpus(items, traces_path, workers=workers)
    traces = [json.loads(line) for line in traces_path.read_text().splitlines()]
    tasks = load_tasks()
    specs, report = cal.agreement_report(traces, corpus, tasks)
    failures = {f"{r['model']}/{r['id']}": (r.get("build_error") or r.get("harness_error", ""))[:300]
                for r in traces if "build_error" in r or "harness_error" in r}
    cal.SCENARIOS_PATH.write_text(json.dumps({
        "dataset_sha256": DATASET_SHA256, "base_commit": cal.BASE_COMMIT, "base_files_sha256": hashes,
        "method": cal.__doc__, "scenarios": {str(k): v for k, v in sorted(specs.items())},
    }, indent=1) + "\n")
    out = ROOT / "results" / "evaluator_agreement.json"
    out.parent.mkdir(exist_ok=True)
    report.update(programs=len(items), vhil_build_failures=len(failures), tasks_calibrated=len(specs),
                  elapsed_s=round(time.time() - started, 1), base_commit=cal.BASE_COMMIT)
    out.write_text(json.dumps({**report, "build_failures": failures}, indent=1) + "\n")
    o = report["overall"]
    click.echo(f"test agreement {o['test_agreement']:.3f}, task agreement {o['task_agreement']:.3f}; "
               f"{len(specs)} scenarios -> {cal.SCENARIOS_PATH}")


if __name__ == "__main__":
    main()
