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

## 2026-11-11: Environment, configuration and vHIL runtime fixes

- **Observed limitation:** The local virtual environment used Python 3.9,
  so 10 test modules failed to import. Tests resolved `simloop` only when
  an earlier module had already extended `sys.path`; a single file failed
  with `ModuleNotFoundError`. A local key file was not covered by
  `.gitignore`. `config/settings.yaml` was never read, and the B0 API call
  did not pass the documented temperature. The pin-swap operator never
  produced a mutant for Arduino pin constants. A model reply truncated at
  `num_predict` was only detected later as a compile error.
- **Change:** Rebuilt the environment with Python 3.11, added pytest
  settings (`src` import path, `tests/` only), ignored all `*.env` files
  except the template, and removed two unused dependencies. `run.py` now
  validates and uses the model name, token limit and temperature from the
  settings file. Pin swap also exchanges two distinct Arduino pin constants,
  and identical tokens produce no mutant. A truncated local-model reply is
  an explicit provider error. Timestamps use timezone-aware UTC.
- **vHIL runtime:** The experimental native core now charges a configurable
  virtual time per input or clock poll, so busy-wait loops advance; formats
  snapshots without stdio in the fatal-signal handler and runs it on an
  alternate stack; updates shift registers on PWM level changes; keeps
  interrupts raised while masked, coalesces repeated edges per pin, and runs
  ISRs without nesting; and initializes on its first pin operation.
- **Measured effect:** The standard suite passed 109 tests with 23 opt-in
  integration tests skipped, including eight new protocol tests that compile
  the runtime with a driver program. The mock B0 evaluation remains 1/3.
  The blink sample still generates three mutants; the button sample now also
  generates a pin-swap mutant. All saved development-matrix responses ended
  with `done_reason: stop`, so the truncation check does not alter them.
- **Remaining limitation:** The opt-in Arduino, AVR8js and Ollama tests were
  not rerun because those tools were not on `PATH`. The vHIL core still has
  no Arduino or ESP-IDF shims or Python harness, and level-triggered
  interrupts fire once per input change rather than continuously.

## 2026-11-11: EmbedBench evaluation substrate (vHIL)

- **Observed limitation:** The two local Uno samples cannot support a
  benchmark comparison. EmbedBench's 126 tasks all target an Arduino Mega
  with nine Wokwi parts, and the base paper's Wokwi test scripts are not
  released; Arduino CLI, Deno and a Wokwi token were unavailable here.
- **Change:** Added an Arduino Mega API layer on the native vHIL runtime
  (I/O, timing costs, Servo, String, Serial at the configured baud rate,
  avr-libc `random()`), Arduino-style prototype generation, a Wokwi diagram
  resolver (LEDs, RGB LEDs, 7-segment displays via 74HC595 chains, bar
  graphs, servos, buttons, slide potentiometers) and a lock-step simulator
  driver. The pinned dataset copy and the base paper's prompt (copied
  verbatim from its repository at a fixed commit) were added.
- **Measured effect:** All 126 golden diagrams resolve without wiring
  problems; golden sketches show the specified timing (e.g. task 1 LEDs at
  1/6/11/16 s).

## 2026-11-11: Containing natively executed firmware

- **Observed limitation:** Compiling generated sketches to host executables
  gives untrusted code access to files, processes and the network, unlike an
  instruction-set emulator. The first attempt to run third-party programs was
  blocked by the coding assistant's safety check for this reason.
- **Change:** A source policy rejects non-Arduino interfaces; on macOS each
  firmware process runs under `sandbox-exec` with a deny-by-default profile;
  resource limits cap CPU time and forbid file writes and new processes.
  The user approved sandboxed execution before any third-party code ran.
- **Measured effect:** A deliberately escaping test program can neither
  write a file nor fork; normal firmware runs unchanged (tests in
  `tests/test_vhil_sandbox.py`).

## 2026-11-11: Reconstructing the hidden tests from Wokwi verdicts

- **Observed limitation:** Taking the dataset's test descriptions literally
  agreed with the base paper's per-test Wokwi verdicts only 65% of the time
  on the 51 tasks without inputs, and golden sketches failed about 115 of
  their own checks: description times and values are often wrong (e.g. one
  servo task is a full step early).
- **Change:** Checks are reconstructed from data: the expected state is the
  golden sketch's stable state at a check time chosen to agree with the
  released verdicts of 10 models plus a retrieval variant (1,265 programs),
  with ties broken by the described time. Input tasks use per-test action
  plans parsed from the descriptions. Agreement is estimated by
  leave-one-model-out cross-validation.
- **Measured effect:** No-input tasks reached 93.2% cross-validated test
  agreement (DeepSeek-V3: 97.0%).

## 2026-11-11: Simulator fidelity fixes found by calibration

- **Observed limitation:** 35 of 567 programs failed to build only in vHIL
  (Arduino `B...` binary constants, prototypes swallowed by comments, and
  const arrays passed to non-const parameters, which GCC's `-fpermissive`
  accepts). Input tasks agreed 81.8%, with many false passes on button tasks.
- **Change:** Added `binary.h`, fixed prototype extraction, relaxed const on
  global arrays, simulated Wokwi's default pushbutton contact bounce, read
  undriven inputs HIGH as Wokwi does (one golden sketch depends on it), and
  extracted button presses stated only in description prose.
- **Measured effect:** Build failures fell to 7 of 1,391 programs. Bounce
  alone raised input-task agreement from 81.8% to 83.5%. The final
  calibration agrees with Wokwi on 89.5% of 4,711 test cases and 88.8% of
  1,234 task verdicts (leave-one-model-out), with equal numbers of false
  passes and false fails (69 each). See `results/evaluator_agreement.json`.
- **Remaining limitation:** `int` is 32-bit natively (16-bit on AVR), and
  four checks could not be placed because the golden state was never stable.

## 2026-11-11: E2 base-paper comparison on the test split

- **Change:** Re-scored the base paper's released programs for the 100 test
  tasks with the calibrated evaluator.
- **Measured effect:** vHIL pass@1 is within 6 points of the released Wokwi
  pass@1 for every model (DeepSeek-V3 38% vs 38%; DeepSeek-R1 53% vs 58%),
  Cohen's kappa 0.64-0.86. This is in-sample for the evaluator; the
  cross-validated agreement above is the out-of-sample estimate.

## 2026-11-11: Language model availability

- **Observed limitation:** The DeepSeek key had a zero balance, downloading
  Ollama was blocked, and Gemma 4 31B (the only never-billed Gemini API
  model) failed about 88% of requests with HTTP 500/503 during the run
  window, which would have taken over 30 hours. Gemma 4 26B spent its whole
  output budget on reasoning; Gemini 2.5 Flash is closed to new users;
  Gemini 3.8 Flash took over 260 s per call and dropped connections.
- **Change:** With the user's confirmation that billing is disabled on the
  project, experiments use Gemini 3.5 Flash-Lite on the free tier
  (temperature 0, seed 42). Daily-quota errors stop a run cleanly so it can
  resume; partial Gemma runs were set aside and are not reported.
- **Measured effect:** The first Flash-Lite calls succeeded in 23-57 s with
  rare 503 retries.

## 2026-11-14 to 2026-12-05: Completing the seed-42 experiments

- **Observed limitation:** The experiment driver stopped on 2026-11-14 when
  the machine slept, with the knowledge ablation at 58/100 tasks. A local
  stash had been re-applied on `main`, leaving the Phase 1 code checked out.
- **Change:** Restored the Phase 2 branch, committed the finished runs,
  fast-forwarded `main` on GitHub to the Phase 2 branch, and restarted the
  driver, which finished the knowledge ablation.
- **Measured effect:** All five configurations are complete for seed 42:
  baseline 48, full 62, without repair 53, without intention 54, without
  knowledge 59 (pass@1 on 100 test tasks). Repair within the full run:
  48 → 62 (McNemar p = 0.0043). False-green rate 19.1% with intention vs
  46.0% without (Fisher p = 0.0012).

## 2026-12-05: Requirements audit and seed-scope experiment

- **Observed limitation:** An audit against the course documents
  (`docs/requirements/AUDIT_2026-12-05.md`) found that the seed project's
  required comparison with human-authored and automated-test baselines on
  seeded faults was missing, and that the failure analysis lacked
  representative trajectories.
- **Change:** Added E4 test adequacy (`experiments/e4_test_adequacy.py`):
  the base paper's tests (human-authored), tests derived mechanically from the
  dataset descriptions (automated) and the agent's own tests, run on seeded
  mutants and on the base paper's real programs. Added
  `experiments/case_studies.py` (two successes, two false greens, two
  exhausted repairs with trajectories) and a per-part-type breakdown.
- **Measured effect:** Knowledge helped 7-segment / shift-register tasks
  (18 vs 13 of 32) but hurt push-button tasks (13 vs 19 of 36), so its
  overall effect is small (62 vs 59, p = 0.69). The notes were not changed
  afterwards, to avoid tuning on the test split.

## 2026-12-05: Simulator start-up hangs under load

- **Observed limitation:** While three jobs shared the CPU, a firmware
  process missed the 20 s start-up deadline and the raw `TimeoutError`
  aborted a scoring run and the first test-adequacy run.
- **Change:** A start-up timeout is now handled like any other hang (the
  firmware is recorded as frozen); the adequacy experiment caches per-task
  results and resumes.
- **Measured effect:** Rescoring completed; a regression test covers
  firmware that loops inside a static initializer before `setup()`.
## First 20 development-case audit and compilation

- **Observed limitation:** The local behavioral verifier supports only two
  Uno sample tasks. All first 20 selected upstream development descriptions
  say Uno, but their circuit diagrams specify Mega.
- **Change:** Added checksum-verified development-only loading and metadata
  auditing, explicit Mega compilation, and an exploratory local-model
  compile-feedback command. The held-out task contents are not selected.
  Missing-library diagnostics are not treated as ordinary source errors.
- **Measured effect:** With AVR core 1.8.6 and Servo 1.2.2 installed, all
  20 reference sketches compiled for their diagram-specified Mega. The
  initial audit compiled 11/20 before Servo was installed; nine stopped on
  the missing header. A model-generated sketch for development case 7
  compiled on its first attempt, but inspection showed it incorrectly used
  the Servo library to drive the LED, so it is not a correct solution.
  Case 16 failed to compile in three attempts. Case 101 stopped because the
  model generated an unavailable `SevenSegmentDisplay.h` dependency.
  A broader compile-only batch was stopped after starting case 22, because
  compilation alone was not a useful proxy for the required behavior.
  The full test suite passed 127 tests with the real Arduino toolchain,
  AVR8js and the pinned dataset enabled; warnings remain.
- **Remaining limitation:** Compilation does not establish correctness.
  Zero of these 20 cases has a validated Mega simulator, circuit adapter, and
  benchmark-test adapter. The generated examples are exploratory, not a
  behavioral benchmark or E1–E6, and the description/diagram mismatch
  remains unresolved.
- **Simulation option:** [Wokwi CI documentation](https://raw.githubusercontent.com/wokwi/wokwi-docs/main/docs/wokwi-ci/getting-started.md)
  says its standard simulator runs in the cloud and receives firmware
  binaries. It was not used for this local-only work. On-premise availability
  is unverified.

## 2026-11-11: Bounded Mega case 7 endpoint checks

- **Observed limitation:** Compile success was not a useful proxy for
  behavioral correctness; the case 7 generated sketch used Servo for an LED.
- **Change:** Added a narrowly configured local AVR8js ATmega2560 runner
  with Mega flash/SRAM, ADC channels 3–5, pin 2 and selected timers. Added a
  strict adapter for case 7's diagram and its five static endpoint tests.
  Each scenario starts from reset and measures output over 50–100 ms.
- **Measured effect:** The reference passed all five endpoint checks; the
  previously generated Servo-based sketch failed all five in the experimental
  simulator. Controlled firmware exercises approximately 50% PWM, timer-5
  Servo pulses, reversed bounds, wrong pin, always-on, always-off and an
  unconfigured output. Uno simulation regression tests remain in the suite.
- **Validation:** The full suite passed 134 tests before the final
  threshold-check refactoring; afterward, 28 focused tests passed including
  exact 1% and 99% boundaries, Mega integration and Uno regression tests.
  Existing test warnings remain.
- **Remaining limitation:** This is not a complete Mega or electrical circuit
  model. It does not cover every peripheral or verify startup, dynamic inputs,
  or general brightness behavior. The five tests and tolerances cannot
  establish task correctness, and unsupported firmware may behave differently
  on hardware. Nineteen other development cases lack behavioral adapters.

## 2026-11-11: Expanded bounded development adapters

- **Change:** Added limited Mega checks for cases 16, 22, 29, 35, 36 and 44;
  shared the Mega hardware and 74HC595 model and added stricter case 7 static
  brightness and dynamic input checks. Case 16 uses chosen 60 ms button
  pulses. Cases 35/36 use specified states and a chosen intermediate check.
  Case 44 interprets its repeated 0.5 times as a wait per state and adds an
  optional asymmetric intermediate display check. These choices are bounded
  adapter behavior, not an assertion that every upstream test specifies
  executable stimulus timing.
- **Model experiment:** Two repair runs starting from the earlier Servo-based
  case 7 sketch exhausted three attempts. A separate run from scratch passed
  eleven static checks on its first attempt; its candidate also passed the
  later four transition windows. This is a development example, not a
  general pass rate. Trajectories are retained locally under ignored `output/`.
- **Feedback detail:** Failed transition feedback now includes the applied
  input sequence and observation windows, distinguishing a failure after
  changing inputs from a failure in a fresh static run.
- **Reference audit:** Of seven reference sketches, six passed their chosen
  bounded checks and case 44 failed. Its maximum-value test expects nine
  bar LEDs on, but the supplied reference maps 99 to ten LEDs. A corrected
  `value / 10` control passed the same checks. This is an observed discrepancy,
  not a claim that the benchmark reference is universally wrong.
- **Validation:** Added wrong-pin, always-on/off, binary-brightness,
  setup-only, swapped-display and unconfigured-output controls. The intermediate
  Mega pin-4 PWM test exposed an incorrect timer-0 channel mapping; checking
  the Arduino Mega board definition showed pin 4 uses timer 0B, and the
  configuration was corrected. Shift register bits start unknown until
  clocked in, and unclocked and seven-bit latches are negative controls. Timer
  1, 2 and 4 output/interrupt use now
  stops explicitly instead of silently simulating those unmodeled features;
  other unsupported features are not exhaustively detected. The full
  real-toolchain suite passed 162 tests (19 warnings).
- **Limitations:** Only seven of the first twenty have these partial adapters;
  all lack full hardware/circuit or comprehensive behavioral verification.
  Case 101 remains unsupported: its listed times, LED states and countdown
  states are inconsistent with the stated 2-second alternation and 4-second
  countdown. No held-out cases were used, and this work is not E1–E6.
