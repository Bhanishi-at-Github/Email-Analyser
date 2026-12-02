"""Deterministic heuristic provider for tests and local development."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Callable


class MockAIProvider:
    provider_name = "mock"

    def __init__(
        self,
        *,
        model_name: str = "mock-heuristic-v1",
        override: Callable[[str, str], dict[str, Any]] | None = None,
    ) -> None:
        self.model_name = model_name
        self._override = override
        self.calls: list[dict[str, str]] = []

    def health_check(self) -> dict[str, Any]:
        return {
            "ok": True,
            "provider": self.provider_name,
            "model": self.model_name,
            "models_visible": 0,
        }

    def complete_json(
        self,
        *,
        system: str,
        user: str,
        schema_hint: str | None = None,
    ) -> dict[str, Any]:
        self.calls.append({"system": system[:200], "user": user[:500]})
        if self._override is not None:
            return self._override(system, user)

        if "action_items" in (schema_hint or "") or "Extract actionable" in system:
            return self._action_items(user)
        if "conversation_status" in (schema_hint or "") or "complete email conversation" in system:
            return self._thread(user)
        return self._email(user)

    def _email(self, user: str) -> dict[str, Any]:
        text = user.lower()
        category = "general_communication"
        priority = "medium"
        sentiment = "neutral"
        response_required = True
        action_required = False
        client_waiting = False
        follow_up = False
        commitment = False
        commitment_desc = None
        deadline_value = None
        deadline_source = None

        if any(w in text for w in ("escalat", "complaint", "unacceptable", "ceo", "urgent concern")):
            category = "escalation"
            priority = "high"
            sentiment = "frustrated"
            action_required = True
            client_waiting = True
            follow_up = True
        elif any(w in text for w in ("bug", "defect", "crash", "error", "broken", "not working")):
            category = "bug_report"
            priority = "high"
            sentiment = "negative"
            action_required = True
            client_waiting = True
        elif any(w in text for w in ("estimate", "quotation", "quote", "timeline", "how long", "effort")):
            category = "estimation"
            priority = "medium"
            action_required = True
            response_required = True
        elif any(w in text for w in ("feature", "requirement", "enhancement", "need to add", "change request")):
            category = "requirement"
            priority = "medium"
            action_required = True

        if "outage" in text or "production down" in text or "data loss" in text:
            priority = "critical"
            category = "escalation" if category == "general_communication" else category
            sentiment = "frustrated"
            client_waiting = True

        if "thank" in text and "please" not in text:
            sentiment = "positive"
            response_required = False

        due = re.search(
            r"by\s+(\d{4}-\d{2}-\d{2})",
            text,
        ) or re.search(r"deadline[:\s]+(\d{4}-\d{2}-\d{2})", text)
        if due:
            deadline_source = due.group(0)
            try:
                deadline_value = datetime.fromisoformat(due.group(1)).replace(
                    tzinfo=timezone.utc
                ).isoformat()
            except ValueError:
                deadline_value = None

        if "we will" in text or "i will" in text or "we'll" in text:
            commitment = True
            commitment_desc = "Explicit commitment phrasing detected in message"

        if "follow up" in text or "following up" in text:
            follow_up = True

        return {
            "category": category,
            "priority": priority,
            "sentiment": sentiment,
            "summary": f"Mock classification as {category.replace('_', ' ')}.",
            "key_points": [f"Detected category signals for {category}"],
            "response_required": response_required,
            "action_required": action_required,
            "client_waiting": client_waiting,
            "follow_up_required": follow_up,
            "deadline_detected": bool(deadline_value or deadline_source),
            "deadline": {"value": deadline_value, "source_text": deadline_source},
            "commitment_detected": commitment,
            "commitment_description": commitment_desc,
            "client_name": None,
            "project_name": None,
            "suggested_actions": (
                ["Review and respond"] if response_required else ["Archive if informational"]
            ),
            "evidence": ["heuristic match from untrusted email block"],
            "explanation": "Heuristic mock provider classification for local/dev.",
            "confidence": 0.72 if category != "general_communication" else 0.65,
            "requires_human_review": True,
        }

    def _thread(self, user: str) -> dict[str, Any]:
        email = self._email(user)
        waiting = bool(email["client_waiting"])
        return {
            "overall_summary": email["summary"],
            "primary_issue": email["key_points"][0] if email["key_points"] else None,
            "conversation_status": (
                "waiting_on_internal" if waiting else "open"
            ),
            "primary_category": email["category"],
            "latest_client_request": email["summary"],
            "latest_internal_response": None,
            "client_waiting": waiting,
            "issue_resolved": False,
            "pending_actions": email["suggested_actions"],
            "outstanding_commitments": (
                [email["commitment_description"]]
                if email["commitment_detected"] and email["commitment_description"]
                else []
            ),
            "follow_up_requirements": (
                ["Follow up with client"] if email["follow_up_required"] else []
            ),
            "latest_deadline": email["deadline"],
            "evidence": email["evidence"],
            "explanation": "Heuristic thread analysis from full conversation context.",
            "confidence": email["confidence"],
            "requires_human_review": True,
        }

    def _action_items(self, user: str) -> dict[str, Any]:
        email = self._email(user)
        body_section = user
        if "body:\n" in user.lower():
            body_section = user.lower().split("body:\n", 1)[-1]
        thin = len(body_section.strip()) < 80

        if thin and not email["action_required"]:
            return {
                "action_items": [
                    {
                        "title": "Ask for clarification",
                        "description": "Email lacks sufficient detail",
                        "assigned_owner": None,
                        "due_at": None,
                        # Intentionally higher than classification to exercise alignment guards.
                        "priority": "medium",
                        "status": "open",
                        "origin": "ai_suggestion",
                        "client_facing": False,
                        "follow_up_required": True,
                        "source_email_id": None,
                    }
                ]
            }

        if not email["action_required"] and email["category"] == "general_communication":
            return {"action_items": []}

        explicit = any(
            phrase in user.lower()
            for phrase in ("please ", "can you", "could you", "need you to", "kindly ")
        )
        return {
            "action_items": [
                {
                    "title": f"Handle {email['category'].replace('_', ' ')}",
                    "description": email["summary"],
                    "assigned_owner": None,
                    "due_at": email["deadline"]["value"],
                    "priority": email["priority"],
                    "status": "open",
                    "origin": "explicit_request" if explicit else "ai_suggestion",
                    "client_facing": email["client_waiting"] if explicit else False,
                    "follow_up_required": email["follow_up_required"],
                    "source_email_id": None,
                }
            ]
        }
