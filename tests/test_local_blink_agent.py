import json
from pathlib import Path

import httpx
import pytest

from simloop.agents.local_blink import LocalBlinkProvider, MODEL, MODEL_DIGEST, OLLAMA_URL
from simloop.pipeline import run_replay
from simloop.state import Platform, TaskSpec

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "data/embedbench_samples/case_001_led_blink/spec.json"


def task():
    return TaskSpec.model_validate_json(SPEC.read_text())


def client_for(generate):
    def handle(request):
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": MODEL, "digest": MODEL_DIGEST}]})
        return generate(request)

    return httpx.Client(transport=httpx.MockTransport(handle), trust_env=False)


def test_model_receives_feedback_and_enabled_components(tmp_path, monkeypatch):
    requests = []

    def generate(request):
        requests.append(json.loads(request.content))
        assert str(request.url) == f"{OLLAMA_URL}/api/generate"
        source = "first sketch" if len(requests) == 1 else "revised sketch"
        return httpx.Response(200, json={"response": source, "done": True, "eval_count": 12})

    client = client_for(generate)
    provider = LocalBlinkProvider(task(), with_knowledge=True, with_intention=True, client=client)
    results = iter([False, True])
    monkeypatch.setattr(
        "simloop.pipeline.verify_avr",
        lambda *args: {"evaluation": {"passed": next(results), "reason": "wrong timing"}},
    )
    report = run_replay("blink", provider, tmp_path, candidate_metadata=provider.candidate_metadata)
    assert report["status"] == "bounded_pass"
    assert len(requests) == 2
    assert requests[0]["model"] == MODEL
    assert "Platform knowledge" in requests[0]["prompt"]
    assert "Verification intention" in requests[0]["prompt"]
    assert "Observed feedback: wrong timing" in requests[1]["prompt"]
    assert "first sketch" in requests[1]["prompt"]
    assert report["attempts"][1]["provider_metadata"]["raw_response"] == "revised sketch"
    assert report["attempts"][1]["feedback_from_previous_attempt"] == "wrong timing"
    assert json.loads((tmp_path / "trajectory.json").read_text()) == report


def test_components_are_disabled_without_flags():
    requests = []

    def generate(request):
        requests.append(json.loads(request.content))
        return httpx.Response(200, json={"response": "void loop() {}", "done": True})

    client = client_for(generate)
    provider = LocalBlinkProvider(task(), client=client)
    provider.next_candidate(None)
    assert "Platform knowledge" not in requests[0]["prompt"]
    assert "Verification intention" not in requests[0]["prompt"]
    assert not provider.candidate_metadata()["with_knowledge"]


def test_supplied_sketch_is_verified_before_model_repair():
    requests = []

    def generate(request):
        requests.append(json.loads(request.content))
        return httpx.Response(200, json={"response": "repaired sketch", "done": True})

    client = client_for(generate)
    provider = LocalBlinkProvider(task(), initial_source="incorrect sketch", client=client)
    assert provider.next_candidate(None) == "incorrect sketch"
    assert not requests
    assert provider.candidate_metadata()["action"] == "verify_supplied_sketch"
    assert provider.next_candidate("wrong timing") == "repaired sketch"
    assert "incorrect sketch" in requests[0]["prompt"]
    assert "wrong timing" in requests[0]["prompt"]
    assert provider.candidate_metadata()["action"] == "repair_after_verification_failure"


@pytest.mark.parametrize("response", [
    httpx.Response(200, json={"response": "", "done": True}),
    httpx.Response(200, json={"response": "code", "done": False}),
    httpx.Response(200, json={"response": "void setup() {", "done": True, "done_reason": "length"}),
    httpx.Response(500, text="failure"),
])
def test_bad_model_responses_fail_explicitly(response):
    client = client_for(lambda request: response)
    provider = LocalBlinkProvider(task(), client=client)
    with pytest.raises(RuntimeError, match="Local model"):
        provider.next_candidate(None)


def test_wrong_model_digest_stops_before_prompt_is_sent():
    def handle(request):
        assert request.url.path == "/api/tags"
        return httpx.Response(200, json={"models": [{"name": MODEL, "digest": "wrong"}]})

    client = httpx.Client(transport=httpx.MockTransport(handle), trust_env=False)
    with pytest.raises(RuntimeError, match="pinned digest"):
        LocalBlinkProvider(task(), client=client).next_candidate(None)


def test_rejects_bad_feedback_and_unsupported_platform():
    spec = task()
    spec.platform = Platform.ESP32
    with pytest.raises(ValueError, match="only Arduino"):
        LocalBlinkProvider(spec)
    with pytest.raises(ValueError, match="Feedback"):
        LocalBlinkProvider(task()).next_candidate("early feedback")
    modified = task()
    modified.description = "Blink at 250 ms"
    with pytest.raises(ValueError, match="differs"):
        LocalBlinkProvider(modified)


def test_button_provider_includes_matching_intention_and_knowledge():
    spec = TaskSpec.model_validate_json(
        (ROOT / "data/embedbench_samples/case_002_button_debounce/spec.json").read_text()
    )
    requests = []
    def generate(request):
        requests.append(json.loads(request.content))
        return httpx.Response(200, json={"response": "code", "done": True})
    provider = LocalBlinkProvider(
        spec, scenario="button", with_intention=True, with_knowledge=True, client=client_for(generate),
    )
    provider.next_candidate(None)
    assert "unstable release" in requests[0]["prompt"]
    assert "software_debounce" in requests[0]["prompt"]
    with pytest.raises(ValueError, match="matching"):
        LocalBlinkProvider(spec)
