"""ORM models. Importing this package registers all tables on Base.metadata."""

from app.models.ai_action_item import AiActionItem
from app.models.ai_processing_job import AiBatchRun, AiProcessingJob
from app.models.audit_log import AuditLog
from app.models.classification_correction import ClassificationCorrection
from app.models.client import Client
from app.models.email import Email
from app.models.email_classification import EmailClassification
from app.models.email_conversation import EmailConversation
from app.models.email_recipient import EmailRecipient
from app.models.enums import (
    ActionItemOrigin,
    ActionItemStatus,
    AiJobStatus,
    AiJobType,
    ConversationStatus,
    EmailCategory,
    IngestionStatus,
    MailboxType,
    NotificationType,
    Priority,
    ProjectMemberRole,
    ProjectStatus,
    RecipientType,
    ReminderStatus,
    Sentiment,
    SyncMode,
    SyncStatus,
    TaskStatus,
    UserRole,
)
from app.models.mailbox import Mailbox
from app.models.mailbox_sync_state import MailboxSyncState
from app.models.notification import Notification
from app.models.organization import Organization
from app.models.project import Project
from app.models.project_member import ProjectMember
from app.models.reminder import Reminder
from app.models.task import Task
from app.models.task_history import TaskHistory
from app.models.thread_intelligence import ThreadIntelligence
from app.models.user import User

__all__ = [
    "ActionItemOrigin",
    "ActionItemStatus",
    "AiActionItem",
    "AiBatchRun",
    "AiJobStatus",
    "AiJobType",
    "AiProcessingJob",
    "AuditLog",
    "ClassificationCorrection",
    "Client",
    "ConversationStatus",
    "Email",
    "EmailCategory",
    "EmailClassification",
    "EmailConversation",
    "EmailRecipient",
    "IngestionStatus",
    "Mailbox",
    "MailboxSyncState",
    "MailboxType",
    "Notification",
    "NotificationType",
    "Organization",
    "Priority",
    "Project",
    "ProjectMember",
    "ProjectMemberRole",
    "ProjectStatus",
    "RecipientType",
    "Reminder",
    "ReminderStatus",
    "Sentiment",
    "SyncMode",
    "SyncStatus",
    "Task",
    "TaskHistory",
    "TaskStatus",
    "ThreadIntelligence",
    "User",
    "UserRole",
]
