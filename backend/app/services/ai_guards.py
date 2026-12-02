"""Post-processing guards for AI classification and action-item consistency."""

from __future__ import annotations

import re
from decimal import Decimal

from app.ai.llm_schemas import (
    ActionItemLLMResult,
    ActionItemsLLMResult,
    EmailClassificationLLMResult,
)
from app.models.enums import ActionItemOrigin, Priority

PRIORITY_RANK: dict[Priority, int] = {
    Priority.LOW: 0,
    Priority.MEDIUM: 1,
    Priority.HIGH: 2,
    Priority.CRITICAL: 3,
}

# Explicit commitment phrasing only — inferred next steps are not commitments.
_COMMITMENT_RE = re.compile(
    r"\b("
    r"i will|we will|i'll|we'll|i commit|we commit|"
    r"i promise|we promise|guaranteed by|will deliver by|"
    r"i can confirm we will|we are committing"
    r")\b",
    re.IGNORECASE,
)

_EXPLICIT_REQUEST_RE = re.compile(
    r"\b("
    r"please\s+(send|provide|fix|review|confirm|share|update|look into)|"
    r"can you\s+(please\s+)?(send|provide|fix|review|confirm|share)|"
    r"could you\s+(please\s+)?|"
    r"need you to|kindly\s+(send|provide|fix|review)|"
    r"request(ing)?\s+(you\s+)?to|action required|please action"
    r")\b",
    re.IGNORECASE,
)


def is_insufficient_email(*, subject: str, body_text: str) -> bool:
    """True when content is too thin for a confident classification."""
    subject_clean = (subject or "").strip()
    body_clean = (body_text or "").strip()
    if not body_clean:
        return True
    if len(body_clean) < 40:
        return True
    # Subject-only style: tiny body that just restates subject / greeting.
    if len(body_clean) < 80 and len(subject_clean) >= len(body_clean):
        return True
    return False


def has_explicit_commitment(text: str) -> bool:
    return bool(_COMMITMENT_RE.search(text or ""))


def looks_like_explicit_request(text: str) -> bool:
    return bool(_EXPLICIT_REQUEST_RE.search(text or ""))


def min_priority(a: Priority, b: Priority) -> Priority:
    return a if PRIORITY_RANK[a] <= PRIORITY_RANK[b] else b


def align_action_priority(
    *,
    classification_priority: Priority,
    action_priority: Priority,
    origin: ActionItemOrigin,
) -> Priority:
    """
    Keep action priority logically consistent with classification priority.

    AI suggestions inherit classification priority.
    Explicit requests may be at most the classification priority (never higher).
    """
    if origin == ActionItemOrigin.AI_SUGGESTION:
        return classification_priority
    return min_priority(classification_priority, action_priority)


def normalize_action_title(title: str) -> str:
    return " ".join((title or "").lower().split())


def dedupe_action_items(items: list[ActionItemLLMResult]) -> list[ActionItemLLMResult]:
    seen: set[str] = set()
    unique: list[ActionItemLLMResult] = []
    for item in items:
        key = normalize_action_title(item.title)
        if not key or key in seen:
            continue
        seen.add(key)
        unique.append(item)
    return unique


def apply_classification_guards(
    parsed: EmailClassificationLLMResult,
    *,
    subject: str,
    body_text: str,
) -> EmailClassificationLLMResult:
    """Normalize commitments, insufficient-content confidence, and review flags."""
    text = f"{subject or ''}\n{body_text or ''}"
    updates: dict = {}

    insufficient = is_insufficient_email(subject=subject, body_text=body_text)
    if insufficient:
        updates["confidence"] = min(Decimal(parsed.confidence), Decimal("0.35"))
        updates["requires_human_review"] = True
        # Thin emails must not invent commitments.
        updates["commitment_detected"] = False
        updates["commitment_description"] = None

    # Never treat inferred suggestions as commitments.
    if parsed.commitment_detected and not has_explicit_commitment(text):
        updates["commitment_detected"] = False
        updates["commitment_description"] = None

    if not updates.get("commitment_detected", parsed.commitment_detected):
        updates["commitment_description"] = None

    if float(updates.get("confidence", parsed.confidence)) < 0.90:
        updates["requires_human_review"] = True

    if not updates:
        return parsed
    return parsed.model_copy(update=updates)


def apply_action_item_guards(
    parsed: ActionItemsLLMResult,
    *,
    classification_priority: Priority,
    subject: str,
    body_text: str,
    insufficient: bool,
) -> ActionItemsLLMResult:
    """Origin labeling, priority alignment, and dedupe."""
    text = f"{subject or ''}\n{body_text or ''}"
    guarded: list[ActionItemLLMResult] = []

    for item in parsed.action_items:
        origin = item.origin
        # If model omitted/mis-labeled, infer from email phrasing.
        if origin == ActionItemOrigin.EXPLICIT_REQUEST and not looks_like_explicit_request(
            text
        ):
            # Keep explicit only when the email itself asks for action, or title
            # clearly mirrors a request; otherwise downgrade to suggestion.
            if not looks_like_explicit_request(item.title) and not looks_like_explicit_request(
                item.description or ""
            ):
                origin = ActionItemOrigin.AI_SUGGESTION

        if insufficient and origin == ActionItemOrigin.AI_SUGGESTION:
            # Keep clarification-style suggestions, but force low priority alignment.
            priority = classification_priority
        else:
            priority = align_action_priority(
                classification_priority=classification_priority,
                action_priority=item.priority,
                origin=origin,
            )

        guarded.append(
            item.model_copy(
                update={
                    "origin": origin,
                    "priority": priority,
                    # Suggestions are not client-facing commitments.
                    "client_facing": (
                        item.client_facing
                        if origin == ActionItemOrigin.EXPLICIT_REQUEST
                        else False
                    ),
                }
            )
        )

    return ActionItemsLLMResult(action_items=dedupe_action_items(guarded))
