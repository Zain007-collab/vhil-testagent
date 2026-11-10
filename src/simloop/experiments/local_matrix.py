"""Reproducible development-only comparison of local AVR agent configurations."""

import hashlib
import json
import os
import platform
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import httpx

from simloop.agents.local_blink import LocalBlinkProvider, MODEL, MODEL_DIGEST, OLLAMA_URL
from simloop.pipeline import run_replay
from simloop.state import TaskSpec

ROOT = Path(__file__).resolve().parents[3]
TASKS = {
    "blink": ROOT / "data/embedbench_samples/case_001_led_blink/spec.json",
    "button": ROOT / "data/embedbench_samples/case_002_button_debounce/spec.json",
}
CONFIGS = {
    "single_shot": (1, False, False),
    "full": (3, True, True),
    "no_repair": (1, True, True),
    "no_knowledge": (3, False, True),
    "no_intention": (3, True, False),
}


def environment_metadata(deno: str) -> dict[str, Any]:
    versions = {}
    for name, command in (
        ("arduino_cli", ["arduino-cli", "version"]),
        ("arduino_cores", ["arduino-cli", "core", "list"]),
        ("deno", [deno, "--version"]),
    ):
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=15, check=True)
        except (OSError, subprocess.SubprocessError) as exc:
            raise RuntimeError(f"Cannot determine {name} version: {exc}") from exc
        versions[name] = result.stdout.strip()
    try:
        with httpx.Client(trust_env=False, timeout=10) as client:
            response = client.get(f"{OLLAMA_URL}/api/version")
            response.raise_for_status()
            ollama = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise RuntimeError(f"Cannot determine local Ollama version: {exc}") from exc
    if not isinstance(ollama, dict) or not isinstance(ollama.get("version"), str):
        raise RuntimeError("Local Ollama returned an invalid version")
    versions["ollama"] = ollama["version"]
    files = (
        "deno.json", "deno.lock", "src/simloop/agents/local_blink.py", "src/simloop/pipeline.py",
        "src/simloop/experiments/local_matrix.py", "src/simloop/harness/compiler.py",
        "src/simloop/harness/avr8js.py", "src/simloop/baselines/baseline_b0.py",
        "src/simloop/harness/avr_verification.py", "src/simloop/harness/avr8js_runner.js",
        "src/simloop/harness/button_evaluation.py", "src/simloop/harness/trace_evaluation.py",
        "src/simloop/agents/knowledge.py", "src/simloop/agents/test_intention.py",
    )
    return {
        "python": sys.version,
        "platform": platform.platform(),
        "tools": versions,
        "source_sha256": {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in files},
    }


def _save(path: Path, report: dict[str, Any]) -> None:
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    os.replace(temp, path)


def summarize(runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    summaries = []
    for scenario in TASKS:
        for config in CONFIGS:
            group = [run for run in runs if run["scenario"] == scenario and run["config"] == config]
            if not group:
                continue
            durations = [run["elapsed_ms"] for run in group]
            summaries.append({
                "scenario": scenario, "config": config, "runs": len(group),
                "bounded_passes": sum(run["status"] == "bounded_pass" for run in group),
                "attempt_limit_reached": sum(run["status"] == "attempt_limit_reached" for run in group),
                "errors": sum(run["status"] == "error" for run in group),
                "other": sum(run["status"] not in ("bounded_pass", "attempt_limit_reached", "error") for run in group),
                "mean_elapsed_ms": statistics.mean(durations),
                "sample_std_elapsed_ms": statistics.stdev(durations) if len(durations) > 1 else None,
            })
    return summaries


def run_matrix(run_dir: Path, *, repeats: int = 3, deno: str = "deno") -> dict[str, Any]:
    if not run_dir.is_dir():
        raise ValueError("run_dir must be an existing directory")
    if repeats < 1:
        raise ValueError("repeats must be at least one")
    report_path = run_dir / "matrix.json"
    if report_path.exists():
        raise FileExistsError(f"Report already exists: {report_path}")
    specs = {name: path.read_bytes() for name, path in TASKS.items()}
    tasks = {name: TaskSpec.model_validate_json(data) for name, data in specs.items()}
    report: dict[str, Any] = {
        "kind": "local_avr_development_matrix",
        "scope": (
            "Exploratory development samples only; no held-out set, no base-paper reproduction; "
            "bounded simulation is not complete correctness. Fixed seed and temperature, not stochastic repeats."
        ),
        "model": MODEL,
        "model_digest": MODEL_DIGEST,
        "environment": environment_metadata(deno),
        "repeats": repeats,
        "task_spec_sha256": {name: hashlib.sha256(data).hexdigest() for name, data in specs.items()},
        "configs": {
            name: {"max_attempts": values[0], "with_knowledge": values[1], "with_intention": values[2]}
            for name, values in CONFIGS.items()
        },
        "status": "running",
        "runs": [],
    }
    _save(report_path, report)
    for scenario, task in tasks.items():
        for config, (max_attempts, knowledge, intention) in CONFIGS.items():
            for repeat in range(1, repeats + 1):
                directory = run_dir / f"{scenario}-{config}-{repeat}"
                directory.mkdir()
                provider = LocalBlinkProvider(task, scenario=scenario, with_knowledge=knowledge, with_intention=intention)
                started = time.monotonic()
                trajectory = run_replay(
                    scenario, provider, directory, max_attempts=max_attempts, deno=deno,
                    kind="local_avr_development_experiment", provider_name="ollama_qwen2_5_coder_3b",
                    scope=report["scope"], candidate_metadata=provider.candidate_metadata,
                    retry_source_compile_errors=True,
                    button_scenario="both" if scenario == "button" else "basic",
                )
                attempts = trajectory["attempts"]
                calls = [a["provider_metadata"] for a in attempts if "model" in a.get("provider_metadata", {})]
                entry = {
                    "scenario": scenario, "config": config, "repeat": repeat,
                    "status": trajectory["status"], "attempts": len(attempts),
                    "elapsed_ms": (time.monotonic() - started) * 1000,
                    "successful_model_calls": len(calls),
                    "prompt_tokens": sum(m["prompt_eval_count"] for m in calls)
                    if all(isinstance(m.get("prompt_eval_count"), int) for m in calls) else None,
                    "output_tokens": sum(m["eval_count"] for m in calls)
                    if all(isinstance(m.get("eval_count"), int) for m in calls) else None,
                    "trajectory": f"{directory.name}/trajectory.json",
                }
                if trajectory.get("error"):
                    entry["error"] = trajectory["error"]
                if attempts:
                    final_attempt = attempts[-1]
                    entry["final_attempt_status"] = final_attempt["status"]
                    if final_attempt["status"] == "behavior_failed":
                        entry["failure_reason"] = final_attempt["result"]["evaluation"]["reason"]
                    elif final_attempt["status"] == "compile_failed":
                        entry["failure_reason"] = final_attempt["build"]["stderr"]
                report["runs"].append(entry)
                _save(report_path, report)
    report["status"] = "incomplete" if any(run["status"] == "error" for run in report["runs"]) else "completed"
    report["summary"] = summarize(report["runs"])
    _save(report_path, report)
    return report
