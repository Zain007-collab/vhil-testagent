import json

import httpx
import pytest

from simloop.agents.gemini import GeminiClient, LLMError

MESSAGES = [{"role": "system", "content": "SYS"}, {"role": "user", "content": "Write code"}]


def reply(parts, **extra):
    return httpx.Response(200, json={
        "candidates": [{"content": {"parts": parts, "role": "model"}, "finishReason": "STOP"}],
        "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 5, "thoughtsTokenCount": 7},
        "modelVersion": "gemma-4-31b-it", **extra,
    })


def client_for(handler, **kwargs):
    http = httpx.Client(transport=httpx.MockTransport(handler))
    return GeminiClient(api_key="test-key", client=http, sleep=lambda s: None, **kwargs)


def test_gemma_request_merges_system_text_and_separates_thoughts():
    seen = []

    def handler(request):
        seen.append(request)
        return reply([{"text": "thinking", "thought": True}, {"text": "```arduino\nx\n```"}])

    result = client_for(handler, model="gemma-4-31b-it").complete(MESSAGES)
    body = json.loads(seen[0].content)
    assert seen[0].url.path == "/v1/models/gemma-4-31b-it:generateContent"
    assert seen[0].headers["x-goog-api-key"] == "test-key"
    assert "key=" not in str(seen[0].url)
    assert "systemInstruction" not in body
    assert body["contents"][0]["parts"][0]["text"] == "SYS\n\nWrite code"
    assert body["generationConfig"] == {"temperature": 0.0, "maxOutputTokens": 8192, "seed": 42}
    assert result.text == "```arduino\nx\n```"
    assert result.thoughts == "thinking"
    assert (result.prompt_tokens, result.output_tokens, result.thought_tokens) == (10, 5, 7)


def test_gemini_models_use_system_instruction():
    seen = []

    def handler(request):
        seen.append(json.loads(request.content))
        return reply([{"text": "ok"}])

    client_for(handler, model="gemini-2.5-flash").complete(MESSAGES)
    assert seen[0]["systemInstruction"] == {"parts": [{"text": "SYS"}]}


def test_transient_errors_are_retried():
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(429 if len(calls) == 1 else 500 if len(calls) == 2 else 200,
                              json={} if len(calls) < 3 else None) if len(calls) < 3 else reply([{"text": "ok"}])

    result = client_for(handler).complete(MESSAGES)
    assert result.text == "ok"
    assert result.attempts == 3


def test_client_errors_fail_without_retry():
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(400, json={"error": {"message": "bad"}})

    with pytest.raises(LLMError, match="HTTP 400"):
        client_for(handler).complete(MESSAGES)
    assert len(calls) == 1


def test_missing_key_is_reported(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(LLMError, match="GEMINI_API_KEY"):
        GeminiClient()
