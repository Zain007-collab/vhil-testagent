"""Gemini API client (Google AI Studio) used for the EmbedBench experiments.

The default model is Gemini 3.5 Flash-Lite on the free tier (no billing on
the project). Gemma 4 31B, which is never billed, was tried first but failed
most requests with server errors during the experiment window (see
docs/devlog.md). Requests go to the stable v1 endpoint with the key in a header (never in
the URL). Thought parts returned by reasoning models are kept separately so
trajectories record reasoning without mixing it into the extracted code.
"""

from __future__ import annotations

import logging
import os
import random
import time
from dataclasses import dataclass, field
from typing import Any

import httpx

API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
DEFAULT_MODEL = "gemini-3.5-flash-lite"
RETRY_STATUS = {429, 500, 502, 503, 504}
log = logging.getLogger("simloop.llm")


class LLMError(RuntimeError):
    pass


@dataclass
class Completion:
    text: str
    thoughts: str
    model: str
    model_version: str | None
    finish_reason: str | None
    prompt_tokens: int | None
    output_tokens: int | None
    thought_tokens: int | None
    latency_s: float
    attempts: int
    raw_usage: dict[str, Any] = field(default_factory=dict)


def _to_contents(messages: list[dict[str, str]], model: str) -> tuple[list[dict], dict | None]:
    """Gemma rejects system instructions, so the system text leads the first user turn."""
    system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
    contents = []
    for m in messages:
        if m["role"] == "system":
            continue
        role = "model" if m["role"] == "assistant" else "user"
        contents.append({"role": role, "parts": [{"text": m["content"]}]})
    if system and model.startswith("gemma"):
        if contents and contents[0]["role"] == "user":
            contents[0]["parts"][0]["text"] = system + "\n\n" + contents[0]["parts"][0]["text"]
        return contents, None
    return contents, ({"parts": [{"text": system}]} if system else None)


def _quota_info(response: httpx.Response) -> tuple[str, float | None]:
    """Quota id/limit and server-suggested retry delay from a 429 response."""
    try:
        details = response.json().get("error", {}).get("details", [])
    except ValueError:
        return response.text[:200], None
    quota, delay = [], None
    for d in details:
        kind = d.get("@type", "")
        if kind.endswith("QuotaFailure"):
            for v in d.get("violations", []):
                quota.append(f"{v.get('quotaId', '')}={v.get('quotaValue', '?')}")
        elif kind.endswith("RetryInfo"):
            text = str(d.get("retryDelay", "")).rstrip("s")
            try:
                delay = float(text)
            except ValueError:
                delay = None
    return ", ".join(quota) or "rate limited", delay


class GeminiClient:
    def __init__(
        self, model: str = DEFAULT_MODEL, *, api_key: str | None = None, temperature: float = 0.0,
        seed: int | None = 42, max_output_tokens: int = 8192, timeout_s: float = 300,
        max_retries: int = 8, client: httpx.Client | None = None, sleep=time.sleep,
    ) -> None:
        self.model = model
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY", "")
        if not self.api_key:
            raise LLMError("GEMINI_API_KEY is not set")
        self.temperature = temperature
        self.seed = seed
        self.max_output_tokens = max_output_tokens
        self.timeout_s = timeout_s
        self.max_retries = max_retries
        self._client = client
        self._sleep = sleep

    def settings(self) -> dict[str, Any]:
        return {"model": self.model, "temperature": self.temperature, "seed": self.seed,
                "max_output_tokens": self.max_output_tokens, "endpoint": API_URL.format(model=self.model)}

    def complete(self, messages: list[dict[str, str]]) -> Completion:
        contents, system = _to_contents(messages, self.model)
        config: dict[str, Any] = {"temperature": self.temperature, "maxOutputTokens": self.max_output_tokens}
        if self.seed is not None:
            config["seed"] = self.seed
        body: dict[str, Any] = {"contents": contents, "generationConfig": config}
        if system:
            body["systemInstruction"] = system
        url = API_URL.format(model=self.model)
        headers = {"x-goog-api-key": self.api_key, "Content-Type": "application/json"}
        client = self._client or httpx.Client(timeout=self.timeout_s, trust_env=False)
        start = time.monotonic()
        last_error = ""
        try:
            for attempt in range(1, self.max_retries + 1):
                sent = time.monotonic()
                try:
                    response = client.post(url, json=body, headers=headers)
                except httpx.HTTPError as exc:
                    last_error = f"{type(exc).__name__}: {exc}"
                else:
                    if response.status_code == 200:
                        log.info("%s attempt %d ok in %.1fs", self.model, attempt, time.monotonic() - sent)
                        return self._parse(response.json(), start, attempt)
                    last_error = f"HTTP {response.status_code}: {response.text[:300]}"
                    if response.status_code not in RETRY_STATUS:
                        raise LLMError(last_error)
                    if response.status_code == 429:
                        quota, delay = _quota_info(response)
                        last_error = f"HTTP 429: {quota}"
                        if "perday" in quota.lower():
                            raise LLMError(f"daily quota exhausted: {quota}")
                        if delay is not None and attempt < self.max_retries:
                            log.warning("%s rate limited (%s); waiting %.0fs", self.model, quota, delay)
                            self._sleep(delay + random.uniform(0, 2))
                            continue
                log.warning("%s attempt %d failed after %.1fs: %s", self.model, attempt, time.monotonic() - sent,
                            last_error.splitlines()[0][:120])
                if attempt < self.max_retries:
                    self._sleep(min(120.0, 4.0 * 2 ** (attempt - 1)) + random.uniform(0, 1))
        finally:
            if self._client is None:
                client.close()
        raise LLMError(f"Gemini request failed after {self.max_retries} attempts: {last_error}")

    def _parse(self, data: dict[str, Any], start: float, attempt: int) -> Completion:
        candidates = data.get("candidates") or []
        if not candidates:
            feedback = data.get("promptFeedback", {})
            raise LLMError(f"No candidates returned: {feedback}")
        candidate = candidates[0]
        parts = (candidate.get("content") or {}).get("parts") or []
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        thoughts = "".join(p.get("text", "") for p in parts if p.get("thought"))
        usage = data.get("usageMetadata") or {}
        return Completion(
            text=text, thoughts=thoughts, model=self.model, model_version=data.get("modelVersion"),
            finish_reason=candidate.get("finishReason"), prompt_tokens=usage.get("promptTokenCount"),
            output_tokens=usage.get("candidatesTokenCount"), thought_tokens=usage.get("thoughtsTokenCount"),
            latency_s=time.monotonic() - start, attempts=attempt, raw_usage=usage,
        )
