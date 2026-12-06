from __future__ import annotations

import json
import time
from typing import TypeVar, Type

import httpx
from pydantic import BaseModel, ValidationError

from app.config import settings
from app.prompts import REPAIR_SYSTEM_PROMPT

T = TypeVar("T", bound=BaseModel)


class DeepSeekUnavailable(RuntimeError):
    pass


class ModelRequestFailed(RuntimeError):
    pass


class DeepSeekService:
    """Small HTTP client for DeepSeek's OpenAI-compatible chat-completions endpoint."""

    @property
    def configured(self) -> bool:
        return bool(settings.api_key)

    @property
    def backup_configured(self) -> bool:
        return bool(settings.backup_api_key and settings.backup_base_url and settings.backup_model)

    def complete_json(self, system_prompt: str, user_prompt: str, schema: Type[T], max_tokens: int = 1400) -> tuple[T, int, str]:
        if not self.configured:
            raise DeepSeekUnavailable("DEEPSEEK_API_KEY is not configured")

        started = time.perf_counter()
        raw, used_model = self._request_with_failover(system_prompt, user_prompt, max_tokens=max_tokens)
        elapsed_ms = int((time.perf_counter() - started) * 1000)

        try:
            parsed = self._parse_and_validate(raw, schema)
            return parsed, elapsed_ms, used_model
        except (ValueError, ValidationError, json.JSONDecodeError) as first_error:
            # Handbook fallback L1: feed the invalid output/error back once for repair.
            repair_user = (
                "The previous output was invalid. Repair it to match the required JSON schema.\n"
                f"Validation error: {str(first_error)[:1200]}\n"
                f"Invalid output:\n{raw[:6000]}"
            )
            started = time.perf_counter()
            repaired, repair_model = self._request_with_failover(
                REPAIR_SYSTEM_PROMPT + "\n\n" + system_prompt,
                repair_user,
                max_tokens=max_tokens,
            )
            elapsed_ms += int((time.perf_counter() - started) * 1000)
            parsed = self._parse_and_validate(repaired, schema)
            return parsed, elapsed_ms, repair_model

    def _request_with_failover(self, system_prompt: str, user_prompt: str, max_tokens: int) -> tuple[str, str]:
        try:
            return self._request(
                settings.base_url,
                settings.api_key,
                settings.model,
                system_prompt,
                user_prompt,
                max_tokens,
            ), settings.model
        except (httpx.TimeoutException, httpx.HTTPError, ModelRequestFailed) as primary_error:
            if not self.backup_configured:
                raise
            try:
                backup_output = self._request(
                    settings.backup_base_url,
                    settings.backup_api_key,
                    settings.backup_model,
                    system_prompt,
                    user_prompt,
                    max_tokens,
                )
                return backup_output, settings.backup_model
            except (httpx.TimeoutException, httpx.HTTPError, ModelRequestFailed):
                raise primary_error

    def _request(
        self,
        base_url: str,
        api_key: str,
        model: str,
        system_prompt: str,
        user_prompt: str,
        max_tokens: int,
    ) -> str:
        endpoint = base_url.rstrip("/") + "/chat/completions"
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "response_format": {"type": "json_object"},
            "temperature": 0.2,
            "max_tokens": max_tokens,
            "stream": False,
        }
        response = httpx.post(
            endpoint,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json=payload,
            timeout=settings.timeout_seconds,
        )
        if response.status_code >= 400:
            # Include status only; do not log credentials or customer text.
            raise ModelRequestFailed(f"Model endpoint returned HTTP {response.status_code}")
        try:
            body = response.json()
            content = body["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise ModelRequestFailed("Model endpoint returned an unexpected response shape") from exc
        if not isinstance(content, str) or not content.strip():
            raise ModelRequestFailed("Model returned an empty JSON response")
        return content.strip()

    @staticmethod
    def _parse_and_validate(raw: str, schema: Type[T]) -> T:
        data = json.loads(raw)
        return schema.model_validate(data)
