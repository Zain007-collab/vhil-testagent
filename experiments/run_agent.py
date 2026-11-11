#!/usr/bin/env python3
"""Run one agent configuration on an EmbedBench split (scoring: score_runs.py).

Each task's trajectory (prompts, responses, reasoning, verification runs,
tokens, latency) is saved gzipped under results/runs/<run>/trajectories/, and
the final program plus agent statistics under results/runs/<run>/tasks/. The
run resumes from existing task files, so it can be interrupted. The agent
never sees the hidden evaluation scenarios; score_runs.py applies them.

Requires GEMINI_API_KEY. Generated firmware runs under the vHIL sandbox.
"""

import gzip
import json
import logging
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import click  # noqa: E402

from simloop.agents.embedbench_agent import CONFIGS, run_agent  # noqa: E402
from simloop.agents.gemini import DEFAULT_MODEL, GeminiClient, LLMError  # noqa: E402
from simloop.embedbench.dataset import load_split, load_tasks  # noqa: E402

_lock = threading.Lock()


def run_one(task, config, llm, run_dir: Path, work_dir: Path) -> dict:
    started = time.time()
    try:
        trajectory = run_agent(task, llm, config, work_dir)
    except LLMError as exc:
        return {"task_id": task.id, "status": "llm_error", "error": str(exc)[:500]}
    with gzip.open(run_dir / "trajectories" / f"task_{task.id:03d}.json.gz", "wt", encoding="utf-8") as f:
        json.dump(trajectory, f)
    return {
        "task_id": task.id, "status": "done", "config": config.name, "final_code": trajectory["final_code"],
        "self_verified": trajectory["self_verified"], "attempts": trajectory["attempts"],
        "final_attempt": trajectory["final_attempt"], "llm_calls": trajectory["llm_calls"],
        "prompt_tokens": trajectory["prompt_tokens"], "output_tokens": trajectory["output_tokens"],
        "thought_tokens": trajectory["thought_tokens"], "llm_latency_s": trajectory["llm_latency_s"],
        "wall_s": round(time.time() - started, 2),
        "intention_tests": next((len(e["tests"]) for e in trajectory["events"] if e["type"] == "intention_suite"), None),
        "verifications": sum(e["type"] == "verify" for e in trajectory["events"]),
        "final_compiled": next((e["compiled"] for e in trajectory["events"]
                                if e["type"] == "verify" and e["attempt"] == trajectory["final_attempt"]), False),
    }


@click.command()
@click.option("--config", "config_name", type=click.Choice(sorted(CONFIGS)), required=True)
@click.option("--split", type=click.Choice(["test", "development"]), default="test", show_default=True)
@click.option("--seed", type=int, default=42, show_default=True)
@click.option("--model", default=DEFAULT_MODEL, show_default=True)
@click.option("--tasks", "task_ids", default="", help="Comma-separated subset of task ids")
@click.option("--concurrency", type=click.IntRange(1, 8), default=3, show_default=True)
@click.option("--run-name", default="", help="Defaults to <config>-<split>-seed<seed>")
def main(config_name, split, seed, model, task_ids, concurrency, run_name):
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(threadName)s %(message)s",
                        handlers=[logging.StreamHandler(sys.stderr)])
    tasks = load_tasks()
    ids = [int(x) for x in task_ids.split(",") if x] or load_split()[split]
    run_dir = ROOT / "results" / "runs" / (run_name or f"{config_name}-{split}-seed{seed}")
    (run_dir / "tasks").mkdir(parents=True, exist_ok=True)
    (run_dir / "trajectories").mkdir(exist_ok=True)
    work_dir = ROOT / "output" / "agent-work"
    work_dir.mkdir(parents=True, exist_ok=True)
    config = CONFIGS[config_name]
    llm = GeminiClient(model=model, seed=seed)
    meta = {"config": config_name, "split": split, "seed": seed, "llm": llm.settings(), "task_ids": ids}
    (run_dir / "run.json").write_text(json.dumps(meta, indent=1) + "\n")
    todo = [i for i in ids if not (run_dir / "tasks" / f"task_{i:03d}.json").exists()]
    click.echo(f"{run_dir.name}: {len(ids) - len(todo)} done, {len(todo)} to run")
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = {pool.submit(run_one, tasks[i], config, llm, run_dir, work_dir): i for i in todo}
        for fut in as_completed(futures):
            row = fut.result()
            if row["status"] == "done":
                (run_dir / "tasks" / f"task_{row['task_id']:03d}.json").write_text(json.dumps(row, indent=1) + "\n")
            with _lock:
                click.echo(f"task {row['task_id']}: {row['status']}"
                           + (f" self_verified={row['self_verified']} calls={row['llm_calls']}" if row["status"] == "done"
                              else f" {row.get('error', '')[:120]}"), err=True)
    done = len(list((run_dir / "tasks").glob("task_*.json")))
    click.echo(f"{run_dir.name}: {done}/{len(ids)} tasks complete; score with experiments/score_runs.py")

if __name__ == "__main__":
    main()
