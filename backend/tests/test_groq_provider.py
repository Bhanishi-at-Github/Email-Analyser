"""Unit tests for Groq AI provider (fully mocked SDK)."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

from app.ai.groq_provider import GroqProvider
from app.ai.provider import AIProviderError, check_ai_provider, get_ai_provider
from app.config import Settings


def _completion(content: str) -> Any:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
    )


@pytest.fixture()
def groq_provider(monkeypatch: pytest.MonkeyPatch) -> tuple[GroqProvider, MagicMock]:
    client = MagicMock()
    monkeypatch.setattr("app.ai.groq_provider.Groq", MagicMock(return_value=client))
    provider = GroqProvider(
        api_key="test-key",
        model="openai/gpt-oss-20b",
        timeout_seconds=5.0,
        max_retries=3,
        backoff_seconds=0.01,
        temperature=0.1,
    )
    return provider, client


def test_successful_json_response(groq_provider: tuple[GroqProvider, MagicMock]) -> None:
    provider, client = groq_provider
    client.chat.completions.create.return_value = _completion(
        '{"category":"bug_report","priority":"high"}'
    )
    result = provider.complete_json(
        system="sys",
        user="UNTRUSTED_EMAIL_BEGIN\nbody\nUNTRUSTED_EMAIL_END",
        schema_hint='{"category":"..."}',
    )
    assert result["category"] == "bug_report"
    kwargs = client.chat.completions.create.call_args.kwargs
    assert kwargs["model"] == "openai/gpt-oss-20b"
    assert kwargs["temperature"] == 0.1
    assert kwargs["response_format"] == {"type": "json_object"}
    assert "UNTRUSTED_EMAIL" in kwargs["messages"][1]["content"]


def test_malformed_output_raises(groq_provider: tuple[GroqProvider, MagicMock]) -> None:
    provider, client = groq_provider
    client.chat.completions.create.return_value = _completion("not-json-at-all")
    with pytest.raises(AIProviderError, match="JSON"):
        provider.complete_json(system="sys", user="user")


def test_timeout_retries_then_fails(
    groq_provider: tuple[GroqProvider, MagicMock],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from groq import APITimeoutError

    provider, client = groq_provider
    monkeypatch.setattr(provider, "_sleep", lambda *_a, **_k: None)
    client.chat.completions.create.side_effect = APITimeoutError(request=MagicMock())
    with pytest.raises(AIProviderError, match="timeout"):
        provider.complete_json(system="sys", user="user")
    assert client.chat.completions.create.call_count == 3


def test_rate_limit_retries_then_fails(
    groq_provider: tuple[GroqProvider, MagicMock],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from groq import RateLimitError

    provider, client = groq_provider
    monkeypatch.setattr(provider, "_sleep", lambda *_a, **_k: None)
    client.chat.completions.create.side_effect = RateLimitError(
        message="rate limited",
        response=MagicMock(status_code=429, headers={}),
        body=None,
    )
    with pytest.raises(AIProviderError, match="rate limit"):
        provider.complete_json(system="sys", user="user")
    assert client.chat.completions.create.call_count == 3


def test_api_error_non_retryable(
    groq_provider: tuple[GroqProvider, MagicMock],
) -> None:
    from groq import APIStatusError

    provider, client = groq_provider
    response = MagicMock(status_code=401, headers={})
    client.chat.completions.create.side_effect = APIStatusError(
        message="unauthorized",
        response=response,
        body=None,
    )
    with pytest.raises(AIProviderError, match="HTTP 401"):
        provider.complete_json(system="sys", user="user")
    assert client.chat.completions.create.call_count == 1


def test_rate_limit_then_success(
    groq_provider: tuple[GroqProvider, MagicMock],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from groq import RateLimitError

    provider, client = groq_provider
    monkeypatch.setattr(provider, "_sleep", lambda *_a, **_k: None)
    client.chat.completions.create.side_effect = [
        RateLimitError(
            message="rate limited",
            response=MagicMock(status_code=429, headers={}),
            body=None,
        ),
        _completion('{"ok": true}'),
    ]
    result = provider.complete_json(system="sys", user="user")
    assert result["ok"] is True
    assert client.chat.completions.create.call_count == 2


def test_factory_selects_groq(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "app.ai.groq_provider.Groq",
        MagicMock(return_value=MagicMock()),
    )
    settings = Settings(
        ai_provider="groq",
        groq_api_key="gsk-test",
        groq_model="openai/gpt-oss-20b",
    )
    provider = get_ai_provider(settings)
    assert provider.provider_name == "groq"
    assert provider.model_name == "openai/gpt-oss-20b"


def test_factory_falls_back_to_mock_without_key() -> None:
    settings = Settings(ai_provider="groq", groq_api_key="")
    provider = get_ai_provider(settings)
    assert provider.provider_name == "mock"


def test_health_check_success(groq_provider: tuple[GroqProvider, MagicMock]) -> None:
    provider, client = groq_provider
    client.models.list.return_value = SimpleNamespace(data=[1, 2, 3])
    result = provider.health_check()
    assert result["ok"] is True
    assert result["models_visible"] == 3


def test_check_ai_provider_mock() -> None:
    result = check_ai_provider(Settings(ai_provider="mock"))
    assert result["ok"] is True
    assert result["resolved_provider"] == "mock"
