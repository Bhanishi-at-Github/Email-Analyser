"""Domain services coordinating repositories."""

from app.services.classification import ClassificationService
from app.services.email_ingestion import EmailIngestionService

__all__ = [
    "ClassificationService",
    "EmailIngestionService",
]
