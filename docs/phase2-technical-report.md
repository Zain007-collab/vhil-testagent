# SimLoop Phase 2 — Technical Report (internal reference)

Project G2-02 · AI4015 Agentic AI · status as of 2026-12-05 (branch
`phase2-embedbench`, also on `main`). Seed-42 results are final; repeats with
seeds 43 and 44 are still running.

> **How to use this document.** It is an internal record of everything built,
> measured and decided in Phase 2, so that nothing is missed when the group
> writes its own report. It is not the paper. The course requires the paper
> to be written by the group in its own words and checks it for AI-generated
> text, so reuse facts, numbers, tables and figures (all traceable to files in
> `results/`), not sentences from this document.

---

## 1. Summary

| Item | Value | Source |
|---|---|---|
| Benchmark | EmbedBench, 126 tasks, Setting 1 (Arduino Mega programming with given connections) | `data/embedbench/` |
| Split | 26 development / 100 test tasks, fixed by hash before any test task was run | `data/splits/embedbench-v1.json` |
| Metric | pass@1 on hidden tests (a task passes only if all its test cases pass), as in the base paper | §6 |
| Evaluator validity | 89.5% test-case and 88.8% task agreement with the base paper's Wokwi verdicts, leave-one-model-out; 69 false passes, 69 false fails | `results/evaluator_agreement.json` |
| E2 (base paper, test split) | DeepSeek-V3 38% (Wokwi) vs 38% (our evaluator); every model within 6 points; Cohen's κ 0.64–0.86 | `results/e2/e2_base_paper.csv` |
| E1 baseline | Gemini 3.5 Flash-Lite single-shot, base-paper prompt: **48/100**, 94% compile | `results/runs/single_shot-test-seed42/summary.json` |
| E3 full system | **62/100** (McNemar p = 0.0066 vs E1) | `results/runs/full-test-seed42/summary.json` |
| E5 ablations | without repair 53, without intention 54, without knowledge 59 | `results/runs_test.csv` |
| Gap verdicts | Gap 1 Fully (48 → 62, p = 0.0043), Gap 2 Fully (false greens 19.1% vs 46.0%, p = 0.0012), Gap 3 Partially (62 vs 59, p = 0.69) | `paper/tables/gap_resolution.tex` |
| E4 test adequacy | agent tests valid on 40% of tasks; when valid, real-fault recall 82% vs 89% for the base paper's tests | `results/e4/test_adequacy.json` |
| Tests | 141 passed, 23 opt-in skipped | `python -m pytest` |

---

## 2. Problem and base paper

**Base paper.** Xu, Cao, Wu, Zhong, Lu, He, Han, Cheung, Sun. *EmbedAgent:
Benchmarking Large Language Models in Embedded System Development.* ICSE 2026.
DOI [10.1145/3744916.3787788](https://doi.org/10.1145/3744916.3787788);
arXiv [2506.11003](https://arxiv.org/abs/2506.11003). Code and released
results: https://github.com/icip-cas/EmbedAgent (commit `877bae6` used here).

**Benchmark.** EmbedBench has 126 manually constructed cases using nine part
types (LED, pushbutton, RGB LED, 7-segment display, LED bar graph, slide
potentiometer, resistor, 74HC595 shift register, servo). In the released
dataset every diagram targets an Arduino Mega. Each case has a problem
statement, a golden diagram, a golden sketch and 3–5 test descriptions.
Dataset: https://huggingface.co/datasets/xhwl/EmbedBench, revision
`05b6a6bc7b2982f9b00ec05621c5bafdfb13511b`, SHA-256
`5d49f503…0d41`, labelled Apache-2.0.

**Three settings in the base paper.** Setting 1, programmer (circuit given,
write code); Setting 2, architect (design connections and code); Setting 3,
integrator (migrate Arduino code to ESP32 / Raspberry Pi Pico). This project
evaluates Setting 1.

**Evaluation in the base paper.** pass@1 with greedy decoding (temperature 0).
A bot drives the Wokwi web simulator through Selenium: it clicks buttons
(held 0.15 s), moves sliders, waits on the simulation clock and reads part
states. These test scripts are not released; the dataset contains only
LLM-written summaries of them.

**Base paper Table 4, Setting 1 (Arduino, all 126 tasks, pass@1 %).**
Claude 3.7 Sonnet (thinking) 48.4, o3-mini 47.6, DeepSeek-R1 55.6, QwQ-32B
39.7, DeepSeek-R1-Distill-Llama-70B 35.7, DeepSeek-R1-Distill-Qwen-32B 27.0,
DeepSeek-V3 37.3, Llama-3.3-70B 32.5, Qwen2.5-32B 25.4, StarCoder2-15B 11.1.
DeepSeek-R1 with retrieved examples: 65.1. The released result files give
slightly different values for a few models (e.g. DeepSeek-V3 36.5% over 126
because task 89 is missing; DeepSeek-R1 54.0%).

**Findings of the base paper relevant to the gaps.** 7-segment displays and
push buttons are the hardest components; 48 of 116 Setting-1 errors (41.4%)
involve 7-segment voltage levels. Compiler feedback improved ESP32 migration
from 21.4% to 27.8%. Retrieval of examples raised DeepSeek-R1 to 65.1%.

> Correction: `src/simloop/agents/knowledge.py` (Phase 1) cites a "41.9%
> ESP-IDF syntax error rate". That figure was not found in the base paper; the
> nearest reported figure is 41.4% of Setting-1 errors involving 7-segment
> displays. Do not repeat 41.9% in the report.

---

## 3. Research gaps and hypotheses

| Gap | Hypothesis | Component | Switch |
|---|---|---|---|
| 1. Simulator-in-the-loop repair | Running candidate firmware in a simulator and repairing from compiler errors and observed-vs-expected behaviour raises pass@1 over single-shot generation. | `src/simloop/agents/embedbench_agent.py` (repair loop, max 3 attempts) | `repair` |
| 2. Test intention / false-green risk | Acceptance tests derived from the problem statement catch behavioural errors that compilation and smoke runs miss, lowering the false-green rate (self-verified but hidden-test failing). | `src/simloop/agents/intention.py` | `intention` |
| 3. Version-pinned knowledge grounding | Curated notes for the parts present (Arduino AVR core 1.8.6, Servo library, Wokwi parts) reduce part-specific errors, especially 7-segment and shift-register encoding. | `src/simloop/agents/component_knowledge.py` | `knowledge` |

The base paper and the gaps are unchanged from Phase 1.

---

## 4. Changes since Phase 1 (with reasons)

| Change | Reason |
|---|---|
| Evaluate on EmbedBench Setting 1 with a fixed split instead of three hand-written samples | Phase 2 requires the base paper's data and metric. |
| Our own simulator (vHIL) with reconstructed, calibrated hidden tests instead of Wokwi | Wokwi test scripts are unreleased; no Wokwi API access. Agreement with Wokwi is measured (§6). |
| LLM: Gemini 3.5 Flash-Lite (free tier, temperature 0, seed 42) instead of Claude Sonnet | No paid budget. DeepSeek key had a $0.00 balance; installing Ollama was blocked by the assistant's safety check; Gemma 4 31B (never billed) failed ~88% of requests during the run window; Gemma 4 26B spent its entire 8,192-token budget on reasoning; Gemini 2.5 Flash is closed to new users; Gemini 3.8 Flash took >260 s per call and dropped connections. Billing is disabled on the project (confirmed by the user; Google's 429 responses name `...-FreeTier` quotas). |
| Test intentions and knowledge now influence generation and repair | In Phase 1 they ran after the baseline and had no effect. |
| Earlier Uno / AVR8js tooling kept but moved to `docs/avr8js-workflow.md` | Not used for the reported results. |

---

## 5. System design

### 5.1 Agent pipeline (`run_agent` in `embedbench_agent.py`)

1. **Intention (Gap 2, optional).** One LLM call with the problem description,
   parts, connections and `INTENTION_INSTRUCTIONS` (in `intention.py`). Output:
   JSON tests made of steps `wait`, `click` (0.15 s), `press`/`release`,
   `pot` (0–1), `expect` (LED on/off, RGB [r,g,b] or colour name, 7-segment
   character, bar graph 10 bits, servo angle, serial substring). Tests are
   validated against the circuit (unknown ids, >60 s, no expectations are
   rejected).
2. **Generation.** The base paper's Setting-1 prompt, copied verbatim from
   its repository (`src/simloop/embedbench/base_prompt.py`), system message
   "You are an expert in embeded system design." (typo preserved),
   "uno"→"mega" replacement as in the original. With Gap 3 enabled, a
   "Component Knowledge" block is inserted before "### Task".
3. **Verification.** Compile with vHIL (§5.2). With intention tests, each test
   runs from reset in its own sandboxed simulation; otherwise a smoke run
   observes states at 0.5, 2 and 5 s and fails only on hangs or crashes.
4. **Repair (Gap 1, optional).** Feedback = first 25 compiler lines, or for
   each failing test its steps and "at t expected X but observed Y". The
   model receives the original prompt, its previous answer and the feedback,
   and must return the full program. At most 3 attempts in total.
5. **Selection.** First candidate with no failures; otherwise the best by
   (code present, compiled, tests passed, fewest failures, latest).

Configurations (`CONFIGS`): `single_shot` (no components, 1 attempt);
`full`; `no_repair` (knowledge only, 1 attempt); `no_intention` (knowledge +
repair from compile errors and smoke run); `no_knowledge` (intention +
repair).

**Isolation of the hidden tests.** The agent's verification never uses the
evaluation scenarios; this is what makes the false-green rate measurable.

**Logged trajectory per task** (`results/runs/<run>/trajectories/task_XXX.json.gz`):
every message, response, model reasoning text, finish reason, prompt/output/
reasoning tokens, latency, API retry count, intention suite and parse errors,
every verification (build errors, per-check expected/observed states), and
final statistics.

### 5.2 vHIL simulator (`src/simloop/vhil/`)

- **Core** (`runtime/vhil_core.cpp`): virtual time in µs; per-pin mode,
  level, PWM duty/period; 74HC595 models with chaining via Q7S; lock-step text
  protocol (`RUN`, `IN`, `AN`, `SNAP`, `QUIT` → `AT`, `SNAP … END`,
  `FROZEN`); interrupts with one pending flag per pin, kept while masked,
  no nesting; crash/hang reports with an async-signal-safe formatter on an
  alternate stack.
- **Arduino Mega API** (`runtime/arduino/`): pinMode/digitalWrite/Read,
  analogRead (0–1023, 112 µs), analogWrite (PWM on pins 2–13, 44–46),
  millis/micros/delay, shiftOut/In, attachInterrupt (Mega mapping), Servo
  (544–2400 µs, 1500 µs on attach), String, Serial (64-byte buffer draining
  at the baud rate), avr-libc `random()`, binary constants `B0…B11111111`.
  Each call charges its approximate 16 MHz AVR cost, so polling loops advance.
- **Sketch preprocessing** (`sketch.py`): Arduino-style prototype generation
  inserted before the first function; `const` dropped from global arrays to
  mirror GCC `-fpermissive`; compiled with clang `-std=gnu++17 -O1`.
- **Circuit resolution** (`netlist.py`): union-find over diagram connections;
  drivers are MCU pins, shift-register outputs or supplies. All 126 golden
  diagrams resolve without problems.
- **Wokwi-matching behaviours** found by calibration: pushbutton contact
  bounce (toggles at +0.25, +0.5, +1.0, +1.5 ms after each edge); undriven
  inputs read HIGH; 0.15 s clicks.
- **Sandbox** (`sandbox.py`): source policy (allowed headers only; no file,
  process, socket, `asm`, `##`, `__builtin_*`), macOS `sandbox-exec`
  deny-by-default profile (read-only system libraries and the binary), and
  rlimits (CPU 120 s, no file writes, no new processes). A test shows an
  escaping program can neither write a file nor fork.

**Known fidelity limits.** `int` is 32-bit natively (16-bit on AVR), `double`
is 64-bit (32-bit on AVR), no register-level AVR access, LOW/HIGH level
interrupts fire once per input change.

---

## 6. Evaluation methodology

### 6.1 Why the tests had to be reconstructed

Taking the dataset's test descriptions literally agreed with the base paper's
per-test Wokwi verdicts on only **65.0%** (1,368/2,105) of checks for the 51
tasks without inputs, and the golden sketches "failed" 116 of their own
checks. Example: task 20 expects 0° at 2.3 s, yet the golden sketch writes
10° at 2.0 s, and DeepSeek-V3's sketch (0° until 4 s) was failed by Wokwi on
that test. Global time offsets or scalings did not fix this (best 69.7%).

### 6.2 Calibration (`src/simloop/embedbench/calibration.py`)

- **Labelled corpus.** The base paper released, for 10 models plus
  DeepSeek-R1 with retrieval, the generated programs and per-test Wokwi
  verdicts: 1,265 programs; plus 126 golden sketches (assumed to pass).
  Code is extracted as in the base paper (the last code block marked
  `arduino`, after any reasoning text).
- **Plans.** Tasks without inputs (51) are traced as one timeline sampled
  every 50 ms. Tasks with inputs (75) get one segment per test case: the
  inputs that test applies, parsed from state fields ("pressed twice",
  "pot1: max"), relative times ("after pressing btn2", "after 6 additional
  clicks on btn2") and, where needed, the prose ("After pressing btn1 seven
  times"); counts are cumulative unless marked "more/additional". Two tasks
  have hand-written plans (task 0: adaptive game pressing the button that
  matches the lit LED; task 3: RGB cycling with hold/resume/off).
- **Fitting.** For each test, the checked components are those the
  description names. Candidate check times are those where the golden
  sketch's state is stable for ±0.2 s; the expected value is that golden
  state; the chosen time maximises agreement with the other programs'
  verdicts, ties broken by the described time (or 0.5 s after the inputs).
- **Matching tolerances** (`scenario.py`): LED on at ≥50% brightness; RGB
  ±0.35 per channel; servo ±5°; 7-segment exact character (segment table
  identical to the base paper's `sevseg_value`); bar graph exact bits.
- **Alignment.** Tasks 77 and 105 have 3 released verdicts for 4 described
  tests; the dropped test is chosen by agreement.
- **Validation.** Leave-one-model-out: refit without a model, then predict
  that model's verdicts.

### 6.3 Calibration milestones (`docs/devlog.md`)

| Step | Effect |
|---|---|
| Literal descriptions (no-input tasks) | 65.0% test agreement |
| Data-driven reconstruction (no-input tasks) | 93.2% cross-validated (DeepSeek-V3 97.0%) |
| Input tasks, first plans | 81.8% |
| + Wokwi-style button bounce | 83.5% |
| + binary constants, prototype and const fixes | vHIL-only build failures 35 → 3 (no-input subset); 7/1,391 overall |
| + undriven inputs HIGH, prose-stated presses, final pipeline | **89.5% test, 88.8% task** (all 126 tasks) |

### 6.4 Final evaluator agreement (leave-one-model-out)

| Model | Tests | Test agreement | Tasks | Task agreement |
|---|---|---|---|---|
| DeepSeek-R1-Distill-Llama-70B | 452 | 93.8% | 118 | 93.2% |
| DeepSeek-R1-Distill-Qwen-32B | 380 | 92.4% | 100 | 92.0% |
| Llama-3.3-70B-Instruct | 464 | 92.9% | 121 | 90.9% |
| QwQ-32B | 440 | 90.0% | 116 | 90.5% |
| Qwen2.5-32B-Instruct | 385 | 91.4% | 102 | 90.2% |
| DeepSeek-R1 + retrieval | 485 | 87.4% | 126 | 85.7% |
| Claude 3.7 Sonnet | 464 | 85.8% | 121 | 86.0% |
| DeepSeek-V3 | 464 | 92.0% | 121 | 90.9% |
| DeepSeek-R1 | 455 | 84.0% | 119 | 83.2% |
| o3-mini | 471 | 86.8% | 123 | 83.7% |
| StarCoder2-15B | 251 | 87.6% | 67 | 94.0% |
| **All** | **4,711** | **89.5%** | **1,234** | **88.8%** |

Task confusion: 630 both fail, 466 both pass, 69 vHIL pass / Wokwi fail, 69
vHIL fail / Wokwi pass. Agreement is lower for the strongest reasoning models
(DeepSeek-R1, o3-mini), plausibly because their programs pass more tests and
are more timing-sensitive. Calibration took 1,155 s on 5 workers.

### 6.5 Metrics

- **pass@1**: passed tasks / 100 (tasks with no result count as failures).
- **Test-case pass rate**: passed test cases / all test cases.
- **Compile rate**: final programs that build in vHIL.
- **False-green rate**: among tasks the agent judged correct by its own
  verification, the share failing the hidden tests.
- **Mutation adequacy (Gap 2)**: each full-run intention suite is run on the
  golden sketch and its mutants (`src/simloop/harness/mutant_generator.py`:
  constant change, boundary shift, delay removal, pin swap, debounce removal).
  A suite is *valid* if it accepts the golden sketch; the valid-suite
  mutation score is compared with the hidden tests' score on the same mutants.
- **Paired tests**: exact two-sided McNemar over tasks.
- **Efficiency**: LLM calls, prompt/output/reasoning tokens, LLM latency
  (including retries), wall time, simulator verifications per task.

---

## 7. Experimental setup

| Setting | Value |
|---|---|
| Model | `gemini-3.5-flash-lite` via `generativelanguage.googleapis.com/v1` |
| Decoding | temperature 0, seed 42 (repeats: 43, 44), max output 8,192 tokens |
| Free-tier limits observed | 15 requests/min, 500 requests/day per model (reset at midnight US Pacific) |
| Cost | $0 (free tier; billing disabled) |
| Concurrency | 2–3 tasks per run |
| Hardware | MacBook Pro, Intel Core i7-9750H, macOS 26.7.2 |
| Software | Python 3.11.17, Apple clang 21.0.0, packages in `requirements.txt` |
| Simulator settings | poll cost 4 µs, loop overhead 2 µs, button hold 0.15 s, bounce on, undriven inputs HIGH |

Experiments:

| ID | What | Status |
|---|---|---|
| E1 | `single_shot`, seed 42 (+43, 44) | seeds 42 and 43 done; 44 running |
| E2 | base paper's released programs on the test split, Wokwi vs vHIL | done |
| E3 | `full`, seed 42 (+43, 44) | seed 42 done; 43, 44 running |
| E4 | Gap 1: first vs final attempt within `full`, `full` vs `no_repair`; Gap 2: false-green rate `full` vs `no_intention`, test adequacy vs human and automated suites; Gap 3: `full` vs `no_knowledge`, overall and by part type | done (seed 42) |
| E5 | ablations `no_repair`, `no_intention`, `no_knowledge` (seed 42) | done |
| E6 | tokens, calls, latency, wall time, verifications, API errors | done (seed 42) |

Command for all agent runs: `caffeinate -i python experiments/run_all.py`
(scores, analyses and regenerates tables and figures at the end).

---

## 8. Results

### 8.1 E2 — base paper on our test split (pass@1 %)

| Model | Table 4 (126) | Wokwi, test split (taken) | vHIL, test split | Task agreement | κ |
|---|---|---|---|---|---|
| DeepSeek-R1 + retrieval | 65.1 | 65.0 | 63.0 | 0.860 | 0.696 |
| DeepSeek-R1 | 55.6 | 58.0 | 53.0 | 0.825 | 0.643 |
| Claude 3.7 Sonnet | 48.4 | 50.0 | 49.0 | 0.848 | 0.697 |
| o3-mini | 47.6 | 44.0 | 47.0 | 0.845 | 0.690 |
| QwQ-32B | 39.7 | 40.0 | 43.0 | 0.903 | 0.804 |
| DeepSeek-V3 | 37.3 | 38.0 | 38.0 | 0.899 | 0.786 |
| DeepSeek-R1-Distill-Llama-70B | 35.7 | 35.0 | 36.0 | 0.928 | 0.845 |
| Llama-3.3-70B | 32.5 | 33.0 | 31.0 | 0.940 | 0.862 |
| DeepSeek-R1-Distill-Qwen-32B | 27.0 | 30.0 | 32.0 | 0.900 | 0.789 |
| Qwen2.5-32B | 25.4 | 28.0 | 34.0 | 0.906 | 0.798 |
| StarCoder2-15B | 11.1 | 10.0 | 14.0 | 0.927 | 0.788 |

The vHIL column is in-sample for the evaluator (these programs were used for
calibration); §6.4 is the out-of-sample estimate. Base-paper numbers are
taken from its release, not reproduced by running those models.

### 8.2 E1 — baseline (single-shot, seed 42)

48/100 pass@1; 56.85% of hidden test cases; 94% compile; 1 LLM call per task;
mean 1,379 prompt tokens, 1,138 output tokens, 33.3 s LLM latency
(including retries). Smoke-run false-green rate 48.9% (of tasks that compiled
and did not hang, about half fail the hidden tests), which is the reference
for Gap 2.

**By component** (test tasks containing the component; a task can count
under several):

| Component | Tasks | E1 pass | DeepSeek-V3 (Wokwi) pass |
|---|---|---|---|
| RGB LED | 38 | 20 (53%) | 16 (42%) |
| LED bar graph | 37 | 19 (51%) | 12 (32%) |
| Push button | 36 | 11 (31%) | 14 (39%) |
| Slide potentiometer | 34 | 20 (59%) | 18 (53%) |
| LED | 33 | 18 (55%) | 17 (52%) |
| Servo | 33 | 12 (36%) | 9 (27%) |
| 7-segment | 32 | 12 (38%) | 1 (3%) |
| Shift register | 32 | 12 (38%) | 1 (3%) |

58 of the 100 test tasks need inputs (buttons or potentiometers).

**E1 failure categories** (52 failing tasks; first failing check):
servo angle 13 (25%), LED / bar-graph state 12 (23%), 7-segment /
shift-register output 11 (21%), RGB colour 9 (17%), does not compile 6 (12%),
other 1. Example tasks: compile errors 14, 15, 40; servo 20, 21, 28;
7-segment 39, 41, 42; RGB 3, 47, 65; successes 1, 2, 4.

### 8.3 E3 and E5 — full system and ablations (seed 42)

Source: `results/runs_test.csv`, `results/analysis_test.json`.

| Configuration | pass@1 | Test cases | Compiles | False green | Calls/task | Tokens/task (prompt + output) | LLM s/task |
|---|---|---|---|---|---|---|---|
| E1 single-shot | 48 | 56.9% | 94% | 48.9% | 1.00 | 1,379 + 1,138 | 33.3 |
| **E3 full** | **62** | 73.4% | 100% | 19.1% | 3.23 | 8,112 + 3,230 | 44.2 |
| without repair | 53 | 62.5% | 94% | 43.6% | 1.00 | 1,694 + 1,133 | 7.9 |
| without intention | 54 | 64.6% | 100% | 46.0% | 1.06 | 1,908 + 1,188 | 9.9 |
| without knowledge | 59 | 67.2% | 100% | 25.0% | 3.35 | 7,437 + 3,313 | 49.7 |

LLM latency includes API retries and rate-limit waits, so it reflects load
on the free tier more than model speed; compare calls and tokens instead.

**Paired tests (exact McNemar, 100 tasks):** full vs E1 62 vs 48, only-full 19,
only-E1 5, p = 0.0066; full vs without repair 62 vs 53, p = 0.064; full vs
without intention 62 vs 54, p = 0.077; full vs without knowledge 62 vs 59,
p = 0.69. Within the full run, first attempt 48 vs final 62 (18 fixed, 4
lost), p = 0.0043.

**Gap 2, false greens:** of the tasks the agent judged correct, 19.1% failed
the hidden tests with test intention vs 46.0% without (one-sided Fisher exact
p = 0.0012).

**Gap 3, by part type** (passed tasks; McNemar full vs without knowledge):
7-segment 18 vs 13 of 32 (p = 0.18), shift register 18 vs 13 of 32 (p = 0.18),
servo 20 vs 17 of 33, push button 13 vs 19 of 36 (p = 0.15), RGB LED 23 vs 23
of 38, bar graph 25 vs 23 of 37, potentiometer 21 vs 23 of 34, and LED 21 vs
19 of 33. Knowledge helps the 7-segment tasks it targets and hurts push-button tasks;
neither is significant. The notes were not revised after this result.

**Failures of the full system** (38 tasks, first failing check): LED / bar
graph 11, RGB colour 11, 7-segment 8, servo 7, other 1. All 100 final
programs compile.

**Representative cases** (`results/case_studies.md`): repaired successes
tasks 2 (compile error fixed) and 10 (two behaviour repairs driven by the
agent's own tests); first-try successes tasks 1 and 4; false greens tasks 3
(colour cycling resumed at the wrong point) and 55 (the agent's tests never
checked the bar graph); exhausted repairs tasks 0 and 9.

### 8.4 E4 — test adequacy against human and automated baselines

Source: `results/e4/test_adequacy.json`. Seeded faults: mutants of each golden
sketch (5 operators); real faults: the base paper's released programs with
Wokwi verdicts. Mutation score, recall and specificity use valid suites only.

| Suite | Tasks with a suite | Valid | Mutants | Mutation score | Real-fault recall | Specificity |
|---|---|---|---|---|---|---|
| Human-authored (base paper's tests, reconstructed) | 100 | 99% | 289 | 59.2% | 89.1% | 88.3% |
| Automated (derived from the descriptions, no LLM) | 79 | 33% | 65 | 53.8% | 88.0% | 94.2% |
| Agent (test intention) | 100 | 40% | 106 | 50.9% | 82.1% | 87.3% |

The human-authored suite's real-fault figures are in-sample (it was
calibrated on these programs). Mutation scores by operator (agent / human):
boundary shift 8% / 24%, constant change 61% / 59%, delay removal 50% / 63%,
debounce removal 83% / 87%, pin swap 93% / 87%. When the agent's tests are
valid they detect faults nearly as well as the human-authored ones; validity
(40%) is the bottleneck.

### 8.5 Gap-resolution table

Verdict rule (fixed in `experiments/make_latex_tables.py`): Fully = predicted
direction and p < 0.05 on the gap's primary test; Partially = predicted
direction, not significant; Not = no improvement.

| Gap | Method / component | Metric | Base paper result | Our result | Addressed? |
|---|---|---|---|---|---|
| 1 | Simulator-in-the-loop repair | pass@1, first vs final attempt | Single-shot only: DeepSeek-R1 58%, DeepSeek-V3 38% (Wokwi, test split, taken) | 48 → 62 (p = 0.0043); full 62 vs E1 48 | Fully |
| 2 | Test intention | false-green rate | No agent-side verification | 19.1% vs 46.0% without (p = 0.0012) | Fully |
| 3 | Component knowledge | pass@1 with/without | DeepSeek-R1 58% → 65% with retrieved examples (Wokwi, test split, taken) | 62 vs 59 (p = 0.69) | Partially |

---

## 9. Robustness and iterative improvement (summary of `docs/devlog.md`)

| Date | Observed failure / limitation | Change | Measured effect |
|---|---|---|---|
| 11-10 | Debounce mutation operator missing | Implemented | 3 tests |
| 11-10 | Live mode silently used mock results | Fail-closed live mode | Regression tests |
| 11-11 | No persistent firmware artifacts; x86 toolchain on Apple Silicon | Arduino CLI path; Rosetta | Golden sketches compile |
| 11-11 | Python 3.9 venv; tests importable only by accident; key file not ignored | Python 3.11 venv; pytest config; `*.env` ignored | Full suite runs |
| 11-11 | Uno samples cannot support a benchmark comparison | vHIL simulator for Arduino Mega and EmbedBench parts | 126/126 diagrams resolve |
| 11-11 | Native execution of untrusted code | Source policy + sandbox + rlimits | Escape test blocked |
| 11-11 | Literal test descriptions agree 65% with Wokwi | Data-driven reconstruction | 93.2% (no-input tasks) |
| 11-11 | Build mismatches; button false passes | binary.h, prototypes, const; bounce; floating HIGH; prose actions | 89.5% / 88.8% overall |
| 11-11 | API availability (DeepSeek $0, Gemma 88% errors) | Gemini 3.5 Flash-Lite free tier; quota-aware client and driver | Runs proceed at the 15 RPM / 500 RPD limits |
| 11-11 | Inflated mutation score from suites that reject the golden sketch | Report valid-suite metrics | Valid-suite scores in §8.4 |
| 12-05 | Driver stopped when the Mac slept; stash re-applied on `main` | Restored branch; restarted driver; `main` fast-forwarded on GitHub | All seed-42 runs complete |
| 12-05 | Seed scope: no human/automated test baselines; no representative trajectories | E4 test adequacy; case studies; per-part-type breakdown | §8.3, §8.4 |
| 12-05 | Start-up timeout escaped as `TimeoutError` under load | Treated as a hang (frozen); resumable adequacy run | Regression test added |

Robustness mechanisms in the system: API retries with server-suggested
delays; daily-quota detection and automatic resume; resumable runs; hang and
crash detection in the simulator; explicit build/tool errors recorded instead
of being counted as passes or failures; best-candidate selection across
attempts.

---

## 10. Threats to validity and limitations

1. **Evaluator substitution.** Results come from vHIL, not Wokwi. Agreement is
   88.8% per task (balanced errors), so a difference of a few points between
   configurations is within the evaluator's disagreement range; rely on paired
   tests on the same evaluator, which cancel most of this.
2. **Reconstructed tests.** Fitted to the base paper's verdicts on all 126
   tasks (including our test split). This uses the base paper's models'
   outputs, never our agent's, so it does not tune our system on the test
   set; leave-one-model-out agreement is the honest accuracy estimate. Four
   checks could not be placed.
3. **Model difference.** Our model (Gemini 3.5 Flash-Lite) is newer than and
   different from the base paper's models; E1 vs E2 is a cross-model
   comparison. Within-model comparisons (E1 vs E3, ablations) are the main
   evidence for the gaps.
4. **Determinism and repeats.** Temperature 0; repeats with seeds 43/44
   mainly measure API nondeterminism, not sampling variance.
5. **Native execution.** 32-bit `int` and 64-bit `double` differ from AVR;
   some overflow-dependent behaviour may differ.
6. **Self-written tests can be wrong.** Only 40% of the agent's suites accept
   the golden sketch (E4), so repair can be steered toward wrong behaviour,
   and incomplete suites produce false greens (task 55 never checked the bar
   graph).
7. **Single run of each ablation**, 100 tasks: modest power for small effects
   (the repair and intention ablations give p = 0.06 and 0.08).
8. **Knowledge notes and the test split.** The Gap 3 notes were written while
    test-split tasks were being studied for the evaluator, and the push-button
    note appears to hurt (13 vs 19 of 36 tasks). They were not changed after
    seeing results.
9. **Seed scope.** The seed project asked for test-suite generation on three
    firmware targets with human and automated-test baselines on a Jetson HIL
    bench; this project generates firmware with self-testing on EmbedBench and
    compares test suites with human-authored and automated baselines (E4). The
    change needs the supervisor's written approval.
10. **Gap 3 platform.** Phase 1 framed Gap 3 around ESP-IDF errors; only
    Arduino (Setting 1) is evaluated.
11. **Phase 1 artefacts.** The legacy `test_intention.py` and `knowledge.py`
   (ESP-IDF tables) are not the components used here.
12. **Deadline.** The course deadline (8 Nov 2026) passed before these results;
   commits are dated 11 Nov.

---

## 11. Reproducibility

| What | Command | Output |
|---|---|---|
| Install | `python3.11 -m venv .venv && .venv/bin/pip install -r requirements.txt` | — |
| Tests | `python -m pytest` | 141 pass, 23 skipped |
| Calibrate evaluator | `python experiments/calibrate_evaluator.py` | `data/embedbench/scenarios.json`, `results/evaluator_agreement.json` |
| E2 | `python experiments/e2_base_paper.py` | `results/e2/` |
| E1, E3, E5 (+ repeats) | `caffeinate -i python experiments/run_all.py` | `results/runs/*` |
| Scoring | `python experiments/score_runs.py` | `results/runs/*/summary.json`, `results/runs_summary.csv` |
| E4–E6, failures | `python experiments/analyze.py` | `results/analysis_test.json`, `results/runs_test.csv` |
| E4 test adequacy | `python experiments/e4_test_adequacy.py` | `results/e4/test_adequacy.json` |
| Case studies | `python experiments/case_studies.py` | `results/case_studies.md` |
| Live demo | `python experiments/demo.py --task 7` | terminal |
| Tables, figures | `python experiments/make_tables.py && python experiments/make_latex_tables.py && python experiments/make_figures.py` | `results/tables_test.md`, `paper/tables/`, `results/figures/*.pdf` |

Pinned inputs: dataset SHA-256 above; base-paper results at commit `877bae6`
with per-file hashes in `data/embedbench/scenarios.json`. Figures are 3.5 in
wide for one IEEE column, colour plus hatching for grayscale printing.

---

## 12. Ethics, safety and licensing

- Generated and third-party firmware runs only inside the sandbox (§5.2); the
  user approved this before any third-party program ran.
- No API keys are committed (`*.env` ignored; history scanned before push).
- EmbedBench is Apache-2.0 per its dataset card; the base-paper prompt is
  copied verbatim with attribution for reproduction; base-paper result files
  are downloaded, not redistributed.

---

## 13. What remains, and who does it

| Task | Owner |
|---|---|
| Keep the Mac on until `run_all.py` finishes the seed-43/44 repeats | group |
| Commit the repeats and tag `phase2-final` | assistant (done when the repeats finish) |
| Get written supervisor approval for the scope and model changes | group |
| Address Phase 1 supervisor feedback | group |
| Write the paper in your own words (8–10 pages IEEE, 25–30 references with DOIs) | group |
| Turnitin similarity and AI-writing reports | group |
| Phase 2 commits from both members | group |
| Check the late-submission policy with the supervisor | group |

---

## Appendix A — Earlier preliminary values (superseded)

The partial values reported on 2026-11-11 (first 34 tasks) are superseded by
the complete seed-42 results in §8 and must not be cited.

## Appendix B — Files

| Area | Files |
|---|---|
| Agent | `src/simloop/agents/embedbench_agent.py`, `intention.py`, `component_knowledge.py`, `gemini.py` |
| Evaluation | `src/simloop/embedbench/dataset.py`, `base_prompt.py`, `plans.py`, `scenario.py`, `scenarios.py`, `calibration.py`, `evaluate.py` |
| Simulator | `src/simloop/vhil/runtime/`, `sketch.py`, `netlist.py`, `simulator.py`, `sandbox.py` |
| Experiments | `experiments/*.py` |
| Results | `results/evaluator_agreement.json`, `results/e2/`, `results/e4/`, `results/runs/`, `results/case_studies.md`, `results/figures/` |
| Paper kit | `paper/main.tex`, `paper/tables/`, `paper/references.bib` |
| Requirements and audit | `docs/requirements/` |
| History | `docs/devlog.md` |
