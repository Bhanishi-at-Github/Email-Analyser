"""Score guarded classifications against hand-labeled synthetic cases.

This does not call a model and does not read stored mail.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from app.ai.llm_schemas import EmailClassificationLLMResult
from app.services.ai_guards import apply_classification_guards


def guard_case(case: dict[str, Any]) -> EmailClassificationLLMResult:
    parsed = EmailClassificationLLMResult.model_validate(case["model_output"])
    return apply_classification_guards(
        parsed,
        subject=case["subject"],
        body_text=case["body"],
    )


def _band(confidence: float) -> str:
    if confidence >= 0.80:
        return "high"
    if confidence >= 0.50:
        return "medium"
    return "low"


def _flag_counts(pairs: list[tuple[bool, bool]]) -> dict[str, float | int | None]:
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


def score_cases(cases: list[dict[str, Any]]) -> dict[str, Any]:
    category_hits = 0
    priority_hits = 0
    response_pairs: list[tuple[bool, bool]] = []
    action_pairs: list[tuple[bool, bool]] = []
    confidence_values: list[float] = []
    review_flags: list[bool] = []
    cleared_review = 0
    confidence_increased = 0
    misses: list[dict[str, str]] = []

    for case in cases:
        raw = EmailClassificationLLMResult.model_validate(case["model_output"])
        guarded = guard_case(case)
        label = case["label"]
        if float(guarded.confidence) > float(raw.confidence) + 1e-9:
            confidence_increased += 1
        if raw.requires_human_review and not guarded.requires_human_review:
            cleared_review += 1

        category_ok = guarded.category.value == label["category"]
        priority_ok = guarded.priority.value == label["priority"]
        category_hits += int(category_ok)
        priority_hits += int(priority_ok)
        if not category_ok or not priority_ok:
            misses.append(
                {
                    "id": case["id"],
                    "category": f"{guarded.category.value} vs {label['category']}",
                    "priority": f"{guarded.priority.value} vs {label['priority']}",
                }
            )

        if "response_required" in label:
            response_pairs.append((bool(guarded.response_required), bool(label["response_required"])))
        if "action_required" in label:
            action_pairs.append((bool(guarded.action_required), bool(label["action_required"])))

        confidence_values.append(float(guarded.confidence))
        review_flags.append(bool(guarded.requires_human_review))

    total = len(cases)
    confidence_bands = Counter(_band(value) for value in confidence_values)
    return {
        "cases": total,
        "category_correct": category_hits,
        "category_accuracy": (category_hits / total) if total else None,
        "priority_correct": priority_hits,
        "priority_accuracy": (priority_hits / total) if total else None,
        "response_required": _flag_counts(response_pairs),
        "action_required": _flag_counts(action_pairs),
        "confidence": {
            "min": min(confidence_values) if confidence_values else None,
            "max": max(confidence_values) if confidence_values else None,
            "bands": {
                "high_at_least_0_80": confidence_bands["high"],
                "medium_0_50_to_0_79": confidence_bands["medium"],
                "low_below_0_50": confidence_bands["low"],
            },
            "increased_by_guards": confidence_increased,
        },
        "review": {
            "required": sum(1 for flag in review_flags if flag),
            "not_required": sum(1 for flag in review_flags if not flag),
            "model_true_cleared": cleared_review,
            "threshold": 0.90,
        },
        "label_misses": misses,
    }


def format_report(report: dict[str, Any]) -> str:
    response = report["response_required"]
    action = report["action_required"]
    lines = [
        "Phase 5B synthetic evaluation",
        "Source: hand-labeled fixtures. No Groq call. No mailbox rows.",
        f"Cases: {report['cases']}",
        (
            "Category accuracy: "
            f"{report['category_correct']}/{report['cases']} "
            f"({report['category_accuracy']:.1%})"
        ),
        (
            "Priority accuracy: "
            f"{report['priority_correct']}/{report['cases']} "
            f"({report['priority_accuracy']:.1%})"
        ),
        (
            "Response-required precision / recall / F1: "
            f"{_fmt_rate(response['precision'])} / {_fmt_rate(response['recall'])} / "
            f"{_fmt_rate(response['f1'])} "
            f"(tp {response['true_positives']}, fp {response['false_positives']}, "
            f"fn {response['false_negatives']}, labeled {response['labeled']})"
        ),
        (
            "Action-required precision / recall / F1: "
            f"{_fmt_rate(action['precision'])} / {_fmt_rate(action['recall'])} / "
            f"{_fmt_rate(action['f1'])} "
            f"(tp {action['true_positives']}, fp {action['false_positives']}, "
            f"fn {action['false_negatives']}, labeled {action['labeled']})"
        ),
        (
            "Human-review rate: "
            f"{report['review']['required']}/{report['cases']} "
            f"({report['review']['required'] / report['cases']:.1%})"
            if report["cases"]
            else "Human-review rate: n/a"
        ),
        (
            "Confidence bands (after guards, not the review decision): "
            f"high {report['confidence']['bands']['high_at_least_0_80']}, "
            f"medium {report['confidence']['bands']['medium_0_50_to_0_79']}, "
            f"low {report['confidence']['bands']['low_below_0_50']}, "
            f"min {report['confidence']['min']}, max {report['confidence']['max']}, "
            f"raised by guards {report['confidence']['increased_by_guards']}"
        ),
        (
            "Review flags (separate from confidence): "
            f"required {report['review']['required']}, "
            f"not required {report['review']['not_required']}, "
            f"model-true flags cleared {report['review']['model_true_cleared']}, "
            f"threshold {report['review']['threshold']}"
        ),
    ]
    if report["label_misses"]:
        lines.append("Category or priority misses (guards do not relabel these):")
        for miss in report["label_misses"]:
            lines.append(
                f"- {miss['id']}: category {miss['category']}; priority {miss['priority']}"
            )
    return "\n".join(lines)


def _fmt_rate(value: float | None) -> str:
    if value is None:
        return "n/a"
    return f"{value:.1%}"
