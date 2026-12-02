"""Pydantic v2 schemas for API and service boundaries."""

from app.schemas.classification import (
    ClassificationCorrectionCreate,
    ClassificationCreate,
    ClassificationRead,
)
from app.schemas.email import EmailCreate, EmailRead, IngestEmailResult

__all__ = [
    "ClassificationCorrectionCreate",
    "ClassificationCreate",
    "ClassificationRead",
    "EmailCreate",
    "EmailRead",
    "IngestEmailResult",
]
