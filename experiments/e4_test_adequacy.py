#!/usr/bin/env python3
"""E4 (Gap 2 / seed scope): fault detection of three test-suite sources on seeded and real faults.

Suites per test task:
  human     - the base paper's tests (authored by its authors for Wokwi), as reconstructed here
  automated - tests derived mechanically from the dataset's test descriptions (no LLM)
  agent     - the acceptance tests SimLoop's intention component wrote (full run, seed 42)
Programs per task:
  golden    - the reference sketch (a valid suite must accept it)
  seeded    - mutants of the golden sketch (5 operators in harness/mutant_generator.py)
  real      - the base paper's released programs, labelled by the paper's Wokwi verdicts
Metrics: validity, mutation score on valid suites, and recall/specificity on real
faults (a suite "detects" a program when it fails it). The human suites were
calibrated on these real programs, so their real-fault numbers are in-sample.
"""

import csv
import gzip
import json
import sys
import tempfile
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import click  # noqa: E402

from simloop.agents.intention import to_steps  # noqa: E402
from simloop.embedbench.calibration import build_corpus  # noqa: E402
from simloop.embedbench.dataset import load_split, load_tasks  # noqa: E402
from simloop.embedbench.interpret import Unsupported, draft_steps  # noqa: E402
from simloop.embedbench.scenario import Check, run_scenario  # noqa: E402
from simloop.embedbench.scenarios import scenario_for  # noqa: E402
from simloop.harness.mutant_generator import generate_mutants  # noqa: E402
from simloop.vhil.netlist import build_circuit  # noqa: E402
from simloop.vhil.simulator import Simulation, SimulationError  # noqa: E402
from simloop.vhil.sketch import SketchBuildError, build_sketch  # noqa: E402

RUN = ROOT / "results" / "runs" / "full-test-seed42"
OUT = ROOT / "results" / "e4"


def suites_for(task):
    """{kind: list of (steps, n_cases)}; a kind is absent when it cannot be built."""
    suites = {}
    steps, n = scenario_for(task)
    suites["human"] = [(steps, n)]
    try:
        auto = draft_steps(task, settle_s=0.5)
        suites["automated"] = [(auto, max(s.case for s in auto if isinstance(s, Check)))]
    except Unsupported:
        pass
    path = RUN / "trajectories" / f"task_{task.id:03d}.json.gz"
    if path.exists():
        with gzip.open(path, "rt", encoding="utf-8") as f:
            events = json.load(f)["events"]
        suite = next((e for e in events if e["type"] == "intention_suite"), None)
        if suite and suite["tests"]:
            suites["agent"] = [(to_steps(t), 1) for t in suite["tests"]]
    return suites


def evaluate_task(job):
    task_id, real_programs = job
    task = load_tasks()[task_id]
    circuit = build_circuit(task.diagram)
    suites = suites_for(task)
    programs = [("golden", "golden", task.golden_sketch, None)]
    programs += [("seeded", m.operator, m.mutated_code, None) for m in generate_mutants(task.golden_sketch)]
    programs += [("real", model, code, label) for model, code, label in real_programs]
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        for kind, name, code, label in programs:
            if not code:
                continue
            try:
                firmware = build_sketch(code, Path(tmp))
            except SketchBuildError:
                rows.append({"task": task_id, "program": kind, "name": name, "label": label, "built": False})
                continue
            row = {"task": task_id, "program": kind, "name": name, "label": label, "built": True}
            for suite_kind, parts in suites.items():
                ok = True
                for steps, n_cases in parts:
                    try:
                        with Simulation(firmware.binary, circuit) as sim:
                            ok &= all(c.passed for c in run_scenario(sim, steps, n_cases))
                    except (SimulationError, TimeoutError):
                        ok = False
                    if not ok:
                        break
                row[suite_kind] = ok
            rows.append(row)
    return task_id, sorted(suites), rows


def summarize(rows, available):
    out = {}
    golden = {r["task"]: r for r in rows if r["program"] == "golden" and r["built"]}
    for kind in ("human", "automated", "agent"):
        tasks = [t for t, kinds in available.items() if kind in kinds]
        valid = [t for t in tasks if golden.get(t, {}).get(kind)]
        c = Counter()
        per_op = defaultdict(Counter)
        for r in rows:
            if r["task"] not in valid or not r["built"] or kind not in r:
                continue
            if r["program"] == "seeded":
                c["mutants"] += 1
                c["killed"] += not r[kind]
                per_op[r["name"]]["n"] += 1
                per_op[r["name"]]["killed"] += not r[kind]
            elif r["program"] == "real":
                if r["label"] == 0:
                    c["real_faulty"] += 1
                    c["real_detected"] += not r[kind]
                elif r["label"] == 1:
                    c["real_correct"] += 1
                    c["real_accepted"] += bool(r[kind])
        out[kind] = {
            "tasks_with_suite": len(tasks), "valid_suites": len(valid),
            "validity": round(len(valid) / max(1, len(tasks)), 3),
            "mutants": c["mutants"], "mutation_score": round(c["killed"] / max(1, c["mutants"]), 3),
            "real_faulty": c["real_faulty"], "real_fault_recall": round(c["real_detected"] / max(1, c["real_faulty"]), 3),
            "real_correct": c["real_correct"], "real_specificity": round(c["real_accepted"] / max(1, c["real_correct"]), 3),
            "per_operator": {op: round(v["killed"] / max(1, v["n"]), 3) for op, v in sorted(per_op.items())},
        }
    return out


@click.command()
@click.option("--workers", type=click.IntRange(1, 32), default=5, show_default=True)
def main(workers):
    tasks = load_split()["test"]
    real = defaultdict(list)
    for item in build_corpus():
        if item["model"] != "golden" and item["id"] in tasks and item["msg"] is not None:
            real[item["id"]].append((item["model"], item["code"], int(item["status"] == "pass")))
    OUT.mkdir(parents=True, exist_ok=True)
    cache = OUT / "test_adequacy_cache.jsonl"   # per-task results, so a rerun resumes
    rows, available = [], {}
    if cache.exists():
        for line in cache.read_text().splitlines():
            entry = json.loads(line)
            available[entry["task"]] = entry["kinds"]
            rows += entry["rows"]
    todo = [t for t in tasks if t not in available]
    with ProcessPoolExecutor(max_workers=workers) as pool, cache.open("a") as f:
        futures = [pool.submit(evaluate_task, (t, real[t])) for t in todo]
        for k, fut in enumerate(as_completed(futures), 1):
            task_id, kinds, task_rows = fut.result()
            available[task_id] = kinds
            rows += task_rows
            f.write(json.dumps({"task": task_id, "kinds": kinds, "rows": task_rows}) + "\n")
            f.flush()
            if k % 10 == 0:
                print(f"{k}/{len(todo)} tasks", flush=True)
    summary = summarize(rows, available)
    (OUT / "test_adequacy.json").write_text(json.dumps({"description": __doc__, "summary": summary}, indent=1) + "\n")
    with (OUT / "test_adequacy_rows.csv").open("w", newline="") as f:
        fields = ["task", "program", "name", "label", "built", "human", "automated", "agent"]
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    for kind, s in summary.items():
        print(f"{kind:10s} suites {s['tasks_with_suite']:3d} valid {s['validity']:.2f} "
              f"mutation {s['mutation_score']:.2f} (n={s['mutants']}) recall {s['real_fault_recall']:.2f} "
              f"specificity {s['real_specificity']:.2f}")


if __name__ == "__main__":
    main()
