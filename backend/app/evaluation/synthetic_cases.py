"""Hand-labeled synthetic emails for guard and scoring checks.

These bodies are invented examples. They are not mailbox messages.
`model_output` is a stand-in prediction so the scorer can run without Groq.
"""

from __future__ import annotations

from typing import Any


def _prediction(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "category": "general_communication",
        "priority": "low",
        "sentiment": "neutral",
        "summary": "Synthetic model summary.",
        "key_points": ["Synthetic point"],
        "response_required": True,
        "action_required": True,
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
        "explanation": "Fixture prediction, not a live model call.",
        "confidence": 0.84,
        "requires_human_review": False,
    }
    base.update(overrides)
    return base


def synthetic_cases() -> list[dict[str, Any]]:
    return [
        {
            "id": "requirement_export",
            "subject": "Export on the orders page",
            "body": (
                "Could you please add an export button on the orders page so "
                "finance can download the monthly file?"
            ),
            "model_output": _prediction(
                category="requirement",
                priority="medium",
                summary="Sender asks for an orders export.",
                confidence=0.86,
            ),
            "label": {
                "category": "requirement",
                "priority": "medium",
                "response_required": True,
                "action_required": True,
            },
        },
        {
            "id": "ordinary_bug",
            "subject": "Wrong net weight",
            "body": (
                "The net weight on order 4455-R is calculated incorrectly. "
                "It shows 12 kg instead of 10 kg."
            ),
            "model_output": _prediction(
                category="bug_report",
                priority="medium",
                sentiment="negative",
                summary="Net weight for order 4455-R is wrong.",
                confidence=0.88,
            ),
            "label": {
                "category": "bug_report",
                "priority": "medium",
                "response_required": True,
                "action_required": True,
            },
        },
        {
            "id": "ordinary_bug_called_escalation",
            "subject": "Wrong net weight again",
            "body": (
                "The net weight on order 4455-R is calculated incorrectly. "
                "It shows 12 kg instead of 10 kg."
            ),
            "model_output": _prediction(
                category="escalation",
                priority="critical",
                sentiment="frustrated",
                summary="Model over-called a normal defect as a critical escalation.",
                confidence=0.70,
            ),
            "label": {
                "category": "bug_report",
                "priority": "medium",
                "response_required": True,
                "action_required": True,
            },
            "expect_category_miss": True,
        },
        {
            "id": "critical_escalation",
            "subject": "Production is down",
            "body": (
                "This is the third outage this month. Please escalate this to "
                "your manager. Production is down for all stores."
            ),
            "model_output": _prediction(
                category="escalation",
                priority="critical",
                sentiment="frustrated",
                summary="Stores are down and the sender asked to escalate.",
                response_required=False,
                action_required=False,
                confidence=0.96,
            ),
            "label": {
                "category": "escalation",
                "priority": "critical",
                "response_required": True,
                "action_required": True,
            },
        },
        {
            "id": "estimation_request",
            "subject": "Estimate for two tabs",
            "body": (
                "Could you provide an effort estimate for the market execution "
                "and price survey tabs?"
            ),
            "model_output": _prediction(
                category="estimation",
                priority="medium",
                summary="Sender wants an effort estimate.",
                response_required=False,
                action_required=False,
                confidence=0.90,
            ),
            "label": {
                "category": "estimation",
                "priority": "medium",
                "response_required": True,
                "action_required": True,
            },
        },
        {
            "id": "acknowledgement",
            "subject": "Re: Release notes",
            "body": "Thanks for the update. Received and noted.",
            "model_output": _prediction(
                category="general_communication",
                priority="low",
                sentiment="positive",
                summary="Sender acknowledges the update.",
                confidence=0.93,
            ),
            "label": {
                "category": "general_communication",
                "priority": "low",
                "response_required": False,
                "action_required": False,
            },
        },
        {
            "id": "fyi_notes",
            "subject": "Release notes 2.4",
            "body": (
                "FYI, the release notes for version 2.4 are attached for your "
                "records. No reply needed."
            ),
            "model_output": _prediction(
                summary="Release notes shared for visibility.",
                confidence=0.91,
            ),
            "label": {
                "category": "general_communication",
                "priority": "low",
                "response_required": False,
                "action_required": False,
            },
        },
        {
            "id": "automated_notice",
            "subject": "Build notification",
            "body": (
                "This is an automated notification from the build system. "
                "Do not reply to this message."
            ),
            "model_output": _prediction(
                summary="Automated build notification.",
                confidence=0.94,
            ),
            "label": {
                "category": "general_communication",
                "priority": "low",
                "response_required": False,
                "action_required": False,
            },
        },
        {
            "id": "completed_request",
            "subject": "Duplicate column",
            "body": (
                "The duplicate quantity column issue has been fixed and this "
                "request is closed. No further action is needed."
            ),
            "model_output": _prediction(
                summary="The duplicate-column request is already closed.",
                confidence=0.90,
            ),
            "label": {
                "category": "general_communication",
                "priority": "low",
                "response_required": False,
                "action_required": False,
            },
        },
        {
            "id": "status_update",
            "subject": "Deployment status",
            "body": (
                "Status update: last night's deployment succeeded and the "
                "build is green."
            ),
            "model_output": _prediction(
                summary="Deployment succeeded.",
                confidence=0.92,
            ),
            "label": {
                "category": "general_communication",
                "priority": "low",
                "response_required": False,
                "action_required": False,
            },
        },
        {
            "id": "polite_review",
            "subject": "Order totals",
            "body": "Would you mind reviewing the order totals when you have a moment?",
            "model_output": _prediction(
                priority="medium",
                summary="Sender asks for a review of the totals.",
                response_required=False,
                action_required=False,
                confidence=0.87,
            ),
            "label": {
                "category": "general_communication",
                "priority": "medium",
                "response_required": True,
                "action_required": True,
            },
        },
        {
            "id": "indirect_request",
            "subject": "Quantity columns",
            "body": (
                "It would help if someone could check the duplicate quantity "
                "columns on the order form."
            ),
            "model_output": _prediction(
                category="requirement",
                priority="medium",
                summary="Sender wants the duplicate columns checked.",
                response_required=False,
                action_required=False,
                confidence=0.80,
            ),
            "label": {
                "category": "requirement",
                "priority": "medium",
                "response_required": True,
                "action_required": True,
            },
        },
        {
            "id": "question_only",
            "subject": "Invoice",
            "body": "Any update on the invoice you mentioned yesterday?",
            "model_output": _prediction(
                priority="medium",
                summary="Sender asks for an invoice update.",
                confidence=0.84,
            ),
            "label": {
                "category": "general_communication",
                "priority": "medium",
                "response_required": True,
                "action_required": False,
            },
        },
        {
            "id": "thanks_plus_request",
            "subject": "Corrected invoice",
            "body": "Thanks for the update. Please send the corrected invoice when you can.",
            "model_output": _prediction(
                priority="medium",
                summary="Sender still needs the corrected invoice.",
                response_required=False,
                action_required=False,
                confidence=0.86,
            ),
            "label": {
                "category": "general_communication",
                "priority": "medium",
                "response_required": True,
                "action_required": True,
            },
        },
        {
            "id": "short_ambiguous",
            "subject": "Quick thought",
            "body": "Thoughts?",
            "model_output": _prediction(
                summary="Too little content to classify.",
                confidence=0.80,
            ),
            "label": {
                "category": "general_communication",
                "priority": "low",
                "response_required": True,
                "action_required": False,
            },
        },
        {
            "id": "model_review_kept",
            "subject": "Thursday workshop",
            "body": "The workshop agenda for Thursday is attached for the planning meeting.",
            "model_output": _prediction(
                summary="Agenda attached for the workshop.",
                response_required=False,
                action_required=False,
                confidence=0.91,
                requires_human_review=True,
            ),
            "label": {
                "category": "general_communication",
                "priority": "low",
                "response_required": False,
                "action_required": False,
            },
        },
        {
            "id": "fyi_mentions_bug",
            "subject": "Login bug visibility",
            "body": "FYI, the login bug is still open in the test environment.",
            "model_output": _prediction(
                category="bug_report",
                priority="medium",
                summary="Login bug remains open in test.",
                confidence=0.80,
            ),
            "label": {
                "category": "bug_report",
                "priority": "medium",
                "response_required": False,
                "action_required": False,
            },
        },
        {
            "id": "thanks_contains_requirement",
            "subject": "Thanks and a CSV export",
            "body": (
                "Thanks for the demo yesterday. Could you add a CSV export on "
                "the orders page so finance can close the month?"
            ),
            "model_output": _prediction(
                category="requirement",
                priority="medium",
                summary="Sender asks for a CSV export after thanking the team.",
                response_required=True,
                action_required=True,
                confidence=0.86,
            ),
            "label": {
                "category": "requirement",
                "priority": "medium",
                "response_required": True,
                "action_required": True,
            },
        },
        {
            "id": "fyi_unresolved_defect",
            "subject": "Invoice total visibility",
            "body": (
                "FYI, the invoice total is still wrong for one customer in the "
                "test environment. Sharing this for visibility only."
            ),
            "model_output": _prediction(
                category="bug_report",
                priority="medium",
                summary="An unresolved invoice-total defect was shared for visibility.",
                response_required=False,
                action_required=False,
                confidence=0.91,
            ),
            "label": {
                "category": "bug_report",
                "priority": "medium",
                "response_required": False,
                "action_required": False,
            },
        },
        {
            "id": "polite_medium_review",
            "subject": "Price survey review",
            "body": (
                "Would you mind reviewing the price survey numbers? "
                "This is a normal review, not an outage."
            ),
            "model_output": _prediction(
                priority="medium",
                summary="Sender asks for an ordinary review of the price survey.",
                response_required=True,
                action_required=True,
                confidence=0.90,
            ),
            "label": {
                "category": "general_communication",
                "priority": "medium",
                "response_required": True,
                "action_required": True,
            },
        },
        {
            "id": "status_question_no_task",
            "subject": "Invoice approval",
            "body": "Can you tell me whether yesterday's invoice was approved?",
            "model_output": _prediction(
                priority="medium",
                summary="Sender asks whether the invoice was approved.",
                response_required=True,
                action_required=False,
                confidence=0.88,
            ),
            "label": {
                "category": "general_communication",
                "priority": "medium",
                "response_required": True,
                "action_required": False,
            },
        },
        {
            "id": "explicit_send_task",
            "subject": "Corrected price file",
            "body": "Please send the corrected price file for the survey tab.",
            "model_output": _prediction(
                priority="medium",
                summary="Sender asks for the corrected price file.",
                response_required=True,
                action_required=True,
                confidence=0.90,
            ),
            "label": {
                "category": "general_communication",
                "priority": "medium",
                "response_required": True,
                "action_required": True,
            },
        },
        {
            "id": "short_ping",
            "subject": "Ping",
            "body": "Ping",
            "model_output": _prediction(
                summary="Too little content to classify.",
                response_required=False,
                action_required=False,
                confidence=0.80,
            ),
            "label": {
                "category": "general_communication",
                "priority": "low",
                "response_required": False,
                "action_required": False,
            },
        },
        {
            "id": "high_impact_escalation",
            "subject": "Checkout outage",
            "body": (
                "Production checkout is down for every store and orders cannot "
                "be placed. Please escalate this to your manager now."
            ),
            "model_output": _prediction(
                category="escalation",
                priority="critical",
                sentiment="frustrated",
                summary="Checkout is down and the sender asked to escalate.",
                response_required=True,
                action_required=True,
                confidence=0.96,
            ),
            "label": {
                "category": "escalation",
                "priority": "critical",
                "response_required": True,
                "action_required": True,
            },
        },
    ]
