"""OpenAI-compatible chat completions provider with retries."""

from __future__ import annotations

import logging
import time
from typing import Any

import httpx

from app.ai.provider import AIProviderError, extract_json_object

logger = logging.getLogger(__name__)


class OpenAIProvider:
    provider_name = "openai"

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str = "https://api.openai.com/v1",
        timeout_seconds: float = 45.0,
        max_retries: int = 3,
        backoff_seconds: float = 1.0,
        temperature: float = 0.1,
    ) -> None:
        self.model_name = model
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout_seconds
        self._max_retries = max(1, max_retries)
        self._backoff = backoff_seconds
        self._temperature = temperature

    def complete_json(
        self,
        *,
        system: str,
        user: str,
        schema_hint: str | None = None,
    ) -> dict[str, Any]:
        content_user = user
        if schema_hint:
            content_user = f"{user}\n\nReturn JSON matching:\n{schema_hint}"

        payload = {
            "model": self.model_name,
            "temperature": self._temperature,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": content_user},
            ],
        }
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

        last_error: Exception | None = None
        for attempt in range(1, self._max_retries + 1):
            try:
                with httpx.Client(timeout=self._timeout) as client:
                    response = client.post(
                        f"{self._base_url}/chat/completions",
                        headers=headers,
                        json=payload,
                    )
                if response.status_code in {429, 500, 502, 503, 504}:
                    raise AIProviderError(
                        f"Provider HTTP {response.status_code}",
                        retryable=True,
                    )
                if response.status_code >= 400:
                    # Never log response bodies that might include prompt echoes of email.
                    raise AIProviderError(
                        f"Provider HTTP {response.status_code}",
                        retryable=False,
                    )
                data = response.json()
                content = data["choices"][0]["message"]["content"]
                return extract_json_object(content)
            except AIProviderError as exc:
                last_error = exc
                if not exc.retryable or attempt >= self._max_retries:
                    raise
                sleep_for = self._backoff * (2 ** (attempt - 1))
                logger.warning(
                    "AI provider retryable error (attempt %s/%s): %s",
                    attempt,
                    self._max_retries,
                    exc,
                )
                time.sleep(sleep_for)
            except httpx.TimeoutException as exc:
                last_error = AIProviderError("AI provider timeout", retryable=True)
                if attempt >= self._max_retries:
                    raise last_error from exc
                time.sleep(self._backoff * (2 ** (attempt - 1)))
            except (httpx.HTTPError, KeyError, IndexError, TypeError) as exc:
                raise AIProviderError(f"AI provider failure: {exc}", retryable=False) from exc

        raise AIProviderError(str(last_error or "AI provider failed"), retryable=False)
