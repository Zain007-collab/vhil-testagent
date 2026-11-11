#!/usr/bin/env python3
"""E2: the base paper's approach on our test split.

For each model released by the base paper (single-shot, base prompt, greedy),
reports (a) pass@1 on our 100 test tasks from the paper's own Wokwi verdicts
(taken, not reproduced) and (b) pass@1 when the same released programs are
re-scored by our calibrated vHIL evaluator, with task-level agreement and
Cohen's kappa. The re-scoring is in-sample for the evaluator (these programs
were used to calibrate it); the leave-one-model-out agreement in
results/evaluator_agreement.json is the out-of-sample estimate.
"""

import csv
import json
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import click  # noqa: E402

from simloop.embedbench.calibration import BASE_MODELS, build_corpus  # noqa: E402
from simloop.embedbench.dataset import load_split, load_tasks  # noqa: E402
from simloop.embedbench.evaluate import evaluate_sketch  # noqa: E402

# Table 4, Setting 1 (Arduino, with connections), pass@1 % over all 126 tasks, as printed in the paper.
PAPER_TABLE4 = {
    "claude-3.7-sonnet": 48.4, "o3-mini": 47.6, "deepseek-reasoner": 55.6, "QwQ-32B": 39.7,
    "DeepSeek-R1-Distill-Llama-70B": 35.7, "DeepSeek-R1-Distill-Qwen-32B": 27.0, "deepseek-chat": 37.3,
    "Llama-3.3-70B-Instruct": 32.5, "Qwen2.5-32B-Instruct": 25.4, "starcoder2-15b": 11.1, "R1-retrieval": 65.1,
}


def score(item):
    task = load_tasks()[item["id"]]
    result = evaluate_sketch(task, item["code"])
    return item["model"], item["id"], result["status"], result["msg"]


def kappa(pairs):
    n = len(pairs)
    if not n:
        return None
    po = sum(a == b for a, b in pairs) / n
    pa, pb = sum(a for a, _ in pairs) / n, sum(b for _, b in pairs) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    return None if pe == 1 else (po - pe) / (1 - pe)


@click.command()
@click.option("--workers", type=click.IntRange(1, 32), default=6, show_default=True)
def main(workers):
    test_ids = set(load_split()["test"])
    items = [i for i in build_corpus() if i["model"] != "golden" and i["id"] in test_ids]
    out_dir = ROOT / "results" / "e2"
    out_dir.mkdir(parents=True, exist_ok=True)
    cache = out_dir / "rescored.jsonl"
    done = {}
    if cache.exists():
        for line in cache.read_text().splitlines():
            r = json.loads(line)
            done[(r["model"], r["id"])] = r
    with ProcessPoolExecutor(max_workers=workers) as pool, cache.open("a") as f:
        futures = [pool.submit(score, i) for i in items if (i["model"], i["id"]) not in done]
        for fut in as_completed(futures):
            model, tid, status, msg = fut.result()
            row = {"model": model, "id": tid, "vhil_status": status, "vhil_msg": msg}
            done[(model, tid)] = row
            f.write(json.dumps(row) + "\n")
    rows = []
    for model in BASE_MODELS:
        model_items = [i for i in items if i["model"] == model]
        wokwi = {i["id"]: int(i["status"] == "pass") for i in model_items}
        vhil = {i["id"]: int(done[(model, i["id"])]["vhil_status"] == "pass") for i in model_items}
        pairs = [(wokwi[t], vhil[t]) for t in wokwi]
        rows.append({
            "model": model, "paper_table4_all126": PAPER_TABLE4.get(model),
            "released_tasks_in_test_split": len(model_items),
            "wokwi_pass_at_1_test": round(100 * sum(wokwi.values()) / len(test_ids), 1),
            "vhil_pass_at_1_test": round(100 * sum(vhil.values()) / len(test_ids), 1),
            "task_agreement": round(sum(a == b for a, b in pairs) / max(1, len(pairs)), 3),
            "cohen_kappa": None if kappa(pairs) is None else round(kappa(pairs), 3),
        })
    (out_dir / "e2_base_paper.json").write_text(json.dumps({"description": __doc__, "rows": rows}, indent=1) + "\n")
    with (out_dir / "e2_base_paper.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    for r in rows:
        click.echo(f"{r['model']:32s} wokwi {r['wokwi_pass_at_1_test']:5.1f}  vhil {r['vhil_pass_at_1_test']:5.1f}  "
                   f"agree {r['task_agreement']:.3f}  kappa {r['cohen_kappa']}")


if __name__ == "__main__":
    main()
