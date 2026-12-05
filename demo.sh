#!/usr/bin/env bash
# SimLoop Live Demo – Phase 3 Viva
# Runs the full SimLoop agent on a single development task and shows every
# step: code generation, vHIL compilation, simulation, repair loop, and final
# oracle evaluation.
#
# Usage:
#   ./demo.sh [TASK_ID]
#
# TASK_ID defaults to 29 (LED bar-graph controller, 10-segment display,
# 3 potentiometers — compact, visually clear, good for live explanation).
# Any development-split task ID works (7 16 22 29 35 36 44 48 52 57 …).
#
# Prerequisites:
#   .venv-phase2/  created with:  python3.11 -m venv .venv-phase2
#                                  .venv-phase2/bin/pip install -e ".[dev]"
#   .env           contains:       GEMINI_API_KEY=<your key>
#
# The script will:
#   1. Print the task description so the audience can read the brief.
#   2. Run the SimLoop agent (config=full, seed=42) with live progress output.
#   3. After the run, pretty-print the agent's trajectory summary.
#   4. Apply the hidden oracle evaluator and print the final pass/fail verdict.
#
# Estimated wall time: 30–90 s (1–3 LLM calls, rate-limited to 15 req/min).

set -euo pipefail

TASK_ID="${1:-29}"
VENV=".venv-phase2"
DEMO_RUN="demo-task${TASK_ID}"
RESULTS_DIR="results/runs/${DEMO_RUN}"

# ── 0. Activate venv and load API key ─────────────────────────────────────
if [[ ! -d "$VENV" ]]; then
  echo "ERROR: virtualenv '$VENV' not found."
  echo "       Run:  python3.11 -m venv $VENV && $VENV/bin/pip install -e '.[dev]'"
  exit 1
fi
# shellcheck source=/dev/null
source "$VENV/bin/activate"

if [[ -f .env ]]; then
  # export only GEMINI_API_KEY; ignore other .env lines
  GEMINI_API_KEY="$(grep -E '^GEMINI_API_KEY=' .env | head -1 | cut -d= -f2-)"
  export GEMINI_API_KEY
fi
if [[ -z "${GEMINI_API_KEY:-}" ]]; then
  echo "ERROR: GEMINI_API_KEY is not set."
  echo "       Either export it or add it to .env"
  exit 1
fi

# ── 1. Show task description ───────────────────────────────────────────────
echo ""
echo "════════════════════════════════════════════════════════════════"
echo "  SimLoop Demo — Task ${TASK_ID}"
echo "════════════════════════════════════════════════════════════════"
echo ""
PYTHONPATH=src python3 - <<PYEOF
import sys
sys.path.insert(0, "src")
from simloop.embedbench.dataset import load_tasks
t = load_tasks()[${TASK_ID}]
# Print problem statement (truncated to 60 chars/line for readability)
import textwrap
print(textwrap.fill(t.problem.strip(), width=72))
PYEOF
echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo ""

# ── 2. Run agent ───────────────────────────────────────────────────────────
# Delete any previous demo run so we always see a fresh trace.
rm -rf "$RESULTS_DIR"

echo "[SimLoop] Starting agent (config=full, seed=42)…"
echo ""
PYTHONPATH=src python3 experiments/run_agent.py \
  --config full \
  --split development \
  --seed 42 \
  --tasks "${TASK_ID}" \
  --concurrency 1 \
  --run-name "${DEMO_RUN}"

# ── 3. Show agent stats ────────────────────────────────────────────────────
echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "[SimLoop] Agent statistics"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
PYTHONPATH=src python3 - <<PYEOF
import json, pathlib, textwrap
task_file = pathlib.Path("${RESULTS_DIR}/tasks/task_${TASK_ID}.json")
# pad to 3 digits
import re
# find the actual file
files = list(pathlib.Path("${RESULTS_DIR}/tasks").glob("task_*.json"))
if not files:
    print("No task file found.")
else:
    d = json.load(open(files[0]))
    print(f"  LLM calls      : {d['llm_calls']}")
    print(f"  Repair attempts: {d['attempts']}")
    print(f"  Compiled       : {d.get('final_compiled', '?')}")
    print(f"  Self-verified  : {d.get('self_verified', '?')}")
    print(f"  Wall time      : {d.get('wall_s', '?'):.1f} s")
    print(f"  Prompt tokens  : {d.get('prompt_tokens', '?')}")
    print(f"  Output tokens  : {d.get('output_tokens', '?')}")
    print()
    print("  Generated firmware (first 20 lines):")
    for i, line in enumerate(d['final_code'].splitlines()):
        if i >= 20:
            print("  ...")
            break
        print(f"  {line}")
PYEOF

# ── 4. Oracle evaluation ───────────────────────────────────────────────────
echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "[SimLoop] Running hidden oracle evaluator…"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
PYTHONPATH=src python3 experiments/score_runs.py \
  "${DEMO_RUN}" 2>/dev/null || \
PYTHONPATH=src python3 - <<PYEOF
# Fallback: read the hidden field that was written by run_agent via score_runs
import json, pathlib, sys
files = list(pathlib.Path("${RESULTS_DIR}/tasks").glob("task_*.json"))
if not files:
    print("No result file found.")
    sys.exit(1)
d = json.load(open(files[0]))
h = d.get("hidden")
if isinstance(h, dict):
    status = h.get("status", "unknown")
    msg = h.get("msg", [])
    cases_pass = sum(1 for x in msg if x == 1) if isinstance(msg, list) else "?"
    total_cases = len(msg) if isinstance(msg, list) else "?"
    print(f"  Oracle verdict : {status.upper()}")
    print(f"  Cases passed   : {cases_pass}/{total_cases}")
    if status == "pass":
        print()
        print("  ✓  TASK PASSED — SimLoop generated a correct firmware on this task.")
    else:
        print()
        print("  ✗  TASK FAILED — see failure details above.")
else:
    print("  Oracle result not yet available (run score_runs.py separately).")
PYEOF

echo ""
echo "════════════════════════════════════════════════════════════════"
echo "  Demo complete."
echo "  Full trajectory: ${RESULTS_DIR}/trajectories/"
echo "  Task result    : ${RESULTS_DIR}/tasks/"
echo "════════════════════════════════════════════════════════════════"
echo ""
