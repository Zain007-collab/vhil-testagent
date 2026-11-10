# Development Log

## 2026-11-10: Debounce mutation

- **Observed limitation:** The mutant generator described five mutation
  operators but did not implement debounce removal.
- **Change:** Added a heuristic that bypasses a single-line time-based debounce
  guard and included it in the generated mutant suite.
- **Measured effect:** Three focused tests pass: they check guard removal,
  unchanged behavior when no matching guard exists, and inclusion of the
  operator in the suite. This does not yet measure mutation detection or
  false-green rates.
- **Validation limitation at this iteration:** The full CLI and test suite had
  not yet been validated in a supported environment; see the later entry.

## 2026-11-10: Prevent false live-mode results

- **Observed limitation:** Running the LED sample without `--mock` and without
  API keys produced a PASS from mock generation, mock compilation, and mock
  simulation. Real-mode compilation also silently used the mock checker when
  the cross-compiler was absent. The compiler does not currently produce a
  simulation-ready firmware artifact.
- **Change:** Live baseline runs now report missing keys or the unfinished live
  pipeline and stop before making API calls. Real compilation reports missing
  toolchains instead of falling back. CLI errors are visible and evaluation
  does not calculate pass@1 when a task encounters an execution error.
- **Measured effect:** Five regression cases failed before the change; the
  seven new regression cases and three existing tests pass after it. The LED
  command without keys now exits 1 with an explicit error and zero LLM calls.
  The offline mock evaluation remains 1/3 passes before and after the change.
- **Validation limitation:** The 1/3 result is only a deterministic smoke test
  on three samples, not a real compilation, simulation, or research result.
  Live generation and simulation remain unavailable until the firmware build
  and simulator integration are implemented and verified.

## 2026-11-11: Arduino AVR build harness

- **Observed limitation:** The previous real compiler invocation produced only a
  temporary object file, without persistent HEX or ELF firmware artifacts.
- **Change:** Added an Arduino CLI build path for AVR/Uno sketches that
  preserves HEX and ELF artifacts in a unique directory under an explicitly
  supplied output directory. Unsupported platforms and missing tools are
  reported as errors. Live simulation remains disabled.
- **Measured effect:** Four deterministic compiler tests pass, covering
  required output directories, unsupported platforms, artifact persistence
  using a subprocess stub, and missing artifacts. The full standard suite
  passes 14 tests and skips 3 opt-in integration cases.
- **Validation limitation:** Real integration tests with Arduino CLI 1.6.0 and
  AVR core 1.8.6 failed for both golden sketches because the distributed
  `avr-g++` binary is x86_64 and this Apple Silicon machine reports
  `bad CPU type in executable`. Successful real compilation has not yet been
  demonstrated; the failing negative integration case cannot independently
  establish rejection of invalid source until the toolchain runs.

## 2026-11-11: Validate AVR builds with Rosetta

- **Observed limitation:** The AVR core's compiler was an Intel executable
  that could not run on the Apple Silicon host without Rosetta.
- **Change:** With user approval, installed Apple Rosetta 2 and reran the
  opt-in integration tests using Arduino CLI 1.6.0 and AVR core 1.8.6.
- **Measured effect:** Both AVR golden sketches compiled successfully and their
  HEX and ELF files had the expected format signatures; invalid firmware
  produced a compile error. The focused compiler and live-mode suite passed
  all 14 tests, including the three real-toolchain cases.
- **Remaining limitation:** Compilation alone does not establish behavioral
  correctness. The ESP32 build and live simulator integration are not
  implemented and verified; live baseline runs remain disabled.

## 2026-11-11: Simulator safety and observed-trace checks

- **Observed limitation:** Calling the simulation runner directly bypassed the
  CLI's live-mode guard and attempted to use an unverified REST client. A
  regression test failed before the change because a network client was invoked.
- **Change:** Removed the unverified REST client and made the public live
  simulation path return an explicit error. Added a standalone evaluator for
  observed LED blink transitions, including dwell-time tolerance and insufficient
  trace detection. It is not yet wired to a simulator or the CLI.
- **Measured effect:** The live-path regression test now passes without a
  network call. Synthetic trace tests check valid and incorrect timing,
  insufficient data, unrelated pins, malformed observations, and parameters.
- **Remaining limitation:** Synthetic tests do not demonstrate real firmware
  behavior or indefinite execution. The official Wokwi CLI documents a token
  and project files, but no supported live integration or real traces have
  been verified in this project.

## 2026-11-11: Local AVR blink simulation

- **Observed limitation:** The blink evaluator had only synthetic input and the
  live Wokwi integration was unavailable.
- **Change:** With the user's choice of a local simulator, added an AVR8js
  ATmega328P execution adapter and a separate CLI that compiles a sketch and
  checks observed pin 13 timing. This is not full Wokwi circuit simulation.
- **Measured effect:** The reference sketch produced transitions at
  approximately 500.023, 1000.031, 1500.043 and 2000.054 ms; three measured
  intervals passed the 500 ms ±50 ms check. The first run failed on a 3 µs
  startup transition, so the verifier now explicitly excludes the first
  100 ms before looking for complete intervals. Integration tests also reject
  250 ms timing, wrong-pin output, a stuck pin, and corrupt HEX; the full
  suite passed 30 tests with the real compiler and simulator tests enabled.
- **Remaining limitation:** The startup exclusion leaves that initial period
  unchecked. The observed 2.5 s window cannot prove indefinite operation, and
  does not verify circuit wiring, debounce, ESP32, or the full agent pipeline.
  The saved output is a smoke-test artifact, not an E1–E6 research result.

## 2026-11-11: Simulated button input and debounce scenario

- **Observed limitation:** AVR simulation captured LED output but could not
  apply button stimuli or exercise the debounce sample.
- **Change:** Added timed active-low pin 2 input events, saved actual applied
  times, and a 1.5 s bounded button scenario with two 20 ms pulses and two
  sustained presses. Added a separate verification command and tests.
- **Measured effect:** The reference sketch ignored both short pulses and
  changed pin 13 at 549.909 ms and 1149.973 ms, approximately 50 ms after
  each sustained press. The debounce-removal mutant and stuck-LED variant
  were rejected by real compiled-firmware simulation. The complete suite
  passed 40 tests with real Arduino and AVR8js integration enabled.
- **Remaining limitation:** One fixed scenario does not establish a general
  50 ms threshold, release-bounce behavior, nonblocking implementation, or
  electrical fidelity; it is not a full circuit simulator or research result.

## 2026-11-11: Repeatable local AVR smoke workflow

- **Observed limitation:** The reference and mutant checks were separate
  scripts, making it harder to reproduce the same set of real-toolchain checks.
- **Change:** Extracted a shared AVR verification function used by both scripts
  and added one command to run both references and a debounce-removal mutant.
  The report saves source hashes, inputs/observations, verdicts, and tool errors
  in a unique output directory.
- **Measured effect:** One real execution produced the expected outcomes:
  both reference scenarios passed and the debounce mutant failed its behavioral
  check. Automated tests also verify missing-tool failures cannot count as mutant
  detection. Existing individual verification commands remain covered.
- **Remaining limitation:** This is a three-case bounded smoke test on reference
  sketches, not an agentic pipeline, benchmark, or E1–E6 result.

## 2026-11-11: Bounded candidate verification loop

- **Observed limitation:** The AVR smoke workflow checked independent examples
  but did not propagate failure feedback across successive attempts.
- **Change:** Added a local candidate-provider interface, bounded verification
  loop, file-replay CLI, attempt budget, and incrementally saved trajectory.
  Behavioral failure feedback is passed to the next provider call; compile and
  simulator errors stop explicitly rather than being classified as failures of
  the specification.
- **Measured effect:** A real 250 ms blink candidate failed with an observed
  250010 µs interval; the next supplied 500 ms reference candidate passed the
  bounded check. Tests cover feedback delivery, attempt limits, exhaustion,
  unsupported scenarios, and tool failures.
- **Remaining limitation:** File replay does not generate or repair firmware;
  both drafts were supplied in advance. The existing intention and knowledge
  agents are not connected. This is not yet a complete agentic system or an
  E1–E6 experiment.

## 2026-11-11: Local feedback-driven blink repair

- **Observed limitation:** File replay accepted a revised candidate supplied
  in advance, but did not make a change in response to feedback.
- **Change:** Added an opt-in deterministic provider that, after a dwell timing
  failure, can change two identical standalone literal `delay` arguments to
  500 ms. A separate CLI saves the source, action, feedback and verification
  result per attempt. Unsupported patterns are not repaired.
- **Measured effect:** With Arduino CLI and AVR8js, an initial 250 ms blink
  failed on an observed 250010 µs dwell. The provider generated a revised
  sketch, which compiled and passed the bounded blink check. A real sketch
  with unequal delays failed without being reported as repaired. The full
  suite passed 60 tests with both real integration flags enabled.
- **Remaining limitation:** The rewrite uses textual matching rather than C++
  parsing, and is specific to the fixed 500 ms blink scenario. It does not
  repair compile errors, use an LLM, guarantee complete correctness, or
  constitute an E1–E6 evaluation.

## 2026-11-11: Explicit blink verification intention

- **Observed limitation:** The legacy intention agent inferred a 1 s HIGH and
  1 s LOW blink solely from the presence of an LED, conflicting with the
  500 ms sample and possibly unrelated LED tasks.
- **Change:** Removed that fabricated LED expectation and retain the original
  requirements as non-executable assertions. Added an explicit, validated
  blink check intention; the simulator evaluator consumes its timing values
  and records them with the result. CLI defaults remain unchanged.
- **Measured effect:** With real AVR8js execution, the same 250 ms firmware
  failed the default 500 ms check and passed an explicitly selected 250 ms
  check with 20 ms tolerance. Tests also reject unsupported settings before
  building and verify the legacy agent no longer claims the wrong timing.
  The full suite passed 69 tests with real compiler and simulator enabled.
- **Remaining limitation:** The intention is caller-specified, not extracted
  from the task's natural language or proof of the complete requirements.
  Other legacy intention branches remain heuristic and require validation.
  The repair provider still targets only 500 ms.

## 2026-11-11: Button release-bounce scenario

- **Observed limitation:** The original button smoke scenario did not exercise
  the debounce boundary or an unstable release.
- **Change:** Added an opt-in 1.5 s scenario with a 49 ms pulse and a release
  that is high for 10 ms before returning low for 70 ms. It expects two
  confirmed press toggles and no extra toggle. The original scenario remains
  the default for existing callers.
- **Measured effect:** Real AVR8js execution of the supplied reference produced
  LED transitions at 449.559, 659.482 and 1049.621 ms and failed the new
  check (three transitions instead of two). A separate nonblocking test sketch
  with stable-release debounce passed. The original reference still passes the
  basic scenario. This highlights a reference-sketch limitation; it was not
  silently changed to make the new check pass. The full suite passed 74 tests
  with real compiler and simulator enabled.
- **Remaining limitation:** The assertion permits 45–120 ms response and
  tests only a single 49 ms pulse and one release pattern. It does not prove
  the full 50 ms boundary, nonblocking implementation, or real circuit behavior.

## 2026-11-11: Knowledge agent safety and debounce snippet

- **Observed limitation:** Unknown platforms silently received AVR guidance.
  The AVR debounce snippet updated its timer periodically rather than on
  input changes, so it did not establish a stable debounce window.
- **Change:** Unsupported platforms now raise an explicit error, reported by
  the CLI, and retrieved mutable collections are independent copies. The
  active-low AVR snippet now tracks raw input changes and stable press and
  release states, with a placeholder for the confirmed-press action.
- **Measured effect:** Tests embed the actual retrieved snippet into firmware,
  add the LED toggle action, and compile and simulate it against both the
  basic and release-bounce scenarios; both passed. Unsupported ARM and unknown
  platforms are rejected. The complete suite passed 85 tests with real
  compiler and simulator enabled.
- **Remaining limitation:** The table is locally curated rather than live
  documentation. Other entries are not validated by these tests, and two
  scenarios cannot prove debounce correctness for all input timings. The
  agent still runs after the baseline and does not influence generation.

## 2026-11-11: Exploratory blink mutation experiment

- **Observed limitation:** The previous smoke run tested only one button
  mutant and did not produce a repeatable blink mutation set.
- **Change:** Added a local development-only experiment that generates
  mutations, compiles and simulates each candidate, and incrementally saves
  source, hashes, traces, outcomes and elapsed times. Errors are recorded
  separately from behavioral failures, and a bad reference makes the run
  incomplete.
- **Measured effect:** One real run passed the reference and observed
  behavioral failures for all three generated blink mutants; no tool errors
  occurred. The complete suite passed 89 tests with the real compiler and
  simulator enabled.
- **Remaining limitation:** One reference and three automatically generated
  mutants are exploratory, not a representative benchmark, independently
  validated fault set, held-out split, or completed E1–E6 evaluation.

## 2026-11-11: Local model generation and feedback repair

- **Observed limitation:** The prior automatic repair was a fixed textual
  transformation, not model-based generation or general feedback repair.
- **Change:** Added a local-only, digest-pinned Qwen2.5-Coder 3B provider for
  the included blink task. It can start from a model-generated sketch or a
  supplied sketch, with independently optional intention and knowledge
  prompts. Recognized sketch-local compiler diagnostics and behavioral
  failures can trigger another attempt; tool failures stop the run.
- **Measured effect:** With local Ollama 0.40.15, Arduino CLI and AVR8js, a
  generated blink passed on its first bounded check. A 250 ms candidate
  failed at 250010 us, then a model revision passed. A separate missing
  semicolon candidate failed compilation and the model revision compiled
  and passed. Trajectories are saved locally, including model prompts,
  responses, feedback, build results and traces. The full suite passed
  104 tests with real Arduino and AVR8js enabled.
- **Remaining limitation:** These are individual development demonstrations
  on one task, not a measured general success rate or E1–E6 evaluation. The
  explicit intention is not inferred from natural language; the provider
  supports only the included blink task. Other compiler errors may not be
  classified as sketch-local and stop instead of being retried.

## 2026-11-11: Button agent and evaluation preparation

- **Observed limitation:** The local-model workflow only ran blink; the
  reference button firmware fails release-bounce verification.
- **Change:** Added button generation/repair with both bounded button scenarios
  required to pass. Failure feedback includes applied input and observed output
  times. Added a repeatable, development-only matrix for single-shot and
  component-disabled configurations, saving per-run trajectories.
- **Measured effect:** With the reference as the initial button candidate,
  the model made two revisions but all three attempts failed the release-bounce
  check. Adding detailed trace feedback in a separate run still did not
  repair it within three attempts. These failures are retained locally and
  are not counted as successes.
- **Benchmark preparation:** Pinned the upstream 126-case dataset by revision
  and SHA-256 and generated a deterministic split of 26 development and 100
  test identifiers. The upstream dataset card labels it Apache-2.0. No held-out
  task has been evaluated and the two local samples are development only.
- **Remaining limitation:** The matrix is exploratory, not E1–E6. The verifier
  covers two fixed AVR scenarios, not arbitrary EmbedBench circuits or ESP32.
  Button checks do not prove nonblocking implementation or all bounce cases.

## 2026-11-11: Development matrix and saved evidence

- **Observed limitation:** Earlier results were individual demonstrations,
  with no controlled component comparisons or portable trajectory bundle.
- **Change:** Ran three fixed-seed repeats for five configurations on each
  of the two development samples, recording tool/source versions and
  exporting redacted JSON trajectories and hashes.
- **Measured effect:** All blink configurations passed 3/3 bounded runs.
  Button single-shot and no-knowledge passed 0/3; button full, no-repair
  and no-intention passed 3/3. No tool errors occurred. The evidence is in
  `experiments/development-evidence/`. The full suite passed 113 tests with
  real Arduino and AVR8js enabled.
- **Remaining limitation:** Repeats use the same deterministic seed, the two
  tasks were used during development, and the simulator covers only bounded
  behavior. Other tests ran concurrently; elapsed times are not controlled.
  These observations are not E1–E6 or evidence of benchmark-wide improvement.
