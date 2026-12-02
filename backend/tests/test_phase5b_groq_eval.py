"""Offline tests for the synthetic Groq evaluator. These tests do not call Groq."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.ai.provider import AIProviderError
from app.evaluation.groq_synthetic import evaluate_cases, render_markdown
from app.evaluation.synthetic_cases import synthetic_cases


def _classification(**overrides: object) -> dict:
    payload = {
        "category": "general_communication",
        "priority": "low",
        "sentiment": "neutral",
        "summary": "Synthetic evaluator stand-in.",
        "key_points": ["point"],
        "response_required": False,
        "action_required": False,
        "client_waiting": False,
        "follow_up_required": False,
        "deadline_detected": False,
        "deadline": {"value": None, "source_text": None},
        "commitment_detected": False,
        "commitment_description": None,
        "client_name": None,
        "project_name": None,
        "suggested_actions": [],
        "evidence": ["synthetic"],
        "explanation": "fake",
        "confidence": 0.91,
        "requires_human_review": False,
    }
    payload.update(overrides)
    return payload


class RecordingProvider:
    provider_name = "fake"
    model_name = "unit-test"
    last_usage = {"prompt_tokens": 3, "completion_tokens": 2, "total_tokens": 5}
    last_attempt_count = 2

    def __init__(self, *, fail_classification: bool = False) -> None:
        self.fail_classification = fail_classification
        self.users: list[str] = []

    def complete_json(self, *, system: str, user: str, schema_hint: str | None = None) -> dict:
        self.users.append(user)
        if "action_items" in (schema_hint or ""):
            return {
                "action_items": [
                    {
                        "title": "Add an export button",
                        "origin": "explicit_request",
                        "assigned_owner": "Priya Shah",
                        "due_at": "2026-12-01T00:00:00Z",
                    }
                ]
            }
        if self.fail_classification:
            raise AIProviderError("Invalid JSON from model", retryable=False)
        return _classification(category="requirement", priority="medium", response_required=True, action_required=True)


def test_evaluator_does_not_import_mailbox_or_database_modules() -> None:
    source = Path(__file__).resolve().parents[1] / "app" / "evaluation" / "groq_synthetic.py"
    text = source.read_text(encoding="utf-8")
    for banned in ("sqlalchemy", "psycopg", "imaplib", "zoho", "SessionLocal", "get_db"):
        assert banned not in text


def test_failed_model_output_is_not_replaced_with_the_label() -> None:
    report = evaluate_cases(
        synthetic_cases(),
        RecordingProvider(fail_classification=True),
    )
    assert report["classification_failed"] == len(synthetic_cases())
    assert report["category_correct"] == 0
    assert all(row["predicted_category"] is None for row in report["rows"])
    assert all(row["predicted_category"] != row["expected_category"] for row in report["rows"])
    assert len(report["failures"]) == len(synthetic_cases())
    requirement = next(row for row in report["rows"] if row["id"] == "requirement_export")
    assert requirement["expected_category"] == "requirement"
    assert requirement["predicted_category"] is None


def test_synthetic_provider_scores_without_using_fixture_model_output() -> None:
    provider = RecordingProvider()
    report = evaluate_cases(synthetic_cases(), provider)
    case_count = len(synthetic_cases())
    assert report["classification_valid"] == case_count
    assert report["failures"] == []
    assert report["calls"]["usage"]["total_tokens"] == 5 * case_count * 2
    assert report["calls"]["retries"] == case_count * 2
    export = next(row for row in report["rows"] if row["id"] == "requirement_export")
    assert export["predicted_category"] == "requirement"
    assert export["matched_actions"] == 1
    assert export["predicted_action_items"][0]["assigned_owner"] is None
    assert export["predicted_action_items"][0]["due_at"] is None
    assert export["invented_owners_before_guard"] == 1
    assert export["invented_dues_before_guard"] == 1
    acknowledgement = next(row for row in report["rows"] if row["id"] == "acknowledgement")
    assert acknowledgement["predicted_action_items"] == []
    assert acknowledgement["extra_actions"] == 0
    assert all("sender@example.com" in user for user in provider.users)
    assert all("bhanishi" not in user for user in provider.users)
    rendered = render_markdown(report)
    assert "requirement_export" in rendered
    assert "FAILED" not in rendered.split("## Per fixture")[1].split("## Predicted")[0]


def test_evaluator_rejects_a_partial_fixture_list() -> None:
    with pytest.raises(ValueError, match="17"):
        evaluate_cases(synthetic_cases()[:3], RecordingProvider())
