# SimLoop — Phase 1 Baseline / Phase 2 Work in Progress

**Project G2-02** | *SimLoop: A Simulator-in-the-Loop Multi-Agent System for Self-Verified Embedded Firmware Generation*

| Field | Value |
|-------|-------|
| Base paper | EmbedAgent (ICSE 2026) / EmbedBench |
| Group Head | Muhammad Zain — Roll No. 23I-0700 |
| Group Member | Muhammad Asif — Roll No. 23I-0648 |
| Supervisor | Meemon Khan |
| Repository | https://github.com/Zain007-collab/vhil-testagent |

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

The compiler harness can invoke Arduino CLI for Arduino Uno / ATmega328P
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

The Phase 1 baseline is still present. Because the unverified Wokwi REST path
could not provide trustworthy live results, this work adds a separate local
Arduino Uno / AVR8js workflow. An optional local Qwen model replaces a
remote model for the two included development examples; this is a design
change, not a reproduction of the base paper's full setup.

```mermaid
flowchart LR
    S[Included task spec] --> P[Local model provider]
    K[Optional curated knowledge] --> P
    I[Optional fixed intention] --> P
    P --> C[Arduino compiler]
    C -->|compiled firmware| V[AVR8js bounded checks]
    C -->|recognized source error| P
    V -->|failed observation| P
    V --> T[Saved trajectory and verdict]
```

### Gap-resolution status

These are development observations, not E1–E6 results or comparisons on a
held-out benchmark. Base-paper numbers have not been reproduced.

| Gap | Current component | Development evidence | Base-paper comparison | Status |
|---|---|---|---|---|
| Simulator-in-the-loop repair | Local model, AVR compiler and bounded checks | Blink timing and syntax repairs passed bounded checks; button repair failed in two trials | Not yet reproduced | Partial |
| Test intention and mutation | Explicit blink intention, bounded button checks and mutation generator | Three blink mutants failed one bounded check; button release-bounce failure detected | Not yet reproduced | Partial |
| Knowledge grounding | Curated platform snippets, optionally added to local model prompt | Retrieved AVR debounce snippet passed two simulated scenarios | Not yet reproduced | Partial |

Validation on a sufficiently large held-out set, controlled ablations, and
comparison on the same metrics are needed before claiming improvements.

1. **Gap 1 (Simulator-in-the-Loop Repair Baseline B0)**:
   - Evaluates single-shot prompt-and-simulate execution against EmbedBench tasks to serve as comparison baseline for multi-turn repair in Phase 2.
2. **Gap 2 (Test-Intention & Mutation Testing)**:
   - `test_intention.py` contains a legacy heuristic intention generator and an
     explicit bounded blink-check intention. The legacy generator does not
     reliably derive all requirements and must not be treated as verification.
   - `mutant_generator.py` introduces 5 mutation operators (*constant change, boundary shift, delay removal, pin swap, debounce removal*) to quantify the false-green rate.
3. **Gap 3 (Version-Pinned Knowledge Grounding)**:
   - `knowledge.py` provides pinned SDK headers, API signatures, and gotchas for ESP-IDF v5.1 and AVR to eliminate platform syntax mismatch.
