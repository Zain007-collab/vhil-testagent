# SimLoop — Phase 1 Deliverable C

**Project G2-02** | SimLoop: A Simulator-in-the-Loop Multi-Agent System for Self-Verified Embedded Firmware Generation

| Field | Value |
|-------|-------|
| Base paper | EmbedAgent (ICSE 2026) / EmbedBench |
| Developer (Deliverable C) | Muhammad Zain — Roll No. 23I-0700 |
| Repository | https://github.com/Zain007-collab/vhil-testagent |

---

## Repository Structure

```
vhil-testagent/
├── config/settings.yaml          # Model, Wokwi, compiler, and budget config
├── data/embedbench_samples/      # EmbedBench task cases
│   ├── case_001_led_blink/
│   └── case_002_button_debounce/
├── src/simloop/
│   ├── state.py                  # Typed Pydantic state contracts (Section B.8)
│   ├── harness/
│   │   ├── compiler.py           # avr-gcc / arm-gcc wrapper + mock fallback
│   │   └── wokwi_runner.py       # Wokwi simulation runner + mock mode
│   ├── baselines/
│   │   └── baseline_b0.py        # Baseline B0: single-shot LLM + eval
│   └── agents/
│       ├── test_intention.py     # Stub — Asif's TestIntentionAgent
│       └── knowledge.py          # Stub — Asif's KnowledgeAgent
└── run.py                        # CLI entry point
```

---

## Setup

### Prerequisites
- Python 3.10+
- (Optional) Anthropic API key for live LLM calls
- (Optional) Wokwi API key for live simulation

### Install dependencies

```bash
pip install -r requirements.txt
```

---

## Running the CLI

### Single task — fully offline mock mode (no API keys required)

```bash
python run.py --task case_001_led_blink --baseline b0 --mock
```

### Single task — live LLM call

```bash
export ANTHROPIC_API_KEY=sk-ant-...
python run.py --task case_002_button_debounce --baseline b0
```

### Evaluate all sample tasks

```bash
python run.py --eval --baseline b0 --mock
```

### Options

| Flag | Default | Description |
|------|---------|-------------|
| `--task` | `case_001_led_blink` | Task folder name under `data/embedbench_samples/` |
| `--baseline` | `b0` | Baseline to run (`b0` implemented) |
| `--mock` | off | Skip real LLM + Wokwi calls; use offline mocks |
| `--eval` | off | Run all sample tasks and print pass@1 table |
| `--model` | `claude-sonnet-4-6` | Anthropic model ID |
| `--verbose` | off | Enable debug logging |

---

## Baseline B0 Description

Baseline B0 (`src/simloop/baselines/baseline_b0.py`) implements the single-shot
greedy generation flow from EmbedAgent:

1. **Prompt construction** — builds a structured prompt from `TaskSpec` (platform, pin mapping, behavioural requirements).
2. **LLM call** — calls the Anthropic API once at temperature 0.
3. **Compile** — runs the output through the compiler harness (mock or real gcc).
4. **Simulate** — submits the binary to the Wokwi runner; parses the GPIO trace.
5. **Verdict** — reports pass@1 based on assertion evaluation.

This is the control baseline. Multi-agent improvements (repair loops, knowledge retrieval, test-intention agents) are implemented in subsequent deliverables.

---

## State Schema (Section B.8)

Key types in `src/simloop/state.py`:

| Type | Purpose |
|------|---------|
| `TaskSpec` | Immutable hardware + behaviour specification |
| `Schematic` | Wokwi-compatible diagram descriptor |
| `CodeDraft` | One LLM-generated firmware candidate |
| `BuildResult` | Compiler output (status, hex path, errors) |
| `RunResult` | Simulation outcome (GPIO trace, assertions, verdict) |
| `RepairHistory` | Log of LLM repair rounds |
| `BudgetTracker` | Tracks LLM calls, tokens, and round limits |
| `AgentState` | Central mutable envelope passed through the agent graph |

---

## Adding New Tasks

1. Create a folder under `data/embedbench_samples/case_XXX_<name>/`.
2. Add `spec.json` (see existing cases for schema) and `golden_sketch.ino`.
3. Run `python run.py --task case_XXX_<name> --baseline b0 --mock`.
