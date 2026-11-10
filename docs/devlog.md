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
