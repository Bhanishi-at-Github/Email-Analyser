"""Post-processing guards for AI classification and action-item consistency.

Guards never raise model confidence. Review is decided separately from the score
and a true review flag is never turned off.
"""

from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal

from app.ai.llm_schemas import (
    ActionItemLLMResult,
    ActionItemsLLMResult,
    EmailClassificationLLMResult,
)
from app.constants import HUMAN_ACTION_EDIT_MODEL
from app.models.enums import ActionItemOrigin, EmailCategory, Priority

PRIORITY_RANK: dict[Priority, int] = {
    Priority.LOW: 0,
    Priority.MEDIUM: 1,
    Priority.HIGH: 2,
    Priority.CRITICAL: 3,
}

# Kept in sync with Settings.classification_confidence_review_threshold.
DEFAULT_REVIEW_THRESHOLD = 0.90

# Explicit commitment phrasing only — inferred next steps are not commitments.
_COMMITMENT_RE = re.compile(
    r"\b("
    r"i will|we will|i'll|we'll|i commit|we commit|"
    r"i promise|we promise|guaranteed by|will deliver by|"
    r"i can confirm we will|we are committing"
    r")\b",
    re.IGNORECASE,
)

# Direct, polite, and indirect requests. "please do not reply" is not a request.
_EXPLICIT_REQUEST_RE = re.compile(
    r"\b("
    r"please\s+(?!do not\b|don't\b|dont\b)"
    r"(send|provide|fix|review|confirm|share|update|look|check|advise|help|"
    r"investigate|estimate|quote|take)|"
    r"can you\s+(please\s+)?(send|provide|fix|review|confirm|share|update|look|check|"
    r"advise|help|investigate|estimate|quote|take|add|correct)|"
    r"could you\s+(please\s+)?(send|provide|fix|review|confirm|share|update|look|check|"
    r"advise|help|investigate|estimate|quote|take|add|correct)|"
    r"would you mind\b|"
    r"would you please\b|"
    r"could someone\b|"
    r"can someone\b|"
    r"need you to\b|"
    r"kindly\s+|"
    r"request(ing)?\s+(you\s+)?to\b|"
    r"action required|please action|"
    r"it would help if\b|"
    r"it would be (great|helpful) if\b|"
    r"appreciate it if you\b|"
    r"hoping you (can|could)\b|"
    r"let me know (the|when|whether|what|how|if the|if this|if we)\b|"
    r"we need\b.{0,80}\b(fixed|updated|reviewed|sent|provided|confirmed|checked)"
    r")\b",
    re.IGNORECASE,
)

_QUESTION_RE = re.compile(r"\?|\bany update\b", re.IGNORECASE)

_COURTESY_RE = re.compile(
    r"\blet me know if you (need|have) (anything|any questions|questions)\b",
    re.IGNORECASE,
)

_URGENCY_RE = re.compile(
    r"\b("
    r"production (is )?down|production outage|system is down|data loss|"
    r"security breach"
    r")\b",
    re.IGNORECASE,
)

_AUTOMATED_RE = re.compile(
    r"\b("
    r"this is an automated (message|notification|email)|"
    r"do not reply|please do not reply|"
    r"noreply@|no-reply@|auto-generated|automatic notification|"
    r"no action (is )?required"
    r")\b",
    re.IGNORECASE,
)

_COMPLETED_RE = re.compile(
    r"\b("
    r"(has been|is now|was) (completed|resolved|fixed|closed|done)|"
    r"issue (has been )?(resolved|fixed|closed)|"
    r"no further action|"
    r"request is (now )?(complete|closed)|"
    r"marking (this|it) (as )?closed|"
    r"this (ticket|request|issue) is closed"
    r")\b",
    re.IGNORECASE,
)

_ACK_RE = re.compile(
    r"\b(thanks|thank you|got it|acknowledged|acknowledgement|sounds good|"
    r"much appreciated|received and noted|noted)\b",
    re.IGNORECASE,
)

_FYI_RE = re.compile(
    r"\b(fyi|for your information|for visibility|looping you in|"
    r"for your awareness|no reply needed|no response needed)\b",
    re.IGNORECASE,
)

_STATUS_RE = re.compile(
    r"\b("
    r"status update|"
    r"deployment (has )?(finished|completed|succeeded)|"
    r"build (passed|succeeded|is green)|"
    r"just informing you|"
    r"informational (only|update)|"
    r"sharing a status"
    r")\b",
    re.IGNORECASE,
)

_DEFECT_RE = re.compile(
    r"\b(bug|error|crash|broken|fail(?:ed|ure)?|outage|incorrect|wrong|issue|defect)\b",
    re.IGNORECASE,
)

_DATE_HINT_RE = re.compile(
    r"("
    r"\d{4}-\d{2}-\d{2}"
    r"|\b\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?\b"
    r"|\b(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|tomorrow|today)\b"
    r"|\bnext (?:week|month|monday|tuesday|wednesday|thursday|friday)\b"
    r"|\b(?:end of (?:day|week|month)|eod|cob)\b"
    r")",
    re.IGNORECASE,
)

_GENERIC_OWNERS = frozenset(
    {
        "team",
        "client",
        "customer",
        "support",
        "we",
        "you",
        "me",
        "us",
        "someone",
        "user",
        "developer",
        "dev",
        "engineering",
        "unassigned",
        "unknown",
        "owner",
        "sender",
        "recipient",
    }
)

_PUNCT_RE = re.compile(r"[^\w\s]", re.UNICODE)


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


def has_genuine_request(text: str) -> bool:
    """True for a real question or ask, including polite and indirect wording."""
    cleaned = _COURTESY_RE.sub(" ", text or "")
    if _URGENCY_RE.search(cleaned):
        return True
    if looks_like_explicit_request(cleaned):
        return True
    return bool(_QUESTION_RE.search(cleaned))


def non_actionable_reason(text: str) -> str | None:
    """Return why a message needs no reply, or None when it might."""
    if has_genuine_request(text):
        return None
    if _AUTOMATED_RE.search(text or ""):
        return "automated_notification"
    if _COMPLETED_RE.search(text or ""):
        return "completed_request"
    if _ACK_RE.search(text or "") and len(text or "") <= 400 and not _DEFECT_RE.search(text or ""):
        return "acknowledgement"
    if _FYI_RE.search(text or ""):
        return "fyi"
    if _STATUS_RE.search(text or ""):
        return "status_update"
    return None


def resolve_requires_human_review(
    *,
    model_requires_review: bool,
    confidence: Decimal | float,
    category: EmailCategory | None,
    priority: Priority | None,
    insufficient: bool,
    threshold: float = DEFAULT_REVIEW_THRESHOLD,
) -> bool:
    """Decide review without changing confidence.

    A model flag of true is kept. The 0.90 threshold still forces review.
    A critical escalation is reviewed even when confidence is at or above 0.90.
    """
    if model_requires_review or insufficient:
        return True
    if float(confidence) < threshold:
        return True
    if category == EmailCategory.ESCALATION and priority == Priority.CRITICAL:
        return True
    return False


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
    """Case, whitespace, and punctuation folding for duplicate detection."""
    lowered = _PUNCT_RE.sub(" ", (title or "").lower())
    return " ".join(lowered.split())


def dedupe_action_items(items: list[ActionItemLLMResult]) -> list[ActionItemLLMResult]:
    """Keep one item per normalized title, preferring an explicit request."""
    ranked = sorted(
        items,
        key=lambda item: 0 if item.origin == ActionItemOrigin.EXPLICIT_REQUEST else 1,
    )
    seen: set[str] = set()
    unique: list[ActionItemLLMResult] = []
    for item in ranked:
        key = normalize_action_title(item.title)
        if not key or key in seen:
            continue
        seen.add(key)
        unique.append(item)
    return unique


def owner_is_grounded(owner: str | None, *texts: str | None) -> bool:
    """True only when the owner string appears in the source text."""
    if owner is None or not owner.strip():
        return False
    cleaned = " ".join(owner.lower().split())
    if cleaned in _GENERIC_OWNERS or len(cleaned) < 3:
        return False
    blob = " ".join(" ".join((text or "").lower().split()) for text in texts)
    return cleaned in blob


def deadline_is_grounded(due_at: datetime | None, *texts: str | None) -> bool:
    """True when a due date is absent or the text states a date or weekday."""
    if due_at is None:
        return True
    blob = "\n".join(text or "" for text in texts)
    if due_at.strftime("%Y-%m-%d") in blob:
        return True
    return bool(_DATE_HINT_RE.search(blob))


def _response_action_updates(
    parsed: EmailClassificationLLMResult,
    text: str,
) -> dict:
    """Correct reply/action flags. Never touches confidence."""
    cleaned = _COURTESY_RE.sub(" ", text)
    explicit = looks_like_explicit_request(cleaned) or bool(_URGENCY_RE.search(cleaned))
    question = bool(_QUESTION_RE.search(cleaned))
    if explicit:
        updates: dict = {}
        if not parsed.response_required:
            updates["response_required"] = True
        if not parsed.action_required:
            updates["action_required"] = True
        return updates
    if question:
        updates = {}
        if not parsed.response_required:
            updates["response_required"] = True
        if _DEFECT_RE.search(cleaned):
            if not parsed.action_required:
                updates["action_required"] = True
        else:
            updates["action_required"] = False
        return updates
    if non_actionable_reason(text) is not None:
        return {"response_required": False, "action_required": False}
    return {}


def apply_classification_guards(
    parsed: EmailClassificationLLMResult,
    *,
    subject: str,
    body_text: str,
    review_threshold: float = DEFAULT_REVIEW_THRESHOLD,
) -> EmailClassificationLLMResult:
    """Normalize commitments, thin-content confidence, reply flags, and review."""
    text = f"{subject or ''}\n{body_text or ''}"
    model_review = bool(parsed.requires_human_review)
    model_confidence = Decimal(parsed.confidence)
    updates: dict = {}

    insufficient = is_insufficient_email(subject=subject, body_text=body_text)
    if insufficient:
        capped = min(model_confidence, Decimal("0.35"))
        updates["confidence"] = capped
        updates["commitment_detected"] = False
        updates["commitment_description"] = None

    if parsed.commitment_detected and not has_explicit_commitment(text):
        updates["commitment_detected"] = False
        updates["commitment_description"] = None

    if not updates.get("commitment_detected", parsed.commitment_detected):
        updates["commitment_description"] = None

    updates.update(_response_action_updates(parsed, text))

    confidence = Decimal(updates.get("confidence", model_confidence))
    if confidence > model_confidence:
        confidence = model_confidence
        updates["confidence"] = confidence

    if resolve_requires_human_review(
        model_requires_review=model_review,
        confidence=confidence,
        category=parsed.category,
        priority=parsed.priority,
        insufficient=insufficient,
        threshold=review_threshold,
    ):
        updates["requires_human_review"] = True

    if not updates:
        return parsed
    return parsed.model_copy(update=updates)


def _resolve_origin(item: ActionItemLLMResult, text: str) -> ActionItemOrigin:
    email_request = looks_like_explicit_request(text) or bool(_URGENCY_RE.search(text))
    item_request = looks_like_explicit_request(item.title) or looks_like_explicit_request(
        item.description or ""
    )
    origin = item.origin
    if origin == ActionItemOrigin.EXPLICIT_REQUEST and not email_request and not item_request:
        return ActionItemOrigin.AI_SUGGESTION
    if origin == ActionItemOrigin.AI_SUGGESTION and email_request and item_request:
        return ActionItemOrigin.EXPLICIT_REQUEST
    if origin == ActionItemOrigin.AI_SUGGESTION and email_request and _URGENCY_RE.search(text):
        return ActionItemOrigin.EXPLICIT_REQUEST
    return origin


def _response_only(text: str) -> bool:
    """A status question needs a reply, not a tracked task."""
    cleaned = _COURTESY_RE.sub(" ", text or "")
    if looks_like_explicit_request(cleaned) or _URGENCY_RE.search(cleaned):
        return False
    if not _QUESTION_RE.search(cleaned):
        return False
    return not _DEFECT_RE.search(cleaned)


def apply_action_item_guards(
    parsed: ActionItemsLLMResult,
    *,
    classification_priority: Priority,
    subject: str,
    body_text: str,
    insufficient: bool,
    action_required: bool | None = None,
) -> ActionItemsLLMResult:
    """Origin labeling, grounded owners and dates, priority alignment, and dedupe.

    Classification guards must already have produced action_required. Suggestions
    are dropped when that flag is false or when the note is only a status question.
    A short body alone does not remove a suggestion when the classification says
    work is required. Explicit requests that are present in the text are kept.
    """
    text = f"{subject or ''}\n{body_text or ''}"
    if non_actionable_reason(text) is not None:
        return ActionItemsLLMResult(action_items=[])

    thin_without_required_work = insufficient and action_required is not True
    drop_suggestions = (
        action_required is False or _response_only(text) or thin_without_required_work
    )
    guarded: list[ActionItemLLMResult] = []
    for item in parsed.action_items:
        origin = _resolve_origin(item, text)
        if drop_suggestions and origin == ActionItemOrigin.AI_SUGGESTION:
            continue
        priority = align_action_priority(
            classification_priority=classification_priority,
            action_priority=item.priority,
            origin=origin,
        )
        owner = item.assigned_owner if owner_is_grounded(item.assigned_owner, text) else None
        due_at = item.due_at if deadline_is_grounded(item.due_at, text) else None
        guarded.append(
            item.model_copy(
                update={
                    "origin": origin,
                    "priority": priority,
                    "assigned_owner": owner,
                    "due_at": due_at,
                    "client_facing": (
                        item.client_facing
                        if origin == ActionItemOrigin.EXPLICIT_REQUEST
                        else False
                    ),
                }
            )
        )

    return ActionItemsLLMResult(action_items=dedupe_action_items(guarded))


__all__ = [
    "HUMAN_ACTION_EDIT_MODEL",
    "apply_action_item_guards",
    "apply_classification_guards",
    "dedupe_action_items",
    "normalize_action_title",
    "resolve_requires_human_review",
]
