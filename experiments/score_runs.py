#!/usr/bin/env python3
"""Score agent runs with the calibrated hidden scenarios and write summaries.

For every results/runs/<run>/tasks/task_XXX.json, evaluates the final program
with the hidden checks (sandboxed vHIL), stores the per-test verdicts, and
writes results/runs/<run>/summary.json and results/runs_summary.csv.
"""

import csv
import json
import statistics
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import click  # noqa: E402

from simloop.embedbench.dataset import load_tasks  # noqa: E402
from simloop.embedbench.evaluate import evaluate_sketch  # noqa: E402

RUNS = ROOT / "results" / "runs"


def score(path: str) -> tuple[str, dict]:
    row = json.loads(Path(path).read_text())
    task = load_tasks()[row["task_id"]]
    result = evaluate_sketch(task, row.get("final_code"))
    hidden = {k: result.get(k) for k in ("status", "msg", "error", "frozen")}
    hidden["cases"] = [{"case": c["case"], "passed": c["passed"],
                        "checks": [{k: ch[k] for k in ("t", "expect", "observed", "passed", "failed")} for ch in c["checks"]]}
                       for c in result.get("cases") or []]
    return path, hidden


def summarize(run_dir: Path) -> dict:
    meta = json.loads((run_dir / "run.json").read_text())
    rows = [json.loads(p.read_text()) for p in sorted((run_dir / "tasks").glob("task_*.json"))]
    n = len(meta["task_ids"])
    scored = [r for r in rows if "hidden" in r]

    def mean(key):
        values = [r[key] for r in scored if r.get(key) is not None]
        return round(statistics.mean(values), 3) if values else None

    passed = [r for r in scored if r["hidden"]["status"] == "pass"]
    self_ok = [r for r in scored if r.get("self_verified")]
    total_tests = sum(len(r["hidden"]["msg"]) for r in scored)
    return {
        "run": run_dir.name, "config": meta["config"], "split": meta["split"], "seed": meta["seed"],
        "model": meta["llm"]["model"], "tasks": n, "completed": len(scored),
        "passed": len(passed), "pass_at_1": round(len(passed) / n, 4),
        "test_pass_rate": round(sum(sum(r["hidden"]["msg"]) for r in scored) / max(1, total_tests), 4),
        "compile_rate": round(sum(r["hidden"]["status"] not in ("build_error", "no_code") for r in scored) / max(1, len(scored)), 4),
        "self_verified": len(self_ok),
        "false_green": sum(r["hidden"]["status"] != "pass" for r in self_ok),
        "false_green_rate": round(sum(r["hidden"]["status"] != "pass" for r in self_ok) / max(1, len(self_ok)), 4),
        "mean_llm_calls": mean("llm_calls"), "mean_attempts": mean("attempts"),
        "mean_prompt_tokens": mean("prompt_tokens"), "mean_output_tokens": mean("output_tokens"),
        "mean_thought_tokens": mean("thought_tokens"), "mean_llm_latency_s": mean("llm_latency_s"),
        "mean_wall_s": mean("wall_s"), "mean_verifications": mean("verifications"),
        "total_llm_calls": sum(r.get("llm_calls") or 0 for r in scored),
    }


@click.command()
@click.option("--rescore", is_flag=True, help="Re-evaluate tasks that already have hidden verdicts")
@click.option("--workers", type=click.IntRange(1, 32), default=6, show_default=True)
@click.argument("runs", nargs=-1)
def main(rescore, workers, runs):
    run_dirs = [RUNS / r for r in runs] if runs else sorted(p for p in RUNS.iterdir() if (p / "run.json").exists())
    paths = []
    for run_dir in run_dirs:
        for p in sorted((run_dir / "tasks").glob("task_*.json")):
            if rescore or "hidden" not in json.loads(p.read_text()):
                paths.append(str(p))
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for fut in as_completed([pool.submit(score, p) for p in paths]):
            path, hidden = fut.result()
            row = json.loads(Path(path).read_text())
            row["hidden"] = hidden
            Path(path).write_text(json.dumps(row, indent=1) + "\n")
    summaries = []
    for run_dir in run_dirs:
        summary = summarize(run_dir)
        (run_dir / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
        summaries.append(summary)
        click.echo(f"{summary['run']:40s} pass@1 {summary['pass_at_1']:.3f} ({summary['passed']}/{summary['tasks']}) "
                   f"completed {summary['completed']} false-green {summary['false_green_rate']}")
    all_runs = sorted(p for p in RUNS.iterdir() if (p / "summary.json").exists())
    rows = [json.loads((p / "summary.json").read_text()) for p in all_runs]
    if rows:
        with (ROOT / "results" / "runs_summary.csv").open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)


if __name__ == "__main__":
    main()
