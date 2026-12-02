"""AI provider protocol, errors, and factory."""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Protocol

from app.config import Settings, get_settings

logger = logging.getLogger(__name__)


class AIProviderError(Exception):
    """Raised for provider timeouts, rate limits, or invalid responses."""

    def __init__(self, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.retryable = retryable


class AIProvider(Protocol):
    provider_name: str
    model_name: str

    def complete_json(
        self,
        *,
        system: str,
        user: str,
        schema_hint: str | None = None,
    ) -> dict[str, Any]:
        """Return parsed JSON object from the model."""


_JSON_OBJECT_RE = re.compile(r"\{.*\}", re.DOTALL)


def extract_json_object(text: str) -> dict[str, Any]:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        value = json.loads(text)
        if isinstance(value, dict):
            return value
    except json.JSONDecodeError:
        pass
    match = _JSON_OBJECT_RE.search(text)
    if not match:
        raise AIProviderError("Model response did not contain a JSON object", retryable=False)
    try:
        value = json.loads(match.group(0))
    except json.JSONDecodeError as exc:
        raise AIProviderError(f"Invalid JSON from model: {exc}", retryable=False) from exc
    if not isinstance(value, dict):
        raise AIProviderError("Model JSON root must be an object", retryable=False)
    return value


def get_ai_provider(settings: Settings | None = None) -> AIProvider:
    """
    Resolve configured provider.

    Falls back to mock when credentials are missing so local/dev and tests work.
    """
    cfg = settings or get_settings()
    provider = (cfg.ai_provider or "mock").strip().lower()

    if provider in {"mock", "stub", "none"}:
        from app.ai.mock_provider import MockAIProvider

        return MockAIProvider(model_name="mock-heuristic-v1")

    if provider == "openai":
        if not cfg.openai_api_key:
            logger.warning(
                "AI_PROVIDER=openai but OPENAI_API_KEY is empty; using mock provider"
            )
            from app.ai.mock_provider import MockAIProvider

            return MockAIProvider(model_name="mock-heuristic-v1")
        from app.ai.openai_provider import OpenAIProvider

        return OpenAIProvider(
            api_key=cfg.openai_api_key,
            model=cfg.openai_model or "gpt-4o-mini",
            base_url=cfg.openai_base_url,
            timeout_seconds=cfg.ai_timeout_seconds,
            max_retries=cfg.ai_max_retries,
            backoff_seconds=cfg.ai_retry_backoff_seconds,
            temperature=cfg.ai_temperature,
        )

    if provider == "groq":
        if not cfg.groq_api_key:
            logger.warning(
                "AI_PROVIDER=groq but GROQ_API_KEY is empty; using mock provider"
            )
            from app.ai.mock_provider import MockAIProvider

            return MockAIProvider(model_name="mock-heuristic-v1")
        from app.ai.groq_provider import GroqProvider

        return GroqProvider(
            api_key=cfg.groq_api_key,
            model=cfg.groq_model or "openai/gpt-oss-20b",
            base_url=cfg.groq_base_url or "https://api.groq.com",
            timeout_seconds=cfg.ai_timeout_seconds,
            max_retries=cfg.ai_max_retries,
            backoff_seconds=cfg.ai_retry_backoff_seconds,
            temperature=cfg.ai_temperature,
        )

    raise AIProviderError(f"Unsupported AI provider: {cfg.ai_provider}", retryable=False)


def check_ai_provider(settings: Settings | None = None) -> dict[str, Any]:
    """
    Provider health probe.

    Never sends email content. Never returns API keys.
    """
    cfg = settings or get_settings()
    provider_name = (cfg.ai_provider or "mock").strip().lower()
    result: dict[str, Any] = {
        "configured_provider": provider_name,
        "status": "unknown",
        "ok": False,
        "model": None,
        "detail": None,
    }

    try:
        provider = get_ai_provider(cfg)
        result["model"] = getattr(provider, "model_name", None)
        result["resolved_provider"] = getattr(provider, "provider_name", provider_name)

        health_fn = getattr(provider, "health_check", None)
        if callable(health_fn):
            probe = health_fn()
            result["ok"] = bool(probe.get("ok", True))
            result["status"] = "up" if result["ok"] else "down"
            result["detail"] = {
                k: v for k, v in probe.items() if k not in {"ok"}
            }
            return result

        # Mock / providers without probe: treat as ready when factory resolved.
        result["ok"] = True
        result["status"] = "up"
        result["detail"] = {"note": "provider resolved; no remote probe"}
        return result
    except AIProviderError as exc:
        result["status"] = "down"
        result["ok"] = False
        result["detail"] = str(exc)
        return result
    except Exception as exc:  # noqa: BLE001
        logger.warning("AI health check failed: %s", type(exc).__name__)
        result["status"] = "down"
        result["ok"] = False
        result["detail"] = type(exc).__name__
        return result
