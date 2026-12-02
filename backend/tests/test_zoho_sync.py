"""Mocked IMAP tests for backfill, incremental sync, dedup, and threading."""

from __future__ import annotations

from datetime import date
from email.message import EmailMessage
from uuid import UUID

import pytest
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import Settings
from app.db.base import Base
import app.models  # noqa: F401
from app.integrations.zoho.email_parser import parse_email_message
from app.integrations.zoho.imap_client import FolderStatus, RawImapMessage
from app.models.email import Email
from app.models.enums import MailboxType, SyncStatus, UserRole
from app.models.mailbox import Mailbox
from app.models.organization import Organization
from app.models.user import User
from app.services.imap_ingestion import ImapIngestionService
from app.services.zoho_sync import ZohoSyncService


class FakeImapClient:
    def __init__(
        self,
        *,
        uid_validity: int = 1000,
        uid_next: int = 100,
        since_uids: list[int] | None = None,
        messages: dict[int, EmailMessage] | None = None,
    ) -> None:
        self.uid_validity = uid_validity
        self.uid_next = uid_next
        self.since_uids = since_uids or []
        self.messages = messages or {}
        self.selected_readonly = False
        self.closed = False
        self.fetch_calls: list[list[int]] = []

    def connect(self) -> None:
        return None

    def close(self) -> None:
        self.closed = True

    def select_readonly(self, folder: str) -> FolderStatus:
        self.selected_readonly = True
        return FolderStatus(
            folder_name=folder,
            uid_validity=self.uid_validity,
            uid_next=self.uid_next,
            exists=len(self.messages),
        )

    def uid_search_since(self, since: date) -> list[int]:
        assert since == date(2026, 9, 1)
        return list(self.since_uids)

    def uid_search_all(self) -> list[int]:
        return sorted(self.messages)

    def uid_search_uid_range(self, minimum_uid: int) -> list[int]:
        return [uid for uid in sorted(self.messages) if uid >= minimum_uid]

    def uid_fetch_peek(self, uids: list[int]) -> list[RawImapMessage]:
        self.fetch_calls.append(list(uids))
        results: list[RawImapMessage] = []
        for uid in uids:
            msg = self.messages[uid]
            raw = msg.as_bytes()
            results.append(RawImapMessage(uid=uid, raw_bytes=raw, message=msg))
        return results


def _msg(
    *,
    message_id: str,
    subject: str,
    from_addr: str = "client@example.com",
    in_reply_to: str | None = None,
    references: str | None = None,
    body: str = "hello",
) -> EmailMessage:
    message = EmailMessage()
    message["From"] = from_addr
    message["To"] = "bhanishi.sharma@certaintyinfotech.com"
    message["Subject"] = subject
    message["Message-ID"] = message_id
    message["Date"] = "Mon, 01 Sep 2026 10:00:00 +0000"
    if in_reply_to:
        message["In-Reply-To"] = in_reply_to
    if references:
        message["References"] = references
    message.set_content(body)
    return message


@pytest.fixture()
def sync_engine():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        future=True,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _fk(dbapi_connection, _):  # type: ignore[no-untyped-def]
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
def session_factory(sync_engine) -> sessionmaker[Session]:
    return sessionmaker(
        bind=sync_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )


@pytest.fixture()
def seeded(session_factory: sessionmaker[Session]) -> tuple[UUID, UUID]:
    with session_factory() as session:
        org = Organization(name="Certainty Infotech")
        session.add(org)
        session.flush()
        user = User(
            organization_id=org.id,
            auth_subject_id="local-1",
            email="bhanishi.sharma@certaintyinfotech.com",
            display_name="Bhanishi",
            role=UserRole.ADMIN,
        )
        mailbox = Mailbox(
            organization_id=org.id,
            mailbox_address="bhanishi.sharma@certaintyinfotech.com",
            display_name="Inbox",
            mailbox_type=MailboxType.USER,
        )
        session.add_all([user, mailbox])
        session.commit()
        return org.id, mailbox.id


@pytest.fixture()
def settings() -> Settings:
    return Settings(
        imap_host="imappro.zoho.in",
        imap_port=993,
        imap_username="user@example.com",
        imap_password="secret",
        imap_folder="INBOX",
        imap_backfill_start_date=date(2026, 9, 1),
        imap_backfill_batch_size=2,
        imap_sync_batch_size=2,
    )


def test_parser_multipart_and_headers() -> None:
    message = EmailMessage()
    message["From"] = "Alice <alice@example.com>"
    message["To"] = "Bob <bob@example.com>"
    message["Cc"] = "Carol <carol@example.com>"
    message["Subject"] = "=?utf-8?q?Hello_World?="
    message["Message-ID"] = "<root@example.com>"
    message["In-Reply-To"] = "<parent@example.com>"
    message["References"] = "<root@example.com> <parent@example.com>"
    message["Date"] = "Tue, 02 Sep 2026 12:00:00 +0000"
    message.set_content("plain body")
    message.add_alternative("<p>html body</p>", subtype="html")
    message.add_attachment(
        b"file-bytes",
        maintype="application",
        subtype="pdf",
        filename="a.pdf",
    )

    parsed = parse_email_message(message)
    assert parsed.from_address == "alice@example.com"
    assert parsed.from_name == "Alice"
    assert parsed.to_recipients[0]["address"] == "bob@example.com"
    assert parsed.cc_recipients[0]["address"] == "carol@example.com"
    assert "Hello" in parsed.subject
    assert parsed.internet_message_id == "<root@example.com>"
    assert parsed.in_reply_to == "<parent@example.com>"
    assert parsed.references == ["<root@example.com>", "<parent@example.com>"]
    assert "plain body" in parsed.body_text
    assert parsed.body_html is not None
    assert parsed.has_attachments is True
    assert parsed.attachments[0].filename == "a.pdf"


def test_backfill_respects_uidnext_boundary_and_batches(
    session_factory: sessionmaker[Session],
    seeded: tuple[UUID, UUID],
    settings: Settings,
) -> None:
    organization_id, mailbox_id = seeded
    messages = {
        1: _msg(message_id="<1@ex>", subject="one"),
        2: _msg(message_id="<2@ex>", subject="two"),
        3: _msg(message_id="<3@ex>", subject="three"),
        4: _msg(message_id="<4@ex>", subject="four"),
        5: _msg(message_id="<5@ex>", subject="five"),
        6: _msg(message_id="<6@ex>", subject="new-during-backfill"),
    }
    fake = FakeImapClient(
        uid_validity=42,
        uid_next=6,
        since_uids=[1, 2, 3, 4, 5, 6],
        messages=messages,
    )
    service = ZohoSyncService(
        session_factory,
        settings=settings,
        imap_client_factory=lambda: fake,
    )

    first = service.run_backfill(
        organization_id=organization_id,
        mailbox_id=mailbox_id,
        max_batches=1,
    )
    assert first.backfill_completed is False
    assert first.imported == 2
    assert fake.selected_readonly is True
    assert fake.fetch_calls[0] == [1, 2]

    second = service.run_backfill(
        organization_id=organization_id,
        mailbox_id=mailbox_id,
        max_batches=10,
    )
    assert second.backfill_completed is True
    assert second.imported == 3
    assert all(uid < 6 for uid in second.processed_uids)

    with session_factory() as session:
        count = session.scalar(
            select(func.count()).select_from(Email).where(Email.mailbox_id == mailbox_id)
        )
        uids = set(
            session.scalars(
                select(Email.external_uid).where(Email.mailbox_id == mailbox_id)
            ).all()
        )
    assert count == 5
    assert uids == {1, 2, 3, 4, 5}


def test_incremental_after_backfill_and_duplicate_prevention(
    session_factory: sessionmaker[Session],
    seeded: tuple[UUID, UUID],
    settings: Settings,
) -> None:
    organization_id, mailbox_id = seeded
    messages = {
        1: _msg(message_id="<1@ex>", subject="one"),
        2: _msg(message_id="<2@ex>", subject="two"),
    }
    fake = FakeImapClient(
        uid_validity=7,
        uid_next=3,
        since_uids=[1, 2],
        messages=messages,
    )
    service = ZohoSyncService(
        session_factory,
        settings=settings,
        imap_client_factory=lambda: fake,
    )
    service.run_backfill(organization_id=organization_id, mailbox_id=mailbox_id)

    fake.messages[3] = _msg(message_id="<3@ex>", subject="three")
    fake.messages[4] = _msg(message_id="<4@ex>", subject="four")
    fake.uid_next = 5

    sync = service.run_incremental_sync(
        organization_id=organization_id,
        mailbox_id=mailbox_id,
    )
    assert sync.imported == 2
    assert sync.processed_uids == [3, 4]

    sync2 = service.run_incremental_sync(
        organization_id=organization_id,
        mailbox_id=mailbox_id,
    )
    assert sync2.imported == 0

    with session_factory() as session:
        count = session.scalar(
            select(func.count()).select_from(Email).where(Email.mailbox_id == mailbox_id)
        )
    assert count == 4


def test_uidvalidity_change_blocks_sync(
    session_factory: sessionmaker[Session],
    seeded: tuple[UUID, UUID],
    settings: Settings,
) -> None:
    organization_id, mailbox_id = seeded
    fake = FakeImapClient(
        uid_validity=1,
        uid_next=2,
        since_uids=[1],
        messages={1: _msg(message_id="<1@ex>", subject="one")},
    )
    service = ZohoSyncService(
        session_factory,
        settings=settings,
        imap_client_factory=lambda: fake,
    )
    service.run_backfill(organization_id=organization_id, mailbox_id=mailbox_id)
    fake.uid_validity = 999
    fake.messages[2] = _msg(message_id="<2@ex>", subject="two")
    with pytest.raises(RuntimeError, match="UIDVALIDITY"):
        service.run_incremental_sync(
            organization_id=organization_id,
            mailbox_id=mailbox_id,
        )
    with session_factory() as session:
        state = service.get_status(session, mailbox_id=mailbox_id)
        assert state is not None
        assert state.sync_status == SyncStatus.NEEDS_RESET


def test_conversation_threading_by_references(
    session_factory: sessionmaker[Session],
    seeded: tuple[UUID, UUID],
) -> None:
    organization_id, mailbox_id = seeded
    with session_factory() as session:
        ingestion = ImapIngestionService(session)
        root = parse_email_message(_msg(message_id="<root@ex>", subject="Root"))
        reply = parse_email_message(
            _msg(
                message_id="<reply@ex>",
                subject="Re: Root",
                in_reply_to="<root@ex>",
                references="<root@ex>",
            )
        )
        e1, _ = ingestion.persist_parsed_message(
            organization_id=organization_id,
            mailbox_id=mailbox_id,
            folder_name="INBOX",
            uid_validity=1,
            external_uid=1,
            parsed=root,
        )
        e2, _ = ingestion.persist_parsed_message(
            organization_id=organization_id,
            mailbox_id=mailbox_id,
            folder_name="INBOX",
            uid_validity=1,
            external_uid=2,
            parsed=reply,
        )
        session.commit()
        assert e1.conversation_id == e2.conversation_id


def test_partial_failure_does_not_advance_checkpoint(
    session_factory: sessionmaker[Session],
    seeded: tuple[UUID, UUID],
    settings: Settings,
) -> None:
    organization_id, mailbox_id = seeded

    class FlakyClient(FakeImapClient):
        def uid_fetch_peek(self, uids: list[int]):
            if 2 in uids:
                raise RuntimeError("transient IMAP failure")
            return super().uid_fetch_peek(uids)

    messages = {
        1: _msg(message_id="<1@ex>", subject="one"),
        2: _msg(message_id="<2@ex>", subject="two"),
    }
    fake = FlakyClient(
        uid_validity=5,
        uid_next=3,
        since_uids=[1, 2],
        messages=messages,
    )
    service = ZohoSyncService(
        session_factory,
        settings=settings,
        imap_client_factory=lambda: fake,
    )
    with pytest.raises(RuntimeError, match="transient IMAP failure"):
        service.run_backfill(organization_id=organization_id, mailbox_id=mailbox_id)

    with session_factory() as session:
        state = service.get_status(session, mailbox_id=mailbox_id)
        assert state is not None
        assert state.sync_status == SyncStatus.FAILED
        assert state.last_backfill_uid is None
