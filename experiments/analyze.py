#!/usr/bin/env python3
"""E3-E6 tables, gap-wise tests and failure analysis from scored runs.

Reads results/runs/*/ (after score_runs.py) and writes results/analysis.json
plus CSV tables. Paired comparisons use an exact two-sided McNemar test over
tasks. The mutation analysis (Gap 2) runs each full-run intention suite on
the golden sketch and on its generated mutants in the sandboxed simulator.
"""

import csv
import gzip
import json
import math
import statistics
import sys
import tempfile
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import click  # noqa: E402

from simloop.agents.intention import to_steps  # noqa: E402
from simloop.embedbench.dataset import load_tasks  # noqa: E402
from simloop.embedbench.evaluate import evaluate_sketch  # noqa: E402
from simloop.embedbench.scenario import run_scenario  # noqa: E402
from simloop.harness.mutant_generator import generate_mutants  # noqa: E402
from simloop.vhil.netlist import build_circuit  # noqa: E402
from simloop.vhil.simulator import Simulation, SimulationError  # noqa: E402
from simloop.vhil.sketch import SketchBuildError, build_sketch  # noqa: E402

RUNS = ROOT / "results" / "runs"
RESULTS = ROOT / "results"


def load_run(name):
    run_dir = RUNS / name
    if not (run_dir / "run.json").exists():
        return None
    rows = {}
    for p in (run_dir / "tasks").glob("task_*.json"):
        r = json.loads(p.read_text())
        if "hidden" in r:
            rows[r["task_id"]] = r
    return {"meta": json.loads((run_dir / "run.json").read_text()), "rows": rows, "dir": run_dir}


def trajectory(run, task_id):
    path = run["dir"] / "trajectories" / f"task_{task_id:03d}.json.gz"
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return json.load(f)


def mcnemar(a: dict[int, bool], b: dict[int, bool]) -> dict:
    common = sorted(set(a) & set(b))
    b_only = sum(b[t] and not a[t] for t in common)
    a_only = sum(a[t] and not b[t] for t in common)
    n = a_only + b_only
    p = 1.0 if n == 0 else min(1.0, 2 * sum(math.comb(n, k) for k in range(0, min(a_only, b_only) + 1)) / 2 ** n)
    return {"tasks": len(common), "a_pass": sum(a[t] for t in common), "b_pass": sum(b[t] for t in common),
            "a_only": a_only, "b_only": b_only, "p_value": round(p, 4)}


def passed(run) -> dict[int, bool]:
    return {t: r["hidden"]["status"] == "pass" for t, r in run["rows"].items()}


def run_metrics(run, n_tasks) -> dict:
    rows = list(run["rows"].values())
    self_ok = [r for r in rows if r.get("self_verified")]

    def mean(key):
        vals = [r[key] for r in rows if r.get(key) is not None]
        return round(statistics.mean(vals), 2) if vals else None

    return {
        "run": run["dir"].name, "config": run["meta"]["config"], "seed": run["meta"]["seed"], "completed": len(rows),
        "pass_at_1": round(sum(r["hidden"]["status"] == "pass" for r in rows) / n_tasks, 4),
        "test_pass_rate": round(sum(sum(r["hidden"]["msg"]) for r in rows) / max(1, sum(len(r["hidden"]["msg"]) for r in rows)), 4),
        "compile_rate": round(sum(r["hidden"]["status"] not in ("build_error", "no_code") for r in rows) / max(1, len(rows)), 4),
        "self_verified": len(self_ok),
        "false_green_rate": round(sum(r["hidden"]["status"] != "pass" for r in self_ok) / max(1, len(self_ok)), 4),
        "mean_llm_calls": mean("llm_calls"), "mean_prompt_tokens": mean("prompt_tokens"),
        "mean_output_tokens": mean("output_tokens"), "mean_thought_tokens": mean("thought_tokens"),
        "mean_llm_latency_s": mean("llm_latency_s"), "mean_wall_s": mean("wall_s"),
        "mean_verifications": mean("verifications"),
    }


# ---------------------------------------------------------------- Gap 1: first vs final attempt

def _score_code(args):
    task_id, code = args
    return task_id, evaluate_sketch(load_tasks()[task_id], code)["status"] == "pass"


def first_attempt_scores(run, workers) -> dict[int, bool]:
    from simloop.embedbench.dataset import extract_code
    jobs = []
    for t, row in run["rows"].items():
        traj = trajectory(run, t)
        first = next(e for e in traj["events"] if e["type"] == "llm" and e["purpose"] == "generate")
        jobs.append((t, extract_code(first["response"])))
    with ProcessPoolExecutor(max_workers=workers) as pool:
        return dict(pool.map(_score_code, jobs))


# ---------------------------------------------------------------- Gap 2: mutation adequacy

def _suite_kills(args):
    task_id, tests = args
    task = load_tasks()[task_id]
    circuit = build_circuit(task.diagram)
    programs = [("golden", task.golden_sketch)] + [(m.mutant_id, m.mutated_code) for m in generate_mutants(task.golden_sketch)]
    out = []
    with tempfile.TemporaryDirectory() as tmp:
        for name, code in programs:
            try:
                fw = build_sketch(code, Path(tmp))
            except SketchBuildError:
                out.append((name, None, None))
                continue
            suite_pass = True
            for test in tests:
                try:
                    with Simulation(fw.binary, circuit) as sim:
                        suite_pass &= run_scenario(sim, to_steps(test), 1)[0].passed
                except SimulationError:
                    suite_pass = False
            hidden_pass = evaluate_sketch(task, code)["status"] == "pass"
            out.append((name, suite_pass, hidden_pass))
    return task_id, out


def mutation_analysis(run, workers) -> dict:
    jobs = []
    for t in run["rows"]:
        traj = trajectory(run, t)
        suite = next((e for e in traj["events"] if e["type"] == "intention_suite"), None)
        if suite and suite["tests"]:
            jobs.append((t, suite["tests"]))
    with ProcessPoolExecutor(max_workers=workers) as pool:
        results = dict(pool.map(_suite_kills, jobs))
    c = Counter()
    for t, rows in results.items():
        golden = rows[0]
        c["suites"] += 1
        c["suite_accepts_golden"] += bool(golden[1])
        valid = bool(golden[1])
        for name, suite_pass, hidden_pass in rows[1:]:
            if suite_pass is None:
                continue
            c["mutants"] += 1
            c["hidden_kills"] += hidden_pass is False
            c["suite_kills"] += suite_pass is False
            if hidden_pass is False:
                c["hidden_killed_mutants"] += 1
                c["suite_kills_of_hidden_killed"] += suite_pass is False
            if valid:  # suites that accept the correct program; kills here are meaningful
                c["valid_mutants"] += 1
                c["valid_suite_kills"] += suite_pass is False
                c["valid_hidden_kills"] += hidden_pass is False
                if hidden_pass is False:
                    c["valid_hidden_killed"] += 1
                    c["valid_suite_kills_of_hidden_killed"] += suite_pass is False
    return {**dict(c),
            "suite_validity": round(c["suite_accepts_golden"] / max(1, c["suites"]), 3),
            "suite_mutation_score": round(c["suite_kills"] / max(1, c["mutants"]), 3),
            "hidden_mutation_score": round(c["hidden_kills"] / max(1, c["mutants"]), 3),
            "suite_score_on_behavioural_mutants": round(c["suite_kills_of_hidden_killed"] / max(1, c["hidden_killed_mutants"]), 3),
            "valid_suite_mutation_score": round(c["valid_suite_kills"] / max(1, c["valid_mutants"]), 3),
            "valid_hidden_mutation_score": round(c["valid_hidden_kills"] / max(1, c["valid_mutants"]), 3),
            "valid_suite_score_on_behavioural_mutants": round(
                c["valid_suite_kills_of_hidden_killed"] / max(1, c["valid_hidden_killed"]), 3)}


# ---------------------------------------------------------------- component breakdown (Gap 3)

def component_breakdown(results: dict[str, dict[int, bool]]) -> dict:
    """pass counts per part type for each configuration, with McNemar full vs no_knowledge."""
    tasks = load_tasks()
    out = {}
    for comp in ("7segment", "74hc595", "servo", "pushbutton", "rgb-led", "led-bar-graph", "slide-potentiometer", "led"):
        ids = [t for t in results["full"] if any(p["type"] == f"wokwi-{comp}" for p in tasks[t].diagram["parts"])]
        entry = {"tasks": len(ids), **{c: sum(r.get(t, False) for t in ids) for c, r in results.items()}}
        if "no_knowledge" in results:
            entry["full_vs_no_knowledge"] = mcnemar({t: results["no_knowledge"][t] for t in ids},
                                                    {t: results["full"][t] for t in ids})
        out[comp] = entry
    return out


# ---------------------------------------------------------------- failure analysis

def categorize(row) -> str:
    h = row["hidden"]
    if h["status"] in ("build_error", "no_code"):
        return "does not compile" if h["status"] == "build_error" else "no code extracted"
    if h.get("frozen"):
        return "firmware hang or crash"
    failed = [ch for case in h.get("cases") or [] for ch in case["checks"] if not ch["passed"]]
    if not failed:
        return "other"
    first = failed[0]
    kinds = set()
    task = load_tasks()[row["task_id"]]
    types = {p["id"]: p["type"].replace("wokwi-", "") for p in task.diagram["parts"]}
    for cid in first["failed"]:
        kinds.add(types.get(cid, cid))
    if "7segment" in kinds:
        return "7-segment / shift-register output"
    if "servo" in kinds:
        return "servo angle"
    if "rgb-led" in kinds:
        return "RGB colour"
    if kinds & {"led", "led-bar-graph"}:
        return "LED / bar-graph state"
    return "serial or other output"


def failure_analysis(run) -> dict:
    cats = Counter()
    examples = defaultdict(list)
    for t, row in sorted(run["rows"].items()):
        if row["hidden"]["status"] == "pass":
            examples["success"].append(t)
            continue
        cat = categorize(row)
        cats[cat] += 1
        examples[cat].append(t)
    n_fail = sum(cats.values())
    return {"failures": n_fail, "categories": {k: {"count": v, "share": round(v / max(1, n_fail), 3)}
                                              for k, v in cats.most_common()},
            "example_tasks": {k: v[:5] for k, v in examples.items()}}


@click.command()
@click.option("--split", default="test", show_default=True)
@click.option("--workers", type=click.IntRange(1, 32), default=6, show_default=True)
@click.option("--skip-mutation", is_flag=True)
def main(split, workers, skip_mutation):
    runs = {p.name: load_run(p.name) for p in sorted(RUNS.iterdir()) if (p / "run.json").exists()}
    runs = {k: v for k, v in runs.items() if v and v["meta"]["split"] == split and v["rows"]}
    n_tasks = 100 if split == "test" else 26
    by_config = defaultdict(list)
    for run in runs.values():
        by_config[run["meta"]["config"]].append(run)
    table = [run_metrics(r, n_tasks) for r in runs.values()]
    aggregate = {}
    for config, rs in by_config.items():
        scores = [sum(passed(r).values()) / n_tasks for r in rs]
        aggregate[config] = {"runs": len(rs), "pass_at_1_mean": round(statistics.mean(scores), 4),
                             "pass_at_1_std": round(statistics.stdev(scores), 4) if len(scores) > 1 else None,
                             "seeds": [r["meta"]["seed"] for r in rs]}
    analysis = {"split": split, "runs": table, "by_config": aggregate}

    def primary(config):
        rs = sorted(by_config.get(config, []), key=lambda r: r["meta"]["seed"])
        return rs[0] if rs else None

    full = primary("full")
    comparisons = {}
    for other in ("single_shot", "no_repair", "no_intention", "no_knowledge"):
        if full and primary(other):
            comparisons[f"full_vs_{other}"] = mcnemar(passed(primary(other)), passed(full))
    analysis["paired_comparisons"] = comparisons
    if full:
        first = first_attempt_scores(full, workers)
        analysis["gap1_first_vs_final_attempt"] = mcnemar(first, passed(full))
        analysis["failure_analysis"] = failure_analysis(full)
        if not skip_mutation:
            analysis["gap2_mutation_adequacy"] = mutation_analysis(full, workers)
    if full:
        analysis["by_component"] = component_breakdown(
            {c: passed(primary(c)) for c in ("single_shot", "full", "no_repair", "no_intention", "no_knowledge") if primary(c)})
    if full and primary("no_intention"):
        analysis["gap2_false_green"] = {c: run_metrics(primary(c), n_tasks)["false_green_rate"]
                                        for c in ("full", "no_intention") if primary(c)}
    (RESULTS / f"analysis_{split}.json").write_text(json.dumps(analysis, indent=1) + "\n")
    with (RESULTS / f"runs_{split}.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(table[0]))
        writer.writeheader()
        writer.writerows(table)
    click.echo(json.dumps({"by_config": aggregate, "paired": comparisons}, indent=1))


if __name__ == "__main__":
    main()
