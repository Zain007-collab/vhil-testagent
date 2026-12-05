#!/usr/bin/env python3
"""Run every E1/E3/E5 configuration to completion, pacing around the daily API quota.

Runs configurations in priority order (seed 42 for all five, then repeats of
the baseline and full system with seeds 43 and 44). When a run stops on the
free tier's daily request quota, waits until the quota resets (midnight US
Pacific time) and resumes; finished tasks are never repeated. Afterwards it
scores all runs and regenerates the analysis, tables and figures.

Requires GEMINI_API_KEY. Keep the machine awake while it runs.
"""

import datetime as dt
import json
import subprocess
import sys
import time
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
PLAN = [
    ("full", 42), ("no_repair", 42), ("no_intention", 42), ("no_knowledge", 42), ("single_shot", 42),
    ("single_shot", 43), ("full", 43), ("single_shot", 44), ("full", 44),
]
PY = sys.executable


def run_dir(config: str, seed: int) -> Path:
    return ROOT / "results" / "runs" / f"{config}-test-seed{seed}"


def complete(config: str, seed: int) -> bool:
    tasks = run_dir(config, seed) / "tasks"
    return tasks.is_dir() and len(list(tasks.glob("task_*.json"))) >= 100


def seconds_until_reset() -> float:
    pacific = ZoneInfo("America/Los_Angeles")
    now = dt.datetime.now(pacific)
    reset = (now + dt.timedelta(days=1)).replace(hour=0, minute=5, second=0, microsecond=0)
    return (reset - now).total_seconds()


def log(message: str) -> None:
    print(f"{dt.datetime.now():%Y-%m-%d %H:%M:%S} {message}", flush=True)


def main() -> None:
    logs = ROOT / "output"
    logs.mkdir(exist_ok=True)
    while True:
        pending = [(c, s) for c, s in PLAN if not complete(c, s)]
        if not pending:
            break
        config, seed = pending[0]
        log_path = logs / f"run-{config}-test-seed{seed}.log"
        start = log_path.stat().st_size if log_path.exists() else 0
        log(f"running {config} seed {seed}")
        with log_path.open("a") as f:
            subprocess.run([PY, "-u", str(ROOT / "experiments" / "run_agent.py"), "--config", config,
                            "--split", "test", "--seed", str(seed), "--concurrency", "2"],
                           stdout=f, stderr=subprocess.STDOUT, cwd=ROOT, check=False)
        new_output = log_path.read_text(errors="replace")[start:]
        if complete(config, seed):
            log(f"{config} seed {seed} complete")
        elif "daily quota exhausted" in new_output:
            wait = seconds_until_reset()
            log(f"daily quota reached; sleeping {wait / 3600:.1f} h until the Pacific midnight reset")
            time.sleep(wait)
        else:
            log("run ended with unfinished tasks (transient errors); retrying in 5 minutes")
            time.sleep(300)
    log("all runs complete; scoring and analysing")
    for script in ("score_runs.py", "analyze.py", "make_tables.py", "make_figures.py", "make_latex_tables.py"):
        subprocess.run([PY, str(ROOT / "experiments" / script)], cwd=ROOT, check=False)
    summary = {f"{c}-seed{s}": json.loads((run_dir(c, s) / "summary.json").read_text()).get("pass_at_1")
               for c, s in PLAN if (run_dir(c, s) / "summary.json").exists()}
    log(f"done: {summary}")


if __name__ == "__main__":
    main()
