"""Score the live classifier prompts on the synthetic fixtures only.

This module does not import the database, IMAP, or Zoho clients. Callers must
pass an AI provider. The script that talks to Groq lives in scripts/.
"""

from __future__ import annotations

import time
from collections import Counter
from datetime import datetime, timezone
from typing import Any, Protocol

from pydantic import ValidationError

from app.ai.llm_schemas import ActionItemsLLMResult, EmailClassificationLLMResult
from app.ai.prompts import (
    ACTION_ITEMS_SYSTEM,
    ACTION_OUTPUT_SCHEMA_HINT,
    EMAIL_CLASSIFIER_SYSTEM,
    EMAIL_OUTPUT_SCHEMA_HINT,
    wrap_untrusted_email_block,
)
from app.ai.provider import AIProviderError
from app.constants import ACTION_ITEMS_PROMPT_VERSION, EMAIL_CLASSIFIER_PROMPT_VERSION
from app.evaluation.action_expectations import ACTION_EXPECTATIONS
from app.models.enums import Priority
from app.services.ai_guards import (
    apply_action_item_guards,
    apply_classification_guards,
    deadline_is_grounded,
    is_insufficient_email,
    owner_is_grounded,
)

SYNTHETIC_FROM = "sender@example.com"
REQUIRED_MODEL = "openai/gpt-oss-20b"


class JsonProvider(Protocol):
    provider_name: str
    model_name: str

    def complete_json(
        self,
        *,
        system: str,
        user: str,
        schema_hint: str | None = None,
    ) -> dict[str, Any]:
        """Return a JSON object."""


def _usage_of(provider: object) -> dict[str, int | None] | None:
    usage = getattr(provider, "last_usage", None)
    if not isinstance(usage, dict):
        return None
    return {
        "prompt_tokens": usage.get("prompt_tokens"),
        "completion_tokens": usage.get("completion_tokens"),
        "total_tokens": usage.get("total_tokens"),
    }


def _attempts_of(provider: object) -> int:
    return int(getattr(provider, "last_attempt_count", 1) or 1)


def _call(
    provider: JsonProvider,
    *,
    system: str,
    user: str,
    schema_hint: str,
) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    """Call the provider. Never substitutes a fixture label for a failure."""
    meta: dict[str, Any] = {
        "ok": False,
        "error": None,
        "attempts": 0,
        "retries": 0,
        "usage": None,
    }
    try:
        payload = provider.complete_json(system=system, user=user, schema_hint=schema_hint)
    except (AIProviderError, ValidationError, ValueError, TypeError) as exc:
        meta["attempts"] = _attempts_of(provider)
        meta["retries"] = max(0, meta["attempts"] - 1)
        meta["usage"] = _usage_of(provider)
        meta["error"] = f"{type(exc).__name__}: {exc}"
        return None, meta
    meta["ok"] = True
    meta["attempts"] = _attempts_of(provider)
    meta["retries"] = max(0, meta["attempts"] - 1)
    meta["usage"] = _usage_of(provider)
    return payload, meta


def _email_user(case: dict[str, Any]) -> str:
    return wrap_untrusted_email_block(
        subject=case["subject"],
        from_address=SYNTHETIC_FROM,
        received_at=datetime(2026, 10, 1, tzinfo=timezone.utc),
        body_text=case["body"],
    )


def _match_actions(
    predicted: list[dict[str, Any]],
    expected: list[dict[str, Any]],
) -> tuple[list[tuple[int, int]], list[int], list[int]]:
    """Greedy match. A hit requires one expected keyword in title or description."""
    unused_pred = set(range(len(predicted)))
    pairs: list[tuple[int, int]] = []
    missed: list[int] = []
    for exp_index, exp in enumerate(expected):
        found = None
        for pred_index in list(unused_pred):
            blob = f"{predicted[pred_index]['title']} {predicted[pred_index].get('description') or ''}".lower()
            if any(keyword.lower() in blob for keyword in exp["keywords"]):
                found = pred_index
                break
        if found is None:
            missed.append(exp_index)
        else:
            unused_pred.remove(found)
            pairs.append((found, exp_index))
    return pairs, sorted(unused_pred), missed


def _flag_metrics(pairs: list[tuple[bool, bool]]) -> dict[str, float | int | None]:
    tp = sum(1 for predicted, truth in pairs if predicted and truth)
    fp = sum(1 for predicted, truth in pairs if predicted and not truth)
    fn = sum(1 for predicted, truth in pairs if not predicted and truth)
    precision = (tp / (tp + fp)) if (tp + fp) else None
    recall = (tp / (tp + fn)) if (tp + fn) else None
    f1 = None
    if precision is not None and recall is not None and (precision + recall) > 0:
        f1 = 2 * precision * recall / (precision + recall)
    return {
        "labeled": len(pairs),
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,
        "precision": precision,
        "recall": recall,
        "f1": f1,
    }


def _band(confidence: float) -> str:
    if confidence >= 0.80:
        return "high"
    if confidence >= 0.50:
        return "medium"
    return "low"


def _add_usage(total: dict[str, int], usage: dict[str, int | None] | None) -> None:
    if not usage:
        return
    for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
        value = usage.get(key)
        if isinstance(value, int):
            total[key] = total.get(key, 0) + value


def evaluate_cases(
    cases: list[dict[str, Any]],
    provider: JsonProvider,
    *,
    pause_seconds: float = 0.0,
) -> dict[str, Any]:
    """Classify each synthetic case with the given provider and score the guards."""
    if len(cases) < 17:
        raise ValueError(f"Expected at least the original 17 synthetic fixtures, got {len(cases)}")
    missing = [case["id"] for case in cases if case["id"] not in ACTION_EXPECTATIONS]
    if missing:
        raise ValueError(f"Missing action labels for {missing}")

    rows: list[dict[str, Any]] = []
    failures: list[dict[str, str]] = []
    usage_total: dict[str, int] = {
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
    }
    retry_events = 0

    for index, case in enumerate(cases):
        if index and pause_seconds > 0:
            time.sleep(pause_seconds)
        user = _email_user(case)
        raw_cls, cls_meta = _call(
            provider,
            system=EMAIL_CLASSIFIER_SYSTEM,
            user=user,
            schema_hint=EMAIL_OUTPUT_SCHEMA_HINT,
        )
        _add_usage(usage_total, cls_meta["usage"])
        retry_events += int(cls_meta["retries"])

        guarded = None
        cls_error = cls_meta["error"]
        if raw_cls is not None:
            try:
                parsed = EmailClassificationLLMResult.model_validate(raw_cls)
                guarded = apply_classification_guards(
                    parsed,
                    subject=case["subject"],
                    body_text=case["body"],
                )
            except ValidationError as exc:
                cls_error = f"ValidationError: {exc.errors()[0]['msg']}"
                failures.append({"id": case["id"], "stage": "classification", "error": cls_error})

        raw_actions, act_meta = _call(
            provider,
            system=ACTION_ITEMS_SYSTEM,
            user=user,
            schema_hint=ACTION_OUTPUT_SCHEMA_HINT,
        )
        _add_usage(usage_total, act_meta["usage"])
        retry_events += int(act_meta["retries"])

        action_rows: list[dict[str, Any]] = []
        raw_action_count = 0
        act_error = act_meta["error"]
        invented_owners = 0
        invented_dues = 0
        if raw_actions is not None:
            try:
                parsed_actions = ActionItemsLLMResult.model_validate(raw_actions)
                raw_action_count = len(parsed_actions.action_items)
                text = f"{case['subject']}\n{case['body']}"
                for item in parsed_actions.action_items:
                    if item.assigned_owner and not owner_is_grounded(item.assigned_owner, text):
                        invented_owners += 1
                    if item.due_at is not None and not deadline_is_grounded(item.due_at, text):
                        invented_dues += 1
                priority = guarded.priority if guarded is not None else Priority.MEDIUM
                guarded_actions = apply_action_item_guards(
                    parsed_actions,
                    classification_priority=priority,
                    subject=case["subject"],
                    body_text=case["body"],
                    insufficient=is_insufficient_email(
                        subject=case["subject"],
                        body_text=case["body"],
                    ),
                    action_required=(
                        guarded.action_required if guarded is not None else None
                    ),
                )
                action_rows = [
                    {
                        "title": item.title,
                        "description": item.description,
                        "origin": item.origin.value,
                        "assigned_owner": item.assigned_owner,
                        "due_at": item.due_at.isoformat() if item.due_at else None,
                        "owner_grounded": (
                            None
                            if not item.assigned_owner
                            else owner_is_grounded(item.assigned_owner, text)
                        ),
                        "due_grounded": (
                            None
                            if item.due_at is None
                            else deadline_is_grounded(item.due_at, text)
                        ),
                    }
                    for item in guarded_actions.action_items
                ]
            except ValidationError as exc:
                act_error = f"ValidationError: {exc.errors()[0]['msg']}"
                failures.append({"id": case["id"], "stage": "action_items", "error": act_error})

        if cls_error and not any(
            item["id"] == case["id"] and item["stage"] == "classification" for item in failures
        ):
            failures.append({"id": case["id"], "stage": "classification", "error": cls_error})
        if act_error and not any(
            item["id"] == case["id"] and item["stage"] == "action_items" for item in failures
        ):
            failures.append({"id": case["id"], "stage": "action_items", "error": act_error})

        label = case["label"]
        expected_actions = ACTION_EXPECTATIONS[case["id"]]
        pairs, extra, missed = _match_actions(action_rows, expected_actions)
        origin_hits = 0
        for pred_index, exp_index in pairs:
            if action_rows[pred_index]["origin"] == expected_actions[exp_index]["origin"]:
                origin_hits += 1

        rows.append(
            {
                "id": case["id"],
                "subject": case["subject"],
                "expected_category": label["category"],
                "predicted_category": guarded.category.value if guarded else None,
                "expected_priority": label["priority"],
                "predicted_priority": guarded.priority.value if guarded else None,
                "expected_response": bool(label["response_required"]),
                "predicted_response": guarded.response_required if guarded else None,
                "expected_action": bool(label["action_required"]),
                "predicted_action": guarded.action_required if guarded else None,
                "confidence": float(guarded.confidence) if guarded else None,
                "requires_human_review": guarded.requires_human_review if guarded else None,
                "classification_error": cls_error,
                "action_error": act_error,
                "expected_action_items": len(expected_actions),
                "predicted_action_items": action_rows,
                "raw_action_count": raw_action_count,
                "matched_actions": len(pairs),
                "extra_actions": len(extra),
                "missed_actions": len(missed),
                "origin_hits": origin_hits,
                "origin_labeled": len(pairs),
                "invented_owners_before_guard": invented_owners,
                "invented_dues_before_guard": invented_dues,
                "classification_attempts": cls_meta["attempts"],
                "action_attempts": act_meta["attempts"],
            }
        )

    valid = [row for row in rows if row["predicted_category"] is not None]
    category_hits = sum(1 for row in valid if row["predicted_category"] == row["expected_category"])
    priority_hits = sum(1 for row in valid if row["predicted_priority"] == row["expected_priority"])
    response_pairs = [
        (bool(row["predicted_response"]), bool(row["expected_response"]))
        for row in valid
        if row["predicted_response"] is not None
    ]
    action_flag_pairs = [
        (bool(row["predicted_action"]), bool(row["expected_action"]))
        for row in valid
        if row["predicted_action"] is not None
    ]
    confidences = [float(row["confidence"]) for row in valid if row["confidence"] is not None]
    reviews = [bool(row["requires_human_review"]) for row in valid]
    bands = Counter(_band(value) for value in confidences)
    action_tp = sum(row["matched_actions"] for row in rows if row["action_error"] is None)
    action_fp = sum(row["extra_actions"] for row in rows if row["action_error"] is None)
    action_fn = sum(row["missed_actions"] for row in rows if row["action_error"] is None)
    action_precision = (action_tp / (action_tp + action_fp)) if (action_tp + action_fp) else None
    action_recall = (action_tp / (action_tp + action_fn)) if (action_tp + action_fn) else None
    action_f1 = None
    if (
        action_precision is not None
        and action_recall is not None
        and (action_precision + action_recall) > 0
    ):
        action_f1 = 2 * action_precision * action_recall / (action_precision + action_recall)
    origin_hits = sum(row["origin_hits"] for row in rows)
    origin_labeled = sum(row["origin_labeled"] for row in rows)
    grounded_owner = 0
    owner_set = 0
    grounded_due = 0
    due_set = 0
    for row in rows:
        for item in row["predicted_action_items"]:
            if item["owner_grounded"] is not None:
                owner_set += 1
                grounded_owner += int(bool(item["owner_grounded"]))
            if item["due_grounded"] is not None:
                due_set += 1
                grounded_due += int(bool(item["due_grounded"]))

    return {
        "provider": getattr(provider, "provider_name", "unknown"),
        "model": getattr(provider, "model_name", "unknown"),
        "email_prompt": EMAIL_CLASSIFIER_PROMPT_VERSION,
        "action_prompt": ACTION_ITEMS_PROMPT_VERSION,
        "fixtures": len(cases),
        "classification_valid": len(valid),
        "classification_failed": len(cases) - len(valid),
        "category_correct": category_hits,
        "category_accuracy": (category_hits / len(valid)) if valid else None,
        "priority_correct": priority_hits,
        "priority_accuracy": (priority_hits / len(valid)) if valid else None,
        "response_required": _flag_metrics(response_pairs),
        "action_required": _flag_metrics(action_flag_pairs),
        "confidence": {
            "min": min(confidences) if confidences else None,
            "max": max(confidences) if confidences else None,
            "bands": {
                "high_at_least_0_80": bands["high"],
                "medium_0_50_to_0_79": bands["medium"],
                "low_below_0_50": bands["low"],
            },
        },
        "review": {
            "required": sum(1 for flag in reviews if flag),
            "not_required": sum(1 for flag in reviews if not flag),
            "percent_required": (sum(1 for flag in reviews if flag) / len(reviews)) if reviews else None,
            "threshold": 0.90,
        },
        "action_items": {
            "precision": action_precision,
            "recall": action_recall,
            "f1": action_f1,
            "true_positives": action_tp,
            "false_positives": action_fp,
            "false_negatives": action_fn,
        },
        "origin": {
            "correct": origin_hits,
            "labeled_matches": origin_labeled,
            "accuracy": (origin_hits / origin_labeled) if origin_labeled else None,
        },
        "grounding": {
            "owners_set_after_guard": owner_set,
            "owners_grounded": grounded_owner,
            "owner_accuracy": (grounded_owner / owner_set) if owner_set else None,
            "dues_set_after_guard": due_set,
            "dues_grounded": grounded_due,
            "due_accuracy": (grounded_due / due_set) if due_set else None,
            "invented_owners_before_guard": sum(
                row["invented_owners_before_guard"] for row in rows
            ),
            "invented_dues_before_guard": sum(row["invented_dues_before_guard"] for row in rows),
        },
        "calls": {
            "retries": retry_events,
            "usage": usage_total,
        },
        "failures": failures,
        "rows": rows,
    }


def _pct(value: float | None) -> str:
    if value is None:
        return "n/a"
    return f"{value:.1%}"


def _num(value: float | None) -> str:
    if value is None:
        return "n/a"
    return f"{value:.3f}"


def render_markdown(report: dict[str, Any]) -> str:
    response = report["response_required"]
    action = report["action_required"]
    items = report["action_items"]
    lines = [
        "# Phase 5B synthetic Groq evaluation",
        "",
        "Synthetic fixtures only. No database, mailbox, or live email was used.",
        "",
        f"- Provider: `{report['provider']}`",
        f"- Model: `{report['model']}`",
        f"- Email prompt: `{report['email_prompt']}`",
        f"- Action prompt: `{report['action_prompt']}`",
        f"- Fixtures: {report['fixtures']}",
        f"- Valid classifications: {report['classification_valid']}",
        f"- Failed classifications: {report['classification_failed']}",
        "",
        "## Metrics",
        "",
        "| Metric | Result |",
        "|---|---|",
        f"| Category accuracy | {report['category_correct']}/{report['classification_valid']} ({_pct(report['category_accuracy'])}) |",
        f"| Priority accuracy | {report['priority_correct']}/{report['classification_valid']} ({_pct(report['priority_accuracy'])}) |",
        f"| Response-required precision | {_pct(response['precision'])} |",
        f"| Response-required recall | {_pct(response['recall'])} |",
        f"| Response-required F1 | {_pct(response['f1'])} |",
        f"| Action-required precision | {_pct(action['precision'])} |",
        f"| Action-required recall | {_pct(action['recall'])} |",
        f"| Action-required F1 | {_pct(action['f1'])} |",
        (
            "| Confidence bands | "
            f"high {report['confidence']['bands']['high_at_least_0_80']}, "
            f"medium {report['confidence']['bands']['medium_0_50_to_0_79']}, "
            f"low {report['confidence']['bands']['low_below_0_50']} "
            f"(min {_num(report['confidence']['min'])}, max {_num(report['confidence']['max'])}) |"
        ),
        (
            "| Human review | "
            f"{report['review']['required']}/{report['classification_valid']} "
            f"({_pct(report['review']['percent_required'])}), threshold {report['review']['threshold']} |"
        ),
        (
            "| Trackable action-item precision / recall / F1 | "
            f"{_pct(items['precision'])} / {_pct(items['recall'])} / {_pct(items['f1'])} "
            f"(tp {items['true_positives']}, fp {items['false_positives']}, fn {items['false_negatives']}) |"
        ),
        (
            "| Origin accuracy on matched items | "
            f"{report['origin']['correct']}/{report['origin']['labeled_matches']} "
            f"({_pct(report['origin']['accuracy'])}) |"
        ),
        (
            "| Owner grounding after guards | "
            f"{report['grounding']['owners_grounded']}/{report['grounding']['owners_set_after_guard']} "
            f"({_pct(report['grounding']['owner_accuracy'])}); "
            f"invented before guard {report['grounding']['invented_owners_before_guard']} |"
        ),
        (
            "| Due-date grounding after guards | "
            f"{report['grounding']['dues_grounded']}/{report['grounding']['dues_set_after_guard']} "
            f"({_pct(report['grounding']['due_accuracy'])}); "
            f"invented before guard {report['grounding']['invented_dues_before_guard']} |"
        ),
        (
            f"| Retries | {report['calls']['retries']} |"
        ),
        (
            "| Token usage | "
            f"prompt {report['calls']['usage']['prompt_tokens']}, "
            f"completion {report['calls']['usage']['completion_tokens']}, "
            f"total {report['calls']['usage']['total_tokens']} |"
        ),
        "",
        "Accuracy uses valid model outputs only. A failed call is listed below and is not filled in from the label.",
        "",
        "## Per fixture",
        "",
        "| Fixture | Category exp / pred | Priority exp / pred | Response exp / pred | Action exp / pred | Confidence | Review | Actions matched / extra / missed |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for row in report["rows"]:
        lines.append(
            "| {id} | {ec} / {pc} | {ep} / {pp} | {er} / {pr} | {ea} / {pa} | {conf} | {review} | {m} / {x} / {miss} |".format(
                id=row["id"],
                ec=row["expected_category"],
                pc=row["predicted_category"] or "FAILED",
                ep=row["expected_priority"],
                pp=row["predicted_priority"] or "FAILED",
                er=row["expected_response"],
                pr=row["predicted_response"] if row["predicted_response"] is not None else "FAILED",
                ea=row["expected_action"],
                pa=row["predicted_action"] if row["predicted_action"] is not None else "FAILED",
                conf=_num(row["confidence"]),
                review=row["requires_human_review"] if row["requires_human_review"] is not None else "FAILED",
                m=row["matched_actions"],
                x=row["extra_actions"],
                miss=row["missed_actions"],
            )
        )
    lines.extend(["", "## Predicted action items", ""])
    for row in report["rows"]:
        titles = ", ".join(item["title"] for item in row["predicted_action_items"]) or "(none)"
        origins = ", ".join(item["origin"] for item in row["predicted_action_items"]) or "(none)"
        lines.append(f"- `{row['id']}`: {titles} [{origins}]")
    if report["failures"]:
        lines.extend(["", "## Failures", ""])
        for failure in report["failures"]:
            lines.append(f"- `{failure['id']}` {failure['stage']}: {failure['error']}")
    else:
        lines.extend(["", "## Failures", "", "None.", ""])
    lines.append("")
    return "\n".join(lines)
