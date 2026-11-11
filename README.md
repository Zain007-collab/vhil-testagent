# SimLoop — Simulator-in-the-Loop Agents for Embedded Firmware (Phase 2)

**Project G2-02** | *SimLoop: A Simulator-in-the-Loop Multi-Agent System for Self-Verified Embedded Firmware Generation*

| Field | Value |
|-------|-------|
| Base paper | Xu et al., *EmbedAgent: Benchmarking Large Language Models in Embedded System Development*, ICSE 2026, [doi:10.1145/3744916.3787788](https://doi.org/10.1145/3744916.3787788) |
| Benchmark | EmbedBench (126 tasks), Setting 1: Arduino programming with given connections |
| Group Head | Muhammad Zain — Roll No. 23I-0700 |
| Group Member | Muhammad Asif — Roll No. 23I-0648 |
| Supervisor | Meemon Khan |
| Repository | https://github.com/Zain007-collab/vhil-testagent |

## Overview

Given an EmbedBench task (problem statement, parts and wiring), SimLoop writes
Arduino Mega firmware, compiles it, runs it in a circuit simulator against
acceptance tests it derives from the problem statement, and repairs it from
the observed failures. Each of the three research gaps has a component that
can be switched off:

| Gap | Component | Switch |
|---|---|---|
| 1. Simulator-in-the-loop repair | compile + simulate + repair loop (`src/simloop/agents/embedbench_agent.py`) | `repair` |
| 2. Test intention (and false-green risk) | acceptance tests generated from the problem text only (`src/simloop/agents/intention.py`) | `intention` |
| 3. Version-pinned knowledge grounding | curated notes for the parts in the circuit (`src/simloop/agents/component_knowledge.py`) | `knowledge` |

The base paper scores programs in the Wokwi simulator with test scripts that
are not public. This repository therefore includes **vHIL**, a sandboxed
native simulator for the Arduino Mega and the nine EmbedBench parts, and
**reconstructed hidden tests** calibrated against the base paper's released
Wokwi verdicts (1,265 programs from 10 models plus a retrieval variant).
Cross-validated on models not used for fitting, the evaluator agrees with
Wokwi on 89.5% of test cases and 88.8% of task pass/fail verdicts.

## Architecture

```mermaid
flowchart LR
    subgraph Agent["SimLoop agent (switchable components)"]
      P[EmbedBench task:<br/>problem, parts, wiring] --> I["Gap 2: test intention<br/>LLM writes acceptance tests"]
      P --> G["Generator<br/>base-paper prompt"]
      K["Gap 3: component knowledge<br/>pinned notes per part"] --> G
      G --> C[vHIL build<br/>policy check + compile]
      C -->|compiler errors| R["Gap 1: repair<br/>LLM fixes from feedback"]
      C --> S[Sandboxed vHIL run<br/>agent's own tests]
      I --> S
      S -->|observed vs expected| R
      R --> C
    end
    S -->|final program| H[Hidden evaluation<br/>calibrated scenarios]
    W[(Base paper's released<br/>programs + Wokwi verdicts)] -.calibrate and validate.-> H
    H --> M[pass@1, per-test verdicts,<br/>trajectories, tokens, latency]
```

The agent never sees the hidden evaluation scenarios: its verification uses
only the tests it derived itself, so self-reported success can differ from
hidden-test success (the false-green rate, Gap 2).

### vHIL simulator

Firmware is compiled natively against an Arduino Mega API layer
(`src/simloop/vhil/runtime/`) and driven in virtual time over a lock-step
protocol. Each API call charges its approximate AVR execution time, so
polling loops advance. Wiring is resolved from the Wokwi diagram
(`src/simloop/vhil/netlist.py`), including chained 74HC595 shift registers.
Pushbuttons bounce like Wokwi's, and button clicks last 0.15 s like the base
paper's test bot. Because generated code runs natively, every build passes a
source policy and every run is confined by `sandbox-exec` (deny by default)
and resource limits (`src/simloop/vhil/sandbox.py`).

## Changes since Phase 1

| Change | Reason |
|---|---|
| Evaluation on EmbedBench Setting 1 with a fixed 26/100 development/test split (`data/splits/embedbench-v1.json`) instead of three hand-written samples | Phase 2 requires the base paper's data and metric (pass@1). |
| vHIL simulator with reconstructed, calibrated tests instead of Wokwi | Wokwi's test scripts are not public and the Wokwi API was not available; agreement with Wokwi is measured and reported. |
| Gemini 3.5 Flash-Lite (free tier) instead of Claude Sonnet | No paid API budget. DeepSeek had no balance, Ollama could not be installed here, and Gemma 4 31B failed most requests during the run window (see `docs/devlog.md`). |
| Test intentions and knowledge now feed generation and repair | In Phase 1 they ran after the baseline and did not affect it. |
| Earlier Arduino Uno / AVR8js tooling moved to `docs/avr8js-workflow.md` | Kept for reference; not used for the reported results. |

The base paper and the three research gaps are unchanged.

## Repository structure

```
src/simloop/
  agents/       embedbench_agent.py (pipeline), intention.py (Gap 2),
                component_knowledge.py (Gap 3), gemini.py (LLM client)
  embedbench/   dataset + base-paper prompt, scenarios, calibration, evaluation
  vhil/         native simulator: runtime (C++), Arduino API, netlist, sandbox
  harness/, baselines/, pipeline.py   Phase 1 baseline and earlier AVR tooling
data/embedbench/  pinned EmbedBench copy and calibrated scenarios.json
data/splits/      fixed development/test split
experiments/      scripts for calibration and E1-E6
results/          evaluator agreement, E2, runs (trajectories), tables
docs/             development log, earlier AVR8js workflow
tests/            deterministic and simulator tests
```

## Installation

Requires Python 3.10+ (3.11 used), a C++ compiler (`c++`/clang or g++), and
macOS for `sandbox-exec`. On other systems runs need
`VHIL_ALLOW_UNSANDBOXED=1`, which keeps only resource limits; use a container
in that case.

```bash
python3.11 -m venv .venv          # or: uv venv --python 3.11 .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest                  # deterministic and simulator tests
```

## Configuration and environment variables

| Variable | Used by | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | agent runs | Google AI Studio key. Use a project without billing to stay on the free tier. |
| `VHIL_ALLOW_UNSANDBOXED` | simulator | Set to `1` to run without `sandbox-exec` (not recommended). |
| `VHIL_CXX` | simulator | C++ compiler to use (default: `c++`). |
| `ANTHROPIC_API_KEY`, `WOKWI_API_KEY` | Phase 1 `run.py` only | Live mode of the Phase 1 baseline, which is disabled. |

Copy `.env.example` to `.env` (or any `*.env` file; all are Git-ignored) and
load it with `set -a; source .env; set +a`. Model settings are recorded in
every run's `run.json` (model, temperature 0, seed, output limit).

## Running the system

```bash
# Run the full agent on one task and score it with the hidden tests
python experiments/run_agent.py --config full --tasks 7 --run-name demo
python experiments/score_runs.py demo
```

Configurations: `single_shot` (base-paper prompt, one call), `full`,
`no_repair`, `no_intention`, `no_knowledge`. Each task writes a gzipped
trajectory with every prompt, response, model reasoning, verification run,
token count and latency to `results/runs/<run>/trajectories/`.

## Reproducing the experiments

| Experiment | Command | Output |
|---|---|---|
| Evaluator calibration and validity | `python experiments/calibrate_evaluator.py` | `data/embedbench/scenarios.json`, `results/evaluator_agreement.json` |
| E1 Baseline B0 (single-shot) | `python experiments/run_agent.py --config single_shot --split test` | `results/runs/single_shot-test-seed42/` |
| E2 Base paper on our data | `python experiments/e2_base_paper.py` | `results/e2/e2_base_paper.{json,csv}` |
| E3 Full system | `python experiments/run_agent.py --config full --split test` | `results/runs/full-test-seed42/` |
| E4 Gap-wise tests, E5 ablations | `run_agent.py --config no_repair|no_intention|no_knowledge --split test`, then `python experiments/analyze.py` | `results/analysis_test.json` |
| E6 Efficiency and reliability | `python experiments/analyze.py` | `results/runs_test.csv`, `results/analysis_test.json` |
| Scoring and tables | `python experiments/score_runs.py && python experiments/make_tables.py` | `results/runs/*/summary.json`, `results/tables_test.md` |

All agent runs in one command, paced around the free tier's daily quota (waits for the reset and resumes; keep the machine awake, e.g. with `caffeinate -i` on macOS):

```bash
caffeinate -i python experiments/run_all.py
```

Repeated runs use `--seed 43`, `--seed 44`. Runs resume after interruption.
Calibration downloads the base paper's released outputs at commit
`877bae6` into `data/base_paper/` (Git-ignored; hashes are recorded) and
takes about 20 minutes on 6 cores.

## Results

**Status (2026-11-11):** E1, E2 and the evaluator validation are complete.
E3-E6 are running with `experiments/run_all.py`, which is paced by the free
tier's limit of 500 requests per day; it regenerates `results/tables_test.md`
and `results/figures/` when the runs finish. All numbers below are read from
files in `results/`.

### Evaluator validity

Leave-one-model-out agreement of the reconstructed tests with the base paper's
Wokwi verdicts (`results/evaluator_agreement.json`): **89.5%** of 4,711 test
cases and **88.8%** of 1,234 task verdicts, with 69 false passes and 69 false
fails. Per-model figures are in `results/tables_test.md`;
`results/figures/evaluator_agreement.pdf` plots them.

### E2: base paper on our test split

pass@1 (%) on the 100 test tasks for programs released by the base paper
(single-shot, greedy). The Wokwi column uses the paper's released verdicts
(taken, not reproduced); the vHIL column re-scores the same programs with our
evaluator (`results/e2/e2_base_paper.csv`).

| Model | Paper Table 4 (all 126) | Wokwi, test split | vHIL, test split | Cohen's κ |
|---|---|---|---|---|
| DeepSeek-R1 + retrieval | 65.1 | 65.0 | 63.0 | 0.70 |
| DeepSeek-R1 | 55.6 | 58.0 | 53.0 | 0.64 |
| Claude 3.7 Sonnet | 48.4 | 50.0 | 49.0 | 0.70 |
| o3-mini | 47.6 | 44.0 | 47.0 | 0.69 |
| QwQ-32B | 39.7 | 40.0 | 43.0 | 0.80 |
| DeepSeek-V3 | 37.3 | 38.0 | 38.0 | 0.79 |
| DeepSeek-R1-Distill-Llama-70B | 35.7 | 35.0 | 36.0 | 0.85 |
| Llama-3.3-70B | 32.5 | 33.0 | 31.0 | 0.86 |
| DeepSeek-R1-Distill-Qwen-32B | 27.0 | 30.0 | 32.0 | 0.79 |
| Qwen2.5-32B | 25.4 | 28.0 | 34.0 | 0.80 |
| StarCoder2-15B | 11.1 | 10.0 | 14.0 | 0.79 |

### E1: Baseline B0 (single-shot, base-paper prompt, Gemini 3.5 Flash-Lite)

`results/runs/single_shot-test-seed42/summary.json`: **48/100 pass@1**,
56.9% of hidden test cases passed, 94% of programs compiled; one LLM call per
task, on average 1,379 prompt and 1,138 output tokens and 33 s of model
latency (including retries).

### Gap-resolution table

| Gap | Method / component | Metric | Base paper result | Our result | Addressed? |
|---|---|---|---|---|---|
| Gap 1: simulator-in-the-loop repair | compile + run own tests in vHIL, repair from feedback (`repair`) | pass@1, hidden tests, 100 test tasks | single-shot only: DeepSeek-R1 58%, DeepSeek-V3 38% (Wokwi, test split, taken) | E1 single-shot 48%; full system: pending (E3/E4) | pending |
| Gap 2: test intention, false greens | acceptance tests generated from the problem text (`intention`) | false-green rate; mutation score of generated tests | no agent-side verification | pending (E4) | pending |
| Gap 3: knowledge grounding | pinned notes for the circuit's parts (`knowledge`) | pass@1 with vs without | DeepSeek-R1 58% to 65% with retrieved examples (Wokwi, test split, taken) | pending (E4/E5) | pending |

The table is completed from `results/tables_test.md` when E3-E6 finish.

## Limitations

- vHIL is not Wokwi: `int` is 32-bit (16-bit on AVR), `double` is 64-bit,
  and register-level AVR code is unsupported. Its verdicts disagree with
  Wokwi on about 1 in 9 tasks, in both directions equally.
- The hidden tests are reconstructions fitted to the base paper's verdicts;
  four checks could not be placed.
- Results use one free model (Gemini 3.5 Flash-Lite) and are not directly
  comparable to the base paper's models; E2 compares on the same tasks.
- Native execution relies on the sandbox for safety; run on macOS or in a
  container.

## Earlier work

- Phase 1 baseline CLI (mock mode only): `python run.py --eval --baseline b0 --mock`.
- Arduino Uno / AVR8js tools and the first local-model experiments:
  [docs/avr8js-workflow.md](docs/avr8js-workflow.md).
- Development history with measured effects: [docs/devlog.md](docs/devlog.md).

## Team (Phase 1 division of work)

* **Muhammad Zain (`23I-0700`)**: project architecture and configuration; Pydantic state contracts (`src/simloop/state.py`); simulation runner and compiler interface (`src/simloop/harness/`); Baseline B0 (`src/simloop/baselines/`).
* **Muhammad Asif (`23I-0648`)**: Test Intention Agent (`src/simloop/agents/test_intention.py`); Knowledge Retrieval Agent (`src/simloop/agents/knowledge.py`); mutant generator (`src/simloop/harness/mutant_generator.py`); `case_003_seven_segment`.

## Licence and data

EmbedBench is labelled Apache-2.0 on its dataset card. The base-paper prompt
in `src/simloop/embedbench/base_prompt.py` is copied verbatim from the
EmbedAgent repository for reproduction, with attribution.
