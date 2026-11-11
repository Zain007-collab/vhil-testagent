"""Local model provider for the fixed AVR blink task."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx

from simloop.agents.knowledge import retrieve_documentation
from simloop.agents.test_intention import BlinkCheckIntention
from simloop.baselines.baseline_b0 import _build_prompt, _strip_fences
from simloop.state import Platform, TaskSpec

MODEL = "qwen2.5-coder:3b"
MODEL_DIGEST = "f72c60cabf6237b07f6e632b2c48d533cef25eda2efbd34bed21c5e9c01e6225"
OLLAMA_URL = "http://127.0.0.1:11485"
SYSTEM = (
    "Write complete Arduino Uno firmware. Return only source code, no markdown or explanation. "
    "The firmware must define setup() and loop()."
)
SAMPLE_DIR = Path(__file__).resolve().parents[3] / "data/embedbench_samples"


def _generate(client: httpx.Client, payload: dict[str, Any]) -> dict[str, Any]:
    tags_response = client.get(f"{OLLAMA_URL}/api/tags", timeout=10)
    tags_response.raise_for_status()
    tags = tags_response.json()
    if not isinstance(tags, dict) or not isinstance(tags.get("models"), list):
        raise RuntimeError("Local model server returned an invalid model list")
    models = [item for item in tags["models"] if isinstance(item, dict) and item.get("name") == MODEL]
    if len(models) != 1 or models[0].get("digest") != MODEL_DIGEST:
        raise RuntimeError(f"Local model {MODEL} is missing or does not match the pinned digest")
    response = client.post(f"{OLLAMA_URL}/api/generate", json=payload, timeout=300)
    response.raise_for_status()
    data = response.json()
    if not isinstance(data, dict):
        raise RuntimeError("Local model returned an invalid response")
    return data


class LocalBlinkProvider:
    """Generate an initial sketch and revise it after verifier feedback."""

    def __init__(
        self, task: TaskSpec, *, with_knowledge: bool = False, with_intention: bool = False,
        initial_source: str | None = None, client: httpx.Client | None = None,
        scenario: str = "blink",
    ) -> None:
        if task.platform != Platform.AVR_ATMEGA328P:
            raise ValueError("The local blink provider supports only Arduino Uno AVR")
        allowed_tasks = {"blink": "case_001_led_blink", "button": "case_002_button_debounce"}
        if scenario not in allowed_tasks or task.task_id != allowed_tasks[scenario]:
            raise ValueError("Only the included matching AVR blink and button tasks are supported")
        reference = TaskSpec.model_validate_json((SAMPLE_DIR / allowed_tasks[scenario] / "spec.json").read_text(encoding="utf-8"))
        if task != reference:
            raise ValueError("Task specification differs from the included verifier scenario")
        self.task = task
        self.scenario = scenario
        self.with_knowledge = with_knowledge
        self.with_intention = with_intention
        self.client = client
        if initial_source is not None and not initial_source.strip():
            raise ValueError("Initial sketch must be non-empty")
        self.initial_source = initial_source
        self.last_source: str | None = None
        self.metadata: dict[str, Any] = {}

    def next_candidate(self, feedback: str | None) -> str:
        if (self.last_source is None) != (feedback is None):
            raise ValueError("Feedback must follow an initial candidate")
        if self.last_source is None and self.initial_source is not None:
            self.last_source = self.initial_source
            self.metadata = {
                "action": "verify_supplied_sketch",
                "with_knowledge": self.with_knowledge,
                "with_intention": self.with_intention,
            }
            return self.initial_source
        prompt = _build_prompt(self.task)
        if self.with_knowledge:
            docs = retrieve_documentation(self.task.platform.value, [c.type for c in self.task.components])
            prompt += "\n\nPlatform knowledge:\n" + json.dumps(docs, sort_keys=True)
        if self.with_intention:
            if self.scenario == "blink":
                intention = BlinkCheckIntention()
                prompt += (
                    f"\n\nVerification intention: pin {intention.pin} should alternate every "
                    f"{intention.dwell_ms} ms within {intention.tolerance_ms} ms tolerance "
                    f"during a {intention.duration_ms} ms bounded simulation."
                )
            else:
                prompt += (
                    "\n\nVerification intention: pin 2 is active-low; pin 13 starts low "
                    "and toggles once per confirmed press. Ignore brief low pulses and "
                    "do not treat an unstable release as a new press."
                )
        if feedback is not None:
            prompt += (
                "\n\nThe previous sketch failed verification. Fix the issue and return the entire sketch."
                f"\nObserved feedback: {feedback}\nPrevious sketch:\n{self.last_source}"
            )
        payload = {
            "model": MODEL, "system": SYSTEM, "prompt": prompt, "stream": False,
            "options": {"temperature": 0, "seed": 42, "num_predict": 1024},
        }
        try:
            if self.client is not None:
                data = _generate(self.client, payload)
            else:
                with httpx.Client(trust_env=False, timeout=300) as client:
                    data = _generate(client, payload)
        except (httpx.HTTPError, ValueError) as exc:
            raise RuntimeError(f"Local model request failed: {exc}") from exc
        if not isinstance(data, dict) or not isinstance(data.get("response"), str) or data.get("done") is not True:
            raise RuntimeError("Local model returned an invalid or incomplete response")
        if data.get("done_reason") == "length":
            raise RuntimeError(
                f"Local model output was truncated at num_predict={payload['options']['num_predict']} tokens"
            )
        source = _strip_fences(data["response"])
        if not source.strip():
            raise RuntimeError("Local model returned an empty sketch")
        self.last_source = source
        self.metadata = {
            "action": "generate" if feedback is None else "repair_after_verification_failure",
            "model": MODEL,
            "model_digest": MODEL_DIGEST,
            "system": SYSTEM,
            "prompt": prompt,
            "raw_response": data["response"],
            "options": payload["options"],
            "prompt_eval_count": data.get("prompt_eval_count"),
            "eval_count": data.get("eval_count"),
            "total_duration_ns": data.get("total_duration"),
            "done_reason": data.get("done_reason"),
            "with_knowledge": self.with_knowledge,
            "with_intention": self.with_intention,
            "scenario": self.scenario,
        }
        return source

    def candidate_metadata(self) -> dict[str, Any]:
        return dict(self.metadata)
