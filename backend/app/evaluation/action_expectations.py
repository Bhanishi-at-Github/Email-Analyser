"""Action-item labels for the 17 synthetic fixtures.

These labels were written from the fixture text. They are not model output
and they are not mailbox mail. They are kept separate from synthetic_cases
so the existing guard fixtures stay unchanged.
"""

from __future__ import annotations

from typing import Any

# keywords: a prediction matches when any keyword appears in the title or description.
# origin is the label for that expected task. owner and due_at are null in every
# fixture because none of the texts name a person or a due date.
ACTION_EXPECTATIONS: dict[str, list[dict[str, Any]]] = {
    "requirement_export": [
        {"keywords": ["export"], "origin": "explicit_request"},
    ],
    "ordinary_bug": [
        {"keywords": ["weight", "4455", "calculation"], "origin": "ai_suggestion"},
    ],
    "ordinary_bug_called_escalation": [
        {"keywords": ["weight", "4455", "calculation"], "origin": "ai_suggestion"},
    ],
    "critical_escalation": [
        {"keywords": ["escalat", "outage", "production"], "origin": "explicit_request"},
    ],
    "estimation_request": [
        {"keywords": ["estimate", "effort"], "origin": "explicit_request"},
    ],
    "acknowledgement": [],
    "fyi_notes": [],
    "automated_notice": [],
    "completed_request": [],
    "status_update": [],
    "polite_review": [
        {"keywords": ["review", "total"], "origin": "explicit_request"},
    ],
    "indirect_request": [
        {"keywords": ["column", "quantity", "duplicate"], "origin": "explicit_request"},
    ],
    "question_only": [],
    "thanks_plus_request": [
        {"keywords": ["invoice"], "origin": "explicit_request"},
    ],
    "short_ambiguous": [],
    "model_review_kept": [],
    "fyi_mentions_bug": [],
    "thanks_contains_requirement": [
        {"keywords": ["export", "csv"], "origin": "explicit_request"},
    ],
    "fyi_unresolved_defect": [],
    "polite_medium_review": [
        {"keywords": ["review", "price", "survey"], "origin": "explicit_request"},
    ],
    "status_question_no_task": [],
    "explicit_send_task": [
        {"keywords": ["price", "file", "survey"], "origin": "explicit_request"},
    ],
    "short_ping": [],
    "high_impact_escalation": [
        {"keywords": ["escalat", "checkout", "outage", "production"], "origin": "explicit_request"},
    ],
}
