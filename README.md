# SimLoop — Phase 1 Deliverable C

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
│   │   ├── compiler.py               # avr-gcc / arm-gcc wrapper + mock fallback
│   │   ├── wokwi_runner.py           # Wokwi simulation runner + mock mode
│   │   └── mutant_generator.py       # 5 mutation operators for false-green testing
│   ├── baselines/
│   │   └── baseline_b0.py            # Baseline B0: single-shot LLM + eval
│   └── agents/
│       ├── test_intention.py         # Test Intention Agent (Gap 2)
│       └── knowledge.py              # Knowledge Retrieval Agent (Gap 3)
└── run.py                            # CLI entry point
```

---

## Setup & Quickstart

### Prerequisites
- Python 3.10+
- (Optional) Anthropic API key for live LLM calls (`ANTHROPIC_API_KEY`)
- (Optional) Wokwi API key for live simulation

### Install dependencies

```bash
pip install -r requirements.txt
```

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

### 4. Live LLM Generation (Requires ANTHROPIC_API_KEY)

```bash
python run.py --task case_001_led_blink --baseline b0
```

---

## Research Gaps Implemented in Phase 1 Baseline

1. **Gap 1 (Simulator-in-the-Loop Repair Baseline B0)**:
   - Evaluates single-shot prompt-and-simulate execution against EmbedBench tasks to serve as comparison baseline for multi-turn repair in Phase 2.
2. **Gap 2 (Test-Intention & Mutation Testing)**:
   - `test_intention.py` converts natural language requirements into structured stimulus-response intentions with a 2-second dwell hold.
   - `mutant_generator.py` introduces 5 mutation operators (*constant change, boundary shift, delay removal, pin swap, debounce removal*) to quantify the false-green rate.
3. **Gap 3 (Version-Pinned Knowledge Grounding)**:
   - `knowledge.py` provides pinned SDK headers, API signatures, and gotchas for ESP-IDF v5.1 and AVR to eliminate platform syntax mismatch.
