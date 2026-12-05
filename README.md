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

---

## Team Contributions & Work Division

* **Muhammad Zain (`23I-0700`)**:
  - Project architecture, configuration, and dependencies setup.
  - Strongly-typed Pydantic state contracts (`src/simloop/state.py`).
  - Wokwi simulation runner & compiler interface (`src/simloop/harness/`).
  - Baseline B0 single-shot LLM prompt and evaluation harness (`src/simloop/baselines/`).

* **Muhammad Asif (`23I-0648`)**:
  - Test Intention Agent (`src/simloop/agents/test_intention.py`) for Gap 2 intention-based testing.
  - Knowledge Retrieval Agent (`src/simloop/agents/knowledge.py`) with version-pinned ESP-IDF & AVR docs for Gap 3.
  - Firmware Mutant Generator (`src/simloop/harness/mutant_generator.py`) implementing 5 mutation operators.
  - Additional EmbedBench task specification (`case_003_seven_segment`).

---

## Repository Structure

```
vhil-testagent/
├── config/settings.yaml              # Model, Wokwi, compiler, and budget config
├── data/embedbench_samples/          # EmbedBench task cases
│   ├── case_001_led_blink/           # ATmega328P LED blink
│   ├── case_002_button_debounce/     # ATmega328P Button debounce
│   └── case_003_seven_segment/       # ESP32 7-segment decimal counter
├── src/simloop/
│   ├── state.py                      # Typed Pydantic state contracts (Section B.8)
│   ├── harness/
│   │   ├── compiler.py               # Cross-compiler wrapper + explicit mock mode
│   │   ├── wokwi_runner.py           # Wokwi simulation runner + mock mode
│   │   ├── avr8js.py                 # Local AVR simulator adapter
│   │   ├── avr8js_runner.js          # AVR8js execution and GPIO capture
│   │   ├── trace_evaluation.py       # Observed GPIO blink timing evaluation
│   │   └── mutant_generator.py       # 5 mutation operators for false-green testing
│   ├── baselines/
│   │   └── baseline_b0.py            # Baseline B0: single-shot LLM + eval
│   └── agents/
│       ├── test_intention.py         # Test Intention Agent (Gap 2)
│       └── knowledge.py              # Knowledge Retrieval Agent (Gap 3)
├── run.py                            # Baseline CLI entry point
├── verify_blink.py                   # Local real-firmware blink verification
├── verify_button.py                  # Local button stimulus verification
├── run_avr_smoke.py                  # Combined bounded reference/mutant checks
├── replay_avr.py                     # Local bounded candidate replay
├── tests/                            # Deterministic component tests
└── docs/devlog.md                    # Phase 2 development log
```

---

## Setup & Quickstart

### Prerequisites
- Python 3.10+
- API keys are not needed for offline mock runs. Live execution is not yet
  implemented; see the limitation below.

### Install dependencies

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

The project requires Python 3.10 or newer. To configure optional live API
access, copy `.env.example` to `.env`, add your keys, and load it in the current
shell with `set -a; source .env; set +a`. Do not commit `.env` or real keys.

### Tests

```bash
python -m pytest
```

Phase 2 iterations and their measured effects are recorded in
[docs/devlog.md](docs/devlog.md).

### First 20 EmbedBench development cases

The checksum-pinned upstream dataset and fixed split are described by
`data/splits/embedbench-v1.json`. The first 20 sorted development IDs are
`7, 16, 22, 29, 35, 36, 44, 48, 52, 57, 59, 60, 74, 76, 77, 82, 86,
93, 98, 101`. Their descriptions say Uno but their diagrams specify Mega.
The audit compiles for the diagram-specified board and records the mismatch;
this is an explicit choice, not a resolution of the inconsistency.

With Arduino CLI, AVR core `arduino:avr@1.8.6`, and the pinned dataset
available locally, install the reference sketches' Servo dependency and run:

```bash
arduino-cli lib install 'Servo@1.2.2'
mkdir -p output
python audit_embedbench_development.py --dataset /path/to/embedbench.json \
  --output-dir output --compile-reference
```

In the recorded local audit, all 20 reference sketches compiled for Mega.
Before installing Servo, 11 compiled and nine failed due to the missing
library. **Compilation is not a behavioral test:** none of these 20 tasks has
a complete validated Mega circuit and benchmark-test adapter. Seven cases
(7, 16, 22, 29, 35, 36 and 44) now have limited experimental checks described
below; the other 13 have no behavioral adapter. ESP32 is not supported by the
local AVR8js checks.

The local Ollama model described below can generate a development-case sketch
and attempt compiler-feedback repairs:

```bash
python run_embedbench_compile.py --dataset /path/to/embedbench.json \
  --case-id 7 --output-dir output --max-attempts 3
```

The command only accepts IDs from those first 20 development cases. It does
not send the reference implementation or benchmark tests to the model.
Results and build artifacts are saved under `output/`; `compiled_unverified`
means the sketch compiled, **not** that it satisfies the task. Missing
libraries, model failures, and other tool errors are reported explicitly.
This exploratory compile-only path is not a held-out evaluation or E1–E6.

#### Experimental bounded Mega checks

The separate case 7 verifier compiles a candidate for the diagram-specified
Mega, then runs the five provided static potentiometer endpoint combinations
locally. Each starts from reset, applies fixed analog values to A3–A5, and
measures pin 2 during 50–100 ms. It considers at most 1% high time off and at
least 99% high time on, and rejects an undefined pin state. Results, source
hash and firmware artifacts are saved under `output/`.

```bash
python verify_embedbench_case7.py --dataset /path/to/embedbench.json \
  --sketch /path/to/sketch.ino --output-dir output --deno /path/to/deno \
  --with-intermediate --with-transitions
```

In the local run the reference passed all five checks; the earlier
Servo-based generated sketch failed all five. A separate intermediate-PWM
check adds six static brightness combinations; the transition option adds
four 50 ms observation windows after changing inputs. These are additional
checks derived from the description, not additional upstream benchmark tests.
Several wrong-firmware controls exercise the implementation.
These are **bounded observations, not proof of task correctness**. In
particular, the five benchmark tests use only endpoint settings; startup and
the full brightness range are not verified. The AVR8js Mega configuration models only the peripherals
needed for these experiments; it is not a general Mega or electrical circuit
simulator. Firmware using other unmodeled peripherals can behave differently
from real hardware. Timer 1, 2 and 4 output and interrupt use explicitly
stop the experimental Mega runner; other unsupported hardware is not
exhaustively detected. The Uno-description/Mega-diagram conflict remains open.

Other adapters use the following intentionally narrow checks:

| Case | Experimental observations |
|---|---|
| 16 | Three 60 ms button presses, four point samples, two cascaded 74HC595s and common-anode displays |
| 22 | Three static RGB endpoint states; optional intermediate brightness and a separate 50 ms-settle transition sequence |
| 29 | Three static bar-graph states; optional intermediate section-count checks |
| 35, 36 | One timed potentiometer/display sequence; optional intermediate display checks |
| 44 | One chosen 0.5-second-per-state sequence; optional intermediate display and bar check |

These are not full task or circuit checks. The case 22 static states do not
replay its benchmark timestamps; its transition sequence is an additional
test. Case 44's tests all list time 0.5, so the sequence explicitly interprets
that as a 0.5-second wait per state rather than claiming the original timing
is unambiguous. For case 16, press duration and sample times are chosen by
this adapter, not given by the dataset. Point samples may miss transient
faults. The documentation for
[Wokwi's seven-segment part](https://raw.githubusercontent.com/wokwi/wokwi-docs/main/docs/parts/wokwi-7segment.md)
and [74HC595](https://raw.githubusercontent.com/wokwi/wokwi-docs/main/docs/parts/wokwi-74hc595.md)
informs the display model. Shift register outputs remain unknown until all
eight bits have been clocked in; no Wokwi cloud simulation is used.

Run all seven reference checks locally:

```bash
python audit_embedbench_behavior.py --dataset /path/to/embedbench.json \
  --output-dir output --deno /path/to/deno
```

In the recorded development run six reference sketches passed their
respective bounded checks; case 44 failed because its reference lights all
10 bar-graph LEDs at maximum while the task and test expect nine. The audit
returns a nonzero exit status if any case fails or has a tool error. The
counts are not benchmark pass rates, E1–E6 results, or hardware validation.
Individual sketch-verification commands are `verify_embedbench_case16.py`,
`verify_embedbench_case22.py`, `verify_embedbench_case29.py`,
`verify_embedbench_shift_pots.py`, and `verify_embedbench_case44.py`; use
`--help` for options.

For case 7, a separate local-model workflow can use these bounded observations
as repair feedback:

```bash
python run_embedbench_case7_agent.py --dataset /path/to/embedbench.json \
  --output-dir output --deno /path/to/deno --max-attempts 3
```

It optionally accepts `--initial-sketch`; the initial sketch counts as the
first attempt. One locally generated candidate passed eleven static and four
transition windows on its first attempt, while two earlier repair trials
starting from the Servo-based sketch reached the attempt limit.
This is development-only evidence and is not proof of general correctness.

---

## Running the CLI

### 1. Single Task — Offline Mock Mode (No API keys required)

```bash
python run.py --task case_001_led_blink --baseline b0 --mock
```

### 2. Single Task with Test Intention & Knowledge Agents (Gaps 2 & 3)

```bash
python run.py --task case_003_seven_segment --baseline b0 --mock --with-intentions --with-knowledge
```

### 3. Evaluate All Sample Tasks

```bash
python run.py --eval --baseline b0 --mock
```

### Live execution status

Live LLM/Wokwi execution through `run.py` is not yet available. Without `--mock`, the CLI reports missing
API keys or this limitation rather than silently substituting mock results.
The mock compiler and simulator use simple source-text heuristics, not real
compilation or hardware simulation. Mock passes and token counts are smoke-test
outputs, not evidence of firmware correctness or actual LLM usage.

The optional intention and knowledge flags currently populate state **after**
the baseline run; they do not yet affect generation or verification.
Knowledge is a locally curated table labelled with SDK versions, not a live
documentation lookup. AVR, ESP32 and RP2040 have entries; unsupported
platforms produce an explicit error rather than receiving AVR guidance.
The AVR button debounce snippet assumes an active-low `INPUT_PULLUP` button
and requires a user-provided action at the confirmed-press marker. It was
compiled and tested against the two bounded button scenarios below; this does
not validate every snippet, SDK version, or possible button timing.

The separate local AVR8js workflow described below runs real compiled AVR
instructions and has an experimental local-model agent, but is not connected
to `run.py`. The
[official Wokwi CLI](https://github.com/wokwi/wokwi-cli) documents a
`wokwi.toml` project and `WOKWI_CLI_TOKEN`; this project does not yet implement
or validate that integration.

### Real AVR compiler harness (experimental)

The compiler harness can invoke Arduino CLI for Arduino Uno and Mega AVR
sketches and preserve HEX and ELF files in a unique directory under a
caller-supplied existing `work_dir`. Other platforms, including ESP32, are not supported by this
build path. Install [Arduino CLI](https://arduino.github.io/arduino-cli/latest/installation/)
and the pinned AVR core:

```bash
arduino-cli core update-index
arduino-cli core install arduino:avr@1.8.6
SIMLOOP_TEST_ARDUINO=1 PYTHONPATH=src python -m pytest -q tests/test_compiler.py
```

On Apple Silicon, the AVR toolchain distributed with this core may require
Rosetta 2. With Rosetta 2, Arduino CLI 1.6.0 and AVR core 1.8.6, the two
included AVR reference sketches compiled successfully in integration tests.
A missing or incompatible toolchain is reported as a build error.

### Local AVR8js blink verification

This opt-in workflow uses [Deno](https://deno.com/) and pinned AVR8js 0.21.1
to execute compiled ATmega328P firmware locally. It is an AVR CPU/peripheral
simulation, **not** the complete Wokwi circuit simulator. Install Deno and
Arduino CLI as above, ensure both are on `PATH`, then run:

```bash
deno install --entrypoint src/simloop/harness/avr8js_runner.js
mkdir -p output
python verify_blink.py \
  --sketch data/embedbench_samples/case_001_led_blink/golden_sketch.ino \
  --output-dir output
SIMLOOP_TEST_AVR8JS=1 SIMLOOP_TEST_ARDUINO=1 PYTHONPATH=src python -m pytest -q
```

The verifier checks pin 13 after a 100 ms startup exclusion for three or more
consecutive 500 ms intervals with a 50 ms tolerance during a 2.5 s run. It
returns a nonzero exit status for a failing observation, and writes the GPIO
trace, verdict, and build details to `blink-result.json` alongside the firmware
artifacts. `output/` is ignored by Git; preserve selected results deliberately
for reproducibility. This finite check cannot establish indefinite behavior,
the complete task specification, circuit wiring, or ESP32
behavior. It is not an E1–E6 experiment or a base-paper comparison.

For an explicitly different timing requirement, set the bounded check's
intention directly, for example:

```bash
python verify_blink.py --sketch path/to/sketch.ino --output-dir output \
  --dwell-ms 250 --tolerance-ms 20
```

The result records the chosen dwell, tolerance, pin, observation window and
minimum interval count under `blink_intention`. These values are provided by
the caller, not extracted or validated from natural language. The simulation
window and observed pin remain fixed; if too few intervals occur, the check
fails. Choosing an inappropriate intention can produce a misleading verdict
for the actual task. The replay and repair workflows still use the default
500 ms intention; the blink repair itself is hard-coded to 500 ms.

The button sample can also be exercised locally:

```bash
python verify_button.py \
  --sketch data/embedbench_samples/case_002_button_debounce/golden_sketch.ino \
  --output-dir output
```

In the 1.5 s scenario, the runner drives pin 2 high when released and low
when pressed. It applies two isolated 20 ms low pulses and then two 200 ms
presses. The check expects the short pulses not to toggle pin 13 and each
long press to toggle it once, between 45 and 120 ms after the press starts.
`button-result.json` records applied stimuli, output transitions, and verdict.
This tests only that particular stimulus sequence; it does not prove a 50 ms
minimum across all pulse widths, verify actual circuit wiring, release-bounce
behavior, or check the source-level `millis()`/nonblocking requirements.

A separate, opt-in release-bounce scenario is available:

```bash
python verify_button.py \
  --sketch data/embedbench_samples/case_002_button_debounce/golden_sketch.ino \
  --output-dir output --scenario release_bounce
```

It applies one 49 ms low pulse, followed by two long presses; after the first
press the input returns high for only 10 ms and then low for 70 ms before
settling high. The check expects the short pulse and the unstable release not
to cause toggles, and the two long presses to produce one toggle each. As
with the basic scenario, a toggle 45–120 ms after each press is accepted; this
is not a precise proof of a minimum 50 ms debounce threshold. The included
reference sketch **fails** this extra scenario: it toggles three times because
the unstable release is treated as another press. A nonblocking implementation
that waits for a stable release passed the scenario in tests. One simulated
sequence cannot establish correctness for all bounce patterns or hardware.
The default `basic` scenario, smoke test and replay workflow are unchanged.

To run both reference sketches and the generated debounce-removal mutant as
one reproducible smoke check:

```bash
python run_avr_smoke.py --output-dir output
```

It writes a unique `avr-smoke-*/report.json` with source hashes, build details,
observed traces, verdicts, and expected outcomes. A build or simulator error is
reported as an error, not counted as a detected mutant. This workflow uses
reference sketches and is **not** the agent pipeline, an E1–E6 experiment, or
a full evaluation of either specification. Unsupported scenarios fail rather
than falling back to mock checks.

### Exploratory blink mutation checks

The development-only experiment compiles and simulates the blink reference
and mutations generated from it:

```bash
mkdir -p output
python experiment_blink_mutations.py \
  --sketch data/embedbench_samples/case_001_led_blink/golden_sketch.ino \
  --output-dir output
```

Its unique `blink-mutations-*/report.json` records sources and hashes, trace,
verdict and elapsed time per candidate, plus counts of behavioral failures,
passes and tool errors. Errors are not counted as behavioral failures. A
failing reference or any tool error makes the run incomplete and exits
nonzero. Generated mutants are not automatically established as valid,
non-equivalent faults. Results in `output/` are local and ignored by Git;
inspect sources and paths before deliberately sharing results.

This is an exploratory development check of one sample, not a held-out test
set, a mutation score for a representative benchmark, or an E1–E6 result.
The sample has already informed development and must not be used as an
untouched test set.

### Replay supplied drafts with simulator feedback

The following command verifies locally supplied candidates in order and stops
when one passes the chosen bounded scenario or the attempt limit is reached:

```bash
python replay_avr.py --scenario blink \
  --candidate path/to/first.ino --candidate path/to/revised.ino \
  --output-dir output --max-attempts 3
```

Use `--scenario button` for the fixed button scenario. The saved
`avr-replay-*/trajectory.json` contains each candidate, hash, prior feedback,
build result and simulated trace; it may contain source code, so review it
before sharing. The verifier passes behavioral feedback to the candidate
provider; the supplied file-replay provider ignores it and does not generate
or modify code. Compile/tool errors stop the run explicitly. A bounded pass
is not full task correctness, and this is not yet a complete agentic repair
system. The intention and knowledge agents are not connected to this workflow.

### Automatic local blink timing repair

For the same bounded blink scenario, an opt-in deterministic provider can
attempt one repair after an observed dwell-interval failure:

```bash
python repair_blink.py --sketch path/to/fast-blink.ino --output-dir output
```

It replaces the arguments of exactly two identical standalone literal
`delay(...)` statements with 500 ms, then recompiles and verifies the result.
Other feedback or unsupported source patterns exhaust the provider without
claiming success; compiler and simulator errors stop the run. The matching
is textual, not a C++ parser: inspect the generated sketch, especially if it
contains comments, macros, or conditional compilation. The two-attempt
`avr-repair-*/trajectory.json` records sources, actions, feedback, build
results and traces and may contain private source code. This is a narrow,
hard-coded local repair demonstration, not an LLM agent, a general repair
system, full specification verification, or an E1–E6 experiment.

### Local-model AVR generation and repair

The opt-in local-model workflow targets only the included Uno blink and button samples.
It sends prompts and source only to the loopback address `127.0.0.1:11485`.
Install Ollama and its `qwen2.5-coder:3b` model, then run a local server:

```bash
# macOS with Homebrew
brew install ollama
OLLAMA_HOST=127.0.0.1:11485 OLLAMA_NO_CLOUD=1 ollama serve
```

In another terminal:

```bash
OLLAMA_HOST=127.0.0.1:11485 ollama pull qwen2.5-coder:3b
mkdir -p output
python run_local_blink_agent.py --output-dir output --with-intention --with-knowledge
python run_local_blink_agent.py --scenario button --output-dir output --with-intention --with-knowledge
```

The provider checks the installed model digest before sending prompts:
`f72c60cabf6237b07f6e632b2c48d533cef25eda2efbd34bed21c5e9c01e6225`.
If the tag points to another digest, it fails rather than silently changing
the model. The two flags independently add the scenario-specific intention
and curated AVR knowledge to the model prompt; they are off by default.
`--max-attempts 1` disables retries. To start from an existing sketch instead
of model generation, add `--initial-sketch path/to/sketch.ino`.

The loop compiles and simulates each candidate, then supplies behavior
feedback or recognized sketch-local compiler diagnostics for another model
attempt. Tool failures and compiler errors without recognized source
diagnostics stop the run; existing replay behavior is unchanged. The saved
trajectory includes prompts, model output, selected options, token counts when
provided, source, feedback, build results, traces and verdicts. It may contain
private code; `output/` is Git-ignored. Button runs must pass both the basic
and release-bounce scenarios; a failed check passes observed pin timings to the
next attempt. These checks do not prove nonblocking implementation or all
debounce behavior. This fixed-task, finite simulation is
not general task support, complete specification verification, or a full
benchmark evaluation. A local model can still produce incorrect code.

### Development matrix and benchmark split

With the same local server and compiler setup, run the exploratory matrix:

```bash
python experiment_local_matrix.py --output-dir output --repeats 3
```

It compares single-shot, full, no-repair, no-knowledge and no-intention
configurations on the two development samples, saving individual trajectories
and `matrix.json`. It records statuses, attempt counts, elapsed time and
available token counts. All runs use temperature 0 and seed 42, so repeats
are not independent stochastic samples. Tool errors are explicit. This is
not the required E1–E6 benchmark: the tasks were used during development,
and two examples cannot support general claims.

One completed development run and its redacted trajectories are saved in
`experiments/development-evidence/`. It contains three repeats per configuration:
all blink runs passed; button single-shot and no-knowledge runs passed 0/3,
while button full, no-repair and no-intention runs passed 3/3. These are
bounded checks, not estimates of general performance. Other tests ran
concurrently, so elapsed times are not controlled performance measurements.
To export another completed run after checking its content:

```bash
python export_matrix_evidence.py \
  --matrix output/path-to-run/matrix.json --output-dir experiments/new-development-evidence
```

The export normalizes local paths, retains original-file hashes, and excludes
compiler binaries. Its trajectories can contain generated source and prompts;
review them before sharing.

The upstream [EmbedBench dataset](https://huggingface.co/datasets/xhwl/EmbedBench)
is labelled Apache-2.0 on its dataset card. Its 126 identifiers have a fixed
26-development / 100-test assignment in `data/splits/embedbench-v1.json`.
No test task has been evaluated by this repository yet. To reproduce the
split, download the pinned dataset revision and verify its SHA-256 via the
script:

```bash
curl -fL 'https://huggingface.co/datasets/xhwl/EmbedBench/resolve/05b6a6bc7b2982f9b00ec05621c5bafdfb13511b/EmbedBench.json' -o /tmp/embedbench.json
python create_embedbench_split.py --dataset /tmp/embedbench.json --output /tmp/embedbench-split.json
```

The split is preparation only: task adapters, general circuit simulation and
comparable base-paper evaluation remain unimplemented.

---

## Research Gaps Implemented in Phase 1 Baseline

### Changes since Phase 1 and current architecture

The Phase 1 baseline and its separate local Arduino Uno / AVR8js workflow are
retained alongside the newer vHIL EmbedBench path. The earlier local-model
experiments are development-only and are not the benchmark results described
above.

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

Live demo (prints the agent's own tests, each attempt and the hidden-test verdict):

```bash
python experiments/demo.py --task 7
```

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
| E4 Test adequacy vs human and automated baselines | `python experiments/e4_test_adequacy.py` | `results/e4/test_adequacy.json` |
| E6 Efficiency and reliability | `python experiments/analyze.py` | `results/runs_test.csv`, `results/analysis_test.json` |
| Failure cases with trajectories | `python experiments/case_studies.py` | `results/case_studies.md` |
| Scoring, tables, figures | `python experiments/score_runs.py && python experiments/make_tables.py && python experiments/make_latex_tables.py && python experiments/make_figures.py` | `results/runs/*/summary.json`, `results/tables_test.md`, `paper/tables/`, `results/figures/` |

All agent runs in one command, paced around the free tier's daily quota (waits for the reset and resumes; keep the machine awake, e.g. with `caffeinate -i` on macOS):

```bash
caffeinate -i python experiments/run_all.py
```

Repeated runs use `--seed 43`, `--seed 44`. Runs resume after interruption.
Calibration downloads the base paper's released outputs at commit
`877bae6` into `data/base_paper/` (Git-ignored; hashes are recorded) and
takes about 20 minutes on 6 cores.

## Results

**Status (2026-12-05):** all configurations are complete for seed 42.
Repeats with seeds 43 and 44 (baseline and full system) are running under
`experiments/run_all.py`, paced by the free tier's 500 requests per day;
mean ± s.d. will be added when they finish. All numbers below are read from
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

### E3 and E5: full system and ablations (seed 42)

Mean ± s.d. over seeds 42, 43 and 44 for the baseline and the full system is
written to `results/tables_test.md` and `paper/tables/configurations.tex` when
the repeats finish.

From `results/runs/*/summary.json` and `results/analysis_test.json`; paired
p-values are exact McNemar tests over the 100 tasks.

| Configuration | pass@1 | Test cases passed | Compiles | False-green rate | LLM calls / task | Tokens / task (prompt + output) |
|---|---|---|---|---|---|---|
| E1 single-shot baseline | 48 | 56.9% | 94% | 48.9% | 1.0 | 1,379 + 1,138 |
| **E3 full system** | **62** (p = 0.0066 vs E1) | 73.4% | 100% | 19.1% | 3.2 | 8,112 + 3,230 |
| without repair | 53 (p = 0.064 vs full) | 62.5% | 94% | 43.6% | 1.0 | 1,694 + 1,133 |
| without test intention | 54 (p = 0.077 vs full) | 64.6% | 100% | 46.0% | 1.1 | 1,908 + 1,188 |
| without knowledge | 59 (p = 0.69 vs full) | 67.2% | 100% | 25.0% | 3.4 | 7,437 + 3,313 |

Within the full run, repair raised pass@1 from 48 (first attempt) to 62
(18 tasks fixed, 4 lost; p = 0.0043). By part type
(`results/analysis_test.json`, `by_component`), knowledge helped 7-segment /
shift-register tasks (18 vs 13 of 32) but hurt push-button tasks (13 vs 19 of
36); neither difference is significant. Failures of the full system (38
tasks): LED/bar-graph state 11, RGB colour 11, 7-segment 8, servo 7, other 1.
Representative cases with trajectories: `results/case_studies.md`.

### Gap-resolution table

Verdict rule, fixed in `experiments/make_latex_tables.py`: Fully = predicted
direction and p < 0.05 on the gap's primary test; Partially = predicted
direction, not significant; Not = no improvement.

| Gap | Method / component | Metric | Base paper result | Our result | Addressed? |
|---|---|---|---|---|---|
| Gap 1: simulator-in-the-loop repair | compile + run own tests in vHIL, repair from feedback (`repair`) | pass@1, first vs final attempt (100 test tasks) | single-shot only: DeepSeek-R1 58%, DeepSeek-V3 38% (Wokwi, test split, taken) | 48 → 62 (p = 0.004); full 62 vs E1 48 | Fully |
| Gap 2: test intention, false greens | acceptance tests generated from the problem text (`intention`) | false-green rate (Fisher exact) | no agent-side verification | 19.1% vs 46.0% without (p = 0.0012) | Fully |
| Gap 3: knowledge grounding | pinned notes for the circuit's parts (`knowledge`) | pass@1, full vs without (McNemar) | DeepSeek-R1 58% → 65% with retrieved examples (Wokwi, test split, taken) | 62 vs 59 (p = 0.69) | Partially |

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
- The evaluator was calibrated with the base paper's programs for all 126
  tasks, including the test split (never with our agent's outputs), and the
  knowledge notes were written while those tasks were being studied.
- Gap 3 was planned in Phase 1 around ESP-IDF errors; only Arduino (Setting 1)
  is evaluated here.
- The seed project asked for test-suite generation on three firmware targets
  with human and automated-test baselines and a Jetson HIL bench; this project
  evaluates firmware generation with self-testing on EmbedBench and compares
  test suites against human-authored and automated baselines in E4.
- Free-tier quotas limit repeats; at temperature 0 they mainly measure API
  nondeterminism.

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
