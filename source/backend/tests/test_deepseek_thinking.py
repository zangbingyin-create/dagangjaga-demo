"""Regression tests for the reasoning-model empty-content failure (2026-12-06).

Root cause found while re-running the 45-case evaluation: `deepseek-flash` is a
reasoning model that spent the whole `max_tokens` budget on `reasoning_content`
and returned `content=""` with `finish_reason="length"`. The API layer then
silently degraded to the rule-based fallback (12/45 cases), which destroyed
field accuracy and risk-code recall.

These tests pin the two defences so the regression cannot come back:
1. structured extraction sends `thinking={"type": "disabled"}` by default;
2. an empty reply is retried once instead of falling back immediately;
3. providers that reject the thinking field (HTTP 400) are retried without it.
"""

from __future__ import annotations

import dataclasses
import json

import httpx
import pytest

from app.config import settings
from app.schemas import InternalExtraction
from app.services import deepseek as deepseek_module
from app.services.deepseek import DeepSeekService, ModelRequestFailed

VALID = json.dumps(
    {
        "language": "ms",
        "customer_name": "Aisyah",
        "items": [{"raw_name": "Rice 5kg", "qty": 2, "unit_price": 12.5}],
        "confidence": 0.9,
    }
)


class _Response:
    def __init__(self, status_code: int, body: dict):
        self.status_code = status_code
        self._body = body
        self.text = json.dumps(body)

    def json(self):
        return self._body


def _completion(content: str, finish_reason: str = "stop", reasoning_tokens: int | None = None) -> _Response:
    usage: dict = {"prompt_tokens": 700, "completion_tokens": 200, "total_tokens": 900}
    if reasoning_tokens is not None:
        usage["completion_tokens_details"] = {"reasoning_tokens": reasoning_tokens}
    return _Response(
        200,
        {
            "choices": [{"message": {"role": "assistant", "content": content}, "finish_reason": finish_reason}],
            "usage": usage,
        },
    )


@pytest.fixture()
def service(monkeypatch):
    # Settings is a frozen dataclass, so tests swap the module-level instance
    # instead of mutating fields (monkeypatch could not undo a frozen setattr).
    monkeypatch.setattr(
        deepseek_module,
        "settings",
        dataclasses.replace(settings, api_key="test-key", disable_thinking=True),
    )
    return DeepSeekService()


def test_thinking_is_disabled_for_structured_extraction(service, monkeypatch):
    seen: list[dict] = []

    def fake_post(url, headers=None, json=None, timeout=None):
        seen.append(json)
        return _completion(VALID)

    monkeypatch.setattr(httpx, "post", fake_post)
    service.complete_json("sys", "user", InternalExtraction, max_tokens=1200)

    assert seen[0]["thinking"] == {"type": "disabled"}


def test_empty_content_is_retried_once_instead_of_falling_back(service, monkeypatch):
    calls = {"n": 0}

    def fake_post(url, headers=None, json=None, timeout=None):
        calls["n"] += 1
        if calls["n"] == 1:
            # Exactly the observed failure: reasoning ate max_tokens, content empty.
            return _completion("", finish_reason="length", reasoning_tokens=1200)
        return _completion(VALID)

    monkeypatch.setattr(httpx, "post", fake_post)
    parsed, _elapsed, _model = service.complete_json("sys", "user", InternalExtraction, max_tokens=1200)

    assert parsed.items[0].raw_name == "Rice 5kg"
    assert calls["n"] == 2


def test_empty_content_twice_surfaces_diagnostics(service, monkeypatch):
    def fake_post(url, headers=None, json=None, timeout=None):
        return _completion("", finish_reason="length", reasoning_tokens=1200)

    monkeypatch.setattr(httpx, "post", fake_post)
    with pytest.raises(ModelRequestFailed) as excinfo:
        service.complete_json("sys", "user", InternalExtraction, max_tokens=1200)

    message = str(excinfo.value)
    assert "empty JSON response" in message
    assert "finish_reason" in message and "length" in message
    assert "reasoning_tokens=1200" in message


def test_provider_rejecting_thinking_field_is_retried_without_it(service, monkeypatch):
    seen: list[dict] = []

    def fake_post(url, headers=None, json=None, timeout=None):
        seen.append(dict(json))
        if "thinking" in json:
            return _Response(400, {"error": {"message": "unknown field thinking"}})
        return _completion(VALID)

    monkeypatch.setattr(httpx, "post", fake_post)
    parsed, _elapsed, _model = service.complete_json("sys", "user", InternalExtraction, max_tokens=1200)

    assert parsed.items[0].raw_name == "Rice 5kg"
    assert "thinking" in seen[0]
    assert "thinking" not in seen[-1]


def test_thinking_can_be_reenabled_by_configuration(service, monkeypatch):
    monkeypatch.setattr(
        deepseek_module,
        "settings",
        dataclasses.replace(settings, api_key="test-key", disable_thinking=False),
    )
    seen: list[dict] = []

    def fake_post(url, headers=None, json=None, timeout=None):
        seen.append(json)
        return _completion(VALID)

    monkeypatch.setattr(httpx, "post", fake_post)
    service.complete_json("sys", "user", InternalExtraction, max_tokens=1200)

    assert "thinking" not in seen[0]
