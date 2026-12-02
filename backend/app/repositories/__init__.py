"""Data-access repositories."""

from app.repositories.classification import ClassificationRepository
from app.repositories.client import ClientRepository
from app.repositories.email import EmailRepository
from app.repositories.mailbox import MailboxRepository
from app.repositories.organization import OrganizationRepository
from app.repositories.project import ProjectRepository
from app.repositories.user import UserRepository

__all__ = [
    "ClassificationRepository",
    "ClientRepository",
    "EmailRepository",
    "MailboxRepository",
    "OrganizationRepository",
    "ProjectRepository",
    "UserRepository",
]
