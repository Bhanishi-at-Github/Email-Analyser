"""Shared pytest fixtures using an in-memory SQLite database."""

from collections.abc import Generator
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.main import app as fastapi_app
import app.models  # noqa: F401
from app.models.enums import MailboxType, UserRole
from app.models.mailbox import Mailbox
from app.models.organization import Organization
from app.models.user import User


@pytest.fixture()
def engine():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        future=True,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):  # type: ignore[no-untyped-def]
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    try:
        yield engine
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def db_session(engine) -> Generator[Session, None, None]:
    connection = engine.connect()
    transaction = connection.begin()
    SessionLocal = sessionmaker(
        bind=connection,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
        if transaction.is_active:
            transaction.rollback()
        connection.close()


@pytest.fixture()
def organization(db_session: Session) -> Organization:
    org = Organization(name="Certainty Infotech")
    db_session.add(org)
    db_session.flush()
    return org


@pytest.fixture()
def user(db_session: Session, organization: Organization) -> User:
    member = User(
        organization_id=organization.id,
        auth_subject_id=f"local-{uuid4()}",
        email="bhanishi.sharma@certaintyinfotech.com",
        display_name="Bhanishi Sharma",
        role=UserRole.LEAD,
        is_active=True,
    )
    db_session.add(member)
    db_session.flush()
    return member


@pytest.fixture()
def mailbox(db_session: Session, organization: Organization) -> Mailbox:
    box = Mailbox(
        organization_id=organization.id,
        mailbox_address="bhanishi.sharma@certaintyinfotech.com",
        display_name="Company Inbox",
        mailbox_type=MailboxType.USER,
        is_active=True,
    )
    db_session.add(box)
    db_session.flush()
    return box


@pytest.fixture()
def utc_now() -> datetime:
    return datetime(2025, 11, 28, 12, 0, 0, tzinfo=timezone.utc)


@pytest.fixture()
def api_client(db_session: Session) -> Generator[TestClient, None, None]:
    def _override_get_db() -> Generator[Session, None, None]:
        try:
            yield db_session
        finally:
            pass

    fastapi_app.dependency_overrides[get_db] = _override_get_db
    with TestClient(fastapi_app) as client:
        yield client
    fastapi_app.dependency_overrides.clear()


@pytest.fixture()
def org_headers(organization: Organization) -> dict[str, str]:
    return {"X-Organization-Id": str(organization.id)}
