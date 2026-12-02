"""Task records derived from emails or created manually (no auto-send / auto-assign)."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.db.base import Base
from app.models.enums import Priority, TaskStatus, sa_enum
from app.models.mixins import TimestampMixin, UpdatedAtMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.client import Client
    from app.models.email import Email
    from app.models.organization import Organization
    from app.models.project import Project
    from app.models.reminder import Reminder
    from app.models.task_history import TaskHistory
    from app.models.user import User


class Task(UUIDPrimaryKeyMixin, TimestampMixin, UpdatedAtMixin, Base):
    __tablename__ = "tasks"

    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    email_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("emails.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    project_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("projects.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    client_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("clients.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    assignee_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[TaskStatus] = mapped_column(
        sa_enum(TaskStatus, "task_status", 32),
        nullable=False,
        default=TaskStatus.OPEN,
    )
    priority: Mapped[Priority] = mapped_column(
        sa_enum(Priority, "task_priority", 32),
        nullable=False,
        default=Priority.MEDIUM,
    )
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    organization: Mapped[Organization] = relationship()
    email: Mapped[Email | None] = relationship(back_populates="tasks")
    project: Mapped[Project | None] = relationship(back_populates="tasks")
    client: Mapped[Client | None] = relationship(back_populates="tasks")
    assignee: Mapped[User | None] = relationship()
    history: Mapped[list[TaskHistory]] = relationship(
        back_populates="task",
        cascade="all, delete-orphan",
    )
    reminders: Mapped[list[Reminder]] = relationship(back_populates="task")
