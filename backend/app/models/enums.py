"""Shared enum types for persistence and API validation."""

import enum


class UserRole(str, enum.Enum):
    ADMIN = "admin"
    LEAD = "lead"
    MEMBER = "member"


class MailboxType(str, enum.Enum):
    SHARED = "shared"
    USER = "user"


class IngestionStatus(str, enum.Enum):
    RECEIVED = "received"
    PROCESSING = "processing"
    PROCESSED = "processed"
    FAILED = "failed"


class EmailCategory(str, enum.Enum):
    ESCALATION = "escalation"
    REQUIREMENT = "requirement"
    BUG_REPORT = "bug_report"
    ESTIMATION = "estimation"
    GENERAL_COMMUNICATION = "general_communication"


class Priority(str, enum.Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class Sentiment(str, enum.Enum):
    NEGATIVE = "negative"
    NEUTRAL = "neutral"
    POSITIVE = "positive"
    FRUSTRATED = "frustrated"


class ConversationStatus(str, enum.Enum):
    OPEN = "open"
    WAITING_ON_CLIENT = "waiting_on_client"
    WAITING_ON_INTERNAL = "waiting_on_internal"
    RESOLVED = "resolved"
    STALLED = "stalled"


class AiJobType(str, enum.Enum):
    EMAIL_CLASSIFY = "email_classify"
    THREAD_INTELLIGENCE = "thread_intelligence"
    BATCH = "batch"


class AiJobStatus(str, enum.Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class ActionItemStatus(str, enum.Enum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class ActionItemOrigin(str, enum.Enum):
    """Whether the action was explicitly requested in the email or inferred by AI."""

    EXPLICIT_REQUEST = "explicit_request"
    AI_SUGGESTION = "ai_suggestion"


class RecipientType(str, enum.Enum):
    TO = "to"
    CC = "cc"
    BCC = "bcc"


class ProjectStatus(str, enum.Enum):
    ACTIVE = "active"
    ON_HOLD = "on_hold"
    COMPLETED = "completed"
    ARCHIVED = "archived"


class ProjectMemberRole(str, enum.Enum):
    OWNER = "owner"
    LEAD = "lead"
    MEMBER = "member"
    VIEWER = "viewer"


class TaskStatus(str, enum.Enum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    BLOCKED = "blocked"
    DONE = "done"
    CANCELLED = "cancelled"


class ReminderStatus(str, enum.Enum):
    PENDING = "pending"
    SENT = "sent"
    CANCELLED = "cancelled"
    FAILED = "failed"


class NotificationType(str, enum.Enum):
    EMAIL_INGESTED = "email_ingested"
    CLASSIFICATION_READY = "classification_ready"
    REVIEW_REQUIRED = "review_required"
    TASK_ASSIGNED = "task_assigned"
    REMINDER = "reminder"
    SYSTEM = "system"


class SyncMode(str, enum.Enum):
    BACKFILL = "backfill"
    INCREMENTAL = "incremental"
    IDLE = "idle"


class SyncStatus(str, enum.Enum):
    IDLE = "idle"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    NEEDS_RESET = "needs_reset"


def sa_enum(enum_cls: type[enum.Enum], name: str, length: int = 64):
    """Portable string-backed SQLAlchemy Enum column type."""
    from sqlalchemy import Enum

    return Enum(
        enum_cls,
        name=name,
        values_callable=lambda x: [e.value for e in x],
        native_enum=False,
        length=length,
    )
