"""Groq chat-completions provider using the official Groq Python SDK."""

from __future__ import annotations

import logging
import time
from typing import Any

from groq import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    Groq,
    RateLimitError,
)

from app.ai.provider import AIProviderError, extract_json_object

logger = logging.getLogger(__name__)


class GroqProvider:
    """AIProvider implementation backed by Groq."""

    provider_name = "groq"

    def __init__(
        self,
        *,
        api_key: str,
        model: str = "openai/gpt-oss-20b",
        base_url: str = "https://api.groq.com",
        timeout_seconds: float = 45.0,
        max_retries: int = 3,
        backoff_seconds: float = 1.0,
        temperature: float = 0.1,
    ) -> None:
        self.model_name = model
        self._timeout = timeout_seconds
        self._max_retries = max(1, max_retries)
        self._backoff = backoff_seconds
        self._temperature = temperature
        self.last_usage: dict[str, int | None] | None = None
        self.last_attempt_count = 0
        # SDK retries disabled; we own exponential backoff + 429 handling.
        self._client = Groq(
            api_key=api_key,
            base_url=base_url.rstrip("/") or None,
            timeout=timeout_seconds,
            max_retries=0,
        )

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

        last_error: Exception | None = None
        self.last_usage = None
        self.last_attempt_count = 0
        for attempt in range(1, self._max_retries + 1):
            self.last_attempt_count = attempt
            try:
                completion = self._client.chat.completions.create(
                    model=self.model_name,
                    temperature=self._temperature,
                    response_format={"type": "json_object"},
                    messages=[
                        {"role": "system", "content": system},
                        {"role": "user", "content": content_user},
                    ],
                    timeout=self._timeout,
                )
                content = completion.choices[0].message.content
                if not content:
                    raise AIProviderError("Empty model response", retryable=True)
                usage = getattr(completion, "usage", None)
                if usage is not None:
                    self.last_usage = {
                        "prompt_tokens": getattr(usage, "prompt_tokens", None),
                        "completion_tokens": getattr(usage, "completion_tokens", None),
                        "total_tokens": getattr(usage, "total_tokens", None),
                    }
                return extract_json_object(content)
            except AIProviderError as exc:
                last_error = exc
                if not exc.retryable or attempt >= self._max_retries:
                    raise
                self._sleep(attempt, exc)
            except RateLimitError as exc:
                last_error = AIProviderError("Groq rate limit (429)", retryable=True)
                if attempt >= self._max_retries:
                    raise last_error from exc
                retry_after = _retry_after_seconds(exc)
                self._sleep(attempt, last_error, override_seconds=retry_after)
            except APITimeoutError as exc:
                last_error = AIProviderError("Groq provider timeout", retryable=True)
                if attempt >= self._max_retries:
                    raise last_error from exc
                self._sleep(attempt, last_error)
            except APIConnectionError as exc:
                last_error = AIProviderError("Groq connection error", retryable=True)
                if attempt >= self._max_retries:
                    raise last_error from exc
                self._sleep(attempt, last_error)
            except APIStatusError as exc:
                status = getattr(exc, "status_code", None)
                retryable = status in {429, 500, 502, 503, 504}
                # Never log response bodies (may echo prompt/email content).
                last_error = AIProviderError(
                    f"Groq HTTP {status or 'error'}",
                    retryable=retryable,
                )
                if not retryable or attempt >= self._max_retries:
                    raise last_error from exc
                self._sleep(attempt, last_error)
            except (KeyError, IndexError, TypeError, AttributeError) as exc:
                raise AIProviderError(
                    f"Groq response parse failure: {type(exc).__name__}",
                    retryable=False,
                ) from exc

        raise AIProviderError(str(last_error or "Groq provider failed"), retryable=False)

    def health_check(self) -> dict[str, Any]:
        """Lightweight connectivity check that does not send email content."""
        try:
            # Prefer models.list — no prompt, no customer data.
            models = self._client.models.list()
            count = len(getattr(models, "data", []) or [])
            return {
                "ok": True,
                "provider": self.provider_name,
                "model": self.model_name,
                "models_visible": count,
            }
        except RateLimitError as exc:
            raise AIProviderError("Groq rate limit during health check", retryable=True) from exc
        except APITimeoutError as exc:
            raise AIProviderError("Groq timeout during health check", retryable=True) from exc
        except APIStatusError as exc:
            status = getattr(exc, "status_code", None)
            raise AIProviderError(
                f"Groq health check HTTP {status or 'error'}",
                retryable=False,
            ) from exc
        except Exception as exc:  # noqa: BLE001
            raise AIProviderError(
                f"Groq health check failed: {type(exc).__name__}",
                retryable=False,
            ) from exc

    def _sleep(
        self,
        attempt: int,
        error: Exception,
        *,
        override_seconds: float | None = None,
    ) -> None:
        sleep_for = (
            override_seconds
            if override_seconds is not None and override_seconds > 0
            else self._backoff * (2 ** (attempt - 1))
        )
        # Cap Retry-After so a single 429 cannot stall a batch for many minutes.
        sleep_for = min(float(sleep_for), 90.0)
        logger.warning(
            "Groq retryable error (attempt %s/%s): %s; sleeping %.2fs",
            attempt,
            self._max_retries,
            error,
            sleep_for,
        )
        time.sleep(sleep_for)


def _retry_after_seconds(exc: Exception) -> float | None:
    """Best-effort parse of Retry-After from Groq/OpenAI-style errors."""
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", None) or {}
    raw = None
    try:
        raw = headers.get("retry-after") or headers.get("Retry-After")
    except Exception:  # noqa: BLE001
        raw = None
    if raw is None:
        return None
    try:
        return max(0.0, float(raw))
    except (TypeError, ValueError):
        return None
