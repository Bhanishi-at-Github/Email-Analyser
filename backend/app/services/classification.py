"""Classification persistence and human-correction audit trail."""

from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.enums import EmailCategory, Priority
from app.services.ai_guards import resolve_requires_human_review
from app.repositories.classification import ClassificationRepository
from app.repositories.email import EmailRepository
from app.schemas.classification import (
    ClassificationCorrectionCreate,
    ClassificationCreate,
    ClassificationRead,
    EditableClassificationField,
)

ALLOWED_CORRECTION_FIELDS: frozenset[str] = frozenset({"category", "priority", "summary"})


class ClassificationService:
    def __init__(self, session: Session) -> None:
        self._session = session
        self._classifications = ClassificationRepository(session)
        self._emails = EmailRepository(session)
        self._settings = get_settings()

    def store_classification(
        self,
        payload: ClassificationCreate,
        *,
        organization_id: UUID | None = None,
    ) -> ClassificationRead:
        """Validate and persist AI output. Low confidence forces human review."""
        email = self._emails.get_by_id(
            payload.email_id,
            organization_id=organization_id,
        )
        if email is None:
            raise ValueError(f"Email {payload.email_id} not found")

        data = payload.model_copy()
        threshold = self._settings.classification_confidence_review_threshold
        # Review is independent of the stored score. A true flag is never cleared.
        if resolve_requires_human_review(
            model_requires_review=bool(data.requires_human_review),
            confidence=data.confidence,
            category=data.category,
            priority=data.priority,
            insufficient=False,
            threshold=threshold,
        ):
            data = data.model_copy(update={"requires_human_review": True})

        saved = self._classifications.create(data)
        return ClassificationRead.model_validate(saved)

    def apply_corrections(
        self,
        *,
        email_id: UUID,
        actor_user_id: UUID,
        updates: dict[EditableClassificationField, Any],
        organization_id: UUID | None = None,
    ) -> ClassificationRead:
        """
        Apply allowlisted field corrections.

        Original AI classification rows are retained; a new current row is written
        and each changed field is audited in classification_corrections.
        """
        email = self._emails.get_by_id(email_id, organization_id=organization_id)
        if email is None:
            raise ValueError(f"Email {email_id} not found")

        current = self._classifications.get_current_for_email(email_id)
        if current is None:
            raise ValueError(f"No current classification for email {email_id}")

        unknown = set(updates) - ALLOWED_CORRECTION_FIELDS
        if unknown:
            raise ValueError(f"Fields not editable: {sorted(unknown)}")

        changed: dict[str, Any] = {}
        for field_name, new_value in updates.items():
            old_value = getattr(current, field_name)
            if isinstance(old_value, (EmailCategory, Priority)):
                old_comparable: Any = old_value.value
            else:
                old_comparable = old_value

            new_comparable = (
                new_value.value if hasattr(new_value, "value") else new_value
            )
            if old_comparable == new_comparable:
                continue

            self._classifications.record_correction(
                ClassificationCorrectionCreate(
                    email_id=email_id,
                    actor_user_id=actor_user_id,
                    field_name=field_name,  # type: ignore[arg-type]
                    old_value=old_comparable,
                    new_value=new_comparable,
                )
            )
            changed[field_name] = new_value

        if not changed:
            return ClassificationRead.model_validate(current)

        new_payload = ClassificationCreate(
            email_id=email_id,
            model_provider=current.model_provider,
            model_name="human-correction",
            prompt_version=current.prompt_version,
            category=changed.get("category", current.category),
            priority=changed.get("priority", current.priority),
            sentiment=current.sentiment,
            summary=changed.get("summary", current.summary),
            response_required=current.response_required,
            action_required=current.action_required,
            client_waiting=getattr(current, "client_waiting", False),
            follow_up_required=getattr(current, "follow_up_required", False),
            deadline_detected=getattr(current, "deadline_detected", False),
            commitment_detected=getattr(current, "commitment_detected", False),
            commitment_description=getattr(current, "commitment_description", None),
            key_points=list(getattr(current, "key_points", None) or []),
            evidence=list(getattr(current, "evidence", None) or []),
            explanation=getattr(current, "explanation", None),
            client_name=current.client_name,
            project_name=current.project_name,
            deadline_at=current.deadline_at,
            deadline_source_text=current.deadline_source_text,
            suggested_actions=list(current.suggested_actions or []),
            confidence=current.confidence,
            requires_human_review=False,
            raw_output=None,
            is_current=True,
        )
        saved = self._classifications.create(new_payload)
        return ClassificationRead.model_validate(saved)
