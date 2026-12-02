"""Classification and correction persistence."""

from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models.classification_correction import ClassificationCorrection
from app.models.email_classification import EmailClassification
from app.schemas.classification import (
    ClassificationCorrectionCreate,
    ClassificationCreate,
)


class ClassificationRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_current_for_email(self, email_id: UUID) -> EmailClassification | None:
        statement = select(EmailClassification).where(
            EmailClassification.email_id == email_id,
            EmailClassification.is_current.is_(True),
        )
        return self._session.scalar(statement)

    def create(self, payload: ClassificationCreate) -> EmailClassification:
        """Persist a classification. Marks prior current rows as not current."""
        if payload.is_current:
            self._session.execute(
                update(EmailClassification)
                .where(
                    EmailClassification.email_id == payload.email_id,
                    EmailClassification.is_current.is_(True),
                )
                .values(is_current=False)
            )

        classification = EmailClassification(**payload.model_dump())
        self._session.add(classification)
        self._session.flush()
        return classification

    def record_correction(
        self,
        payload: ClassificationCorrectionCreate,
    ) -> ClassificationCorrection:
        correction = ClassificationCorrection(**payload.model_dump())
        self._session.add(correction)
        self._session.flush()
        return correction

    def list_corrections_for_email(
        self,
        email_id: UUID,
    ) -> list[ClassificationCorrection]:
        statement = (
            select(ClassificationCorrection)
            .where(ClassificationCorrection.email_id == email_id)
            .order_by(ClassificationCorrection.created_at.asc())
        )
        return list(self._session.scalars(statement).all())
