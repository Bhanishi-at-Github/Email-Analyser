"""Read-only Zoho IMAP client. Never marks messages as seen or modifies mailbox state."""

from __future__ import annotations

import imaplib
import logging
import ssl
from dataclasses import dataclass
from datetime import date
from email import message_from_bytes
from email.message import Message
from typing import Protocol

from app.config import Settings, get_settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class FolderStatus:
    folder_name: str
    uid_validity: int
    uid_next: int
    exists: int


@dataclass(frozen=True)
class RawImapMessage:
    uid: int
    raw_bytes: bytes
    message: Message


class ImapClientProtocol(Protocol):
    def connect(self) -> None: ...
    def close(self) -> None: ...
    def select_readonly(self, folder: str) -> FolderStatus: ...
    def uid_search_since(self, since: date) -> list[int]: ...
    def uid_search_all(self) -> list[int]: ...
    def uid_fetch_peek(self, uids: list[int]) -> list[RawImapMessage]: ...


class ZohoImapClient:
    """Synchronous IMAP client using UID commands and BODY.PEEK[]."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._client: imaplib.IMAP4 | imaplib.IMAP4_SSL | None = None

    def connect(self) -> None:
        host = self._settings.imap_host
        port = self._settings.imap_port
        username = self._settings.imap_username
        password = self._settings.imap_password
        if not host or not username or not password:
            raise RuntimeError("IMAP host/username/password are not configured")

        logger.info(
            "Connecting to IMAP host=%s port=%s ssl=%s user=%s",
            host,
            port,
            self._settings.imap_use_ssl,
            username,
        )
        if self._settings.imap_use_ssl:
            context = ssl.create_default_context()
            self._client = imaplib.IMAP4_SSL(host, port, ssl_context=context)
        else:
            self._client = imaplib.IMAP4(host, port)

        typ, _ = self._client.login(username, password)
        if typ != "OK":
            raise RuntimeError("IMAP login failed")

    def close(self) -> None:
        if self._client is None:
            return
        try:
            self._client.close()
        except Exception:
            pass
        try:
            self._client.logout()
        except Exception:
            pass
        self._client = None

    def __enter__(self) -> ZohoImapClient:
        self.connect()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:  # type: ignore[no-untyped-def]
        self.close()

    def _require_client(self) -> imaplib.IMAP4 | imaplib.IMAP4_SSL:
        if self._client is None:
            raise RuntimeError("IMAP client is not connected")
        return self._client

    def select_readonly(self, folder: str) -> FolderStatus:
        client = self._require_client()
        typ, data = client.select(folder, readonly=True)
        if typ != "OK":
            raise RuntimeError(f"Failed to select folder {folder!r}")

        exists = int(data[0]) if data and data[0] else 0
        uid_validity = self._status_int(folder, "UIDVALIDITY")
        uid_next = self._status_int(folder, "UIDNEXT")
        logger.info(
            "Selected folder=%s readonly exists=%s uidvalidity=%s uidnext=%s",
            folder,
            exists,
            uid_validity,
            uid_next,
        )
        return FolderStatus(
            folder_name=folder,
            uid_validity=uid_validity,
            uid_next=uid_next,
            exists=exists,
        )

    def _status_int(self, folder: str, item: str) -> int:
        client = self._require_client()
        typ, data = client.status(folder, f"({item})")
        if typ != "OK" or not data or not data[0]:
            raise RuntimeError(f"IMAP STATUS {item} failed for {folder}")
        payload = data[0].decode(errors="replace")
        # e.g. 'INBOX (UIDVALIDITY 123456)'
        marker = f"{item} "
        start = payload.find(marker)
        if start < 0:
            raise RuntimeError(f"IMAP STATUS response missing {item}: {payload}")
        rest = payload[start + len(marker) :]
        value = ""
        for ch in rest:
            if ch.isdigit():
                value += ch
            elif value:
                break
        if not value:
            raise RuntimeError(f"Could not parse {item} from {payload}")
        return int(value)

    def uid_search_since(self, since: date) -> list[int]:
        client = self._require_client()
        # IMAP date format: 01-Sep-2026
        criterion = since.strftime("%d-%b-%Y")
        typ, data = client.uid("SEARCH", None, f"(SINCE {criterion})")
        if typ != "OK":
            raise RuntimeError(f"UID SEARCH SINCE {criterion} failed")
        return self._parse_uid_list(data)

    def uid_search_all(self) -> list[int]:
        client = self._require_client()
        typ, data = client.uid("SEARCH", None, "ALL")
        if typ != "OK":
            raise RuntimeError("UID SEARCH ALL failed")
        return self._parse_uid_list(data)

    def uid_search_uid_range(self, minimum_uid: int) -> list[int]:
        """Return UIDs >= minimum_uid."""
        client = self._require_client()
        typ, data = client.uid("SEARCH", None, f"(UID {minimum_uid}:*)")
        if typ != "OK":
            raise RuntimeError(f"UID SEARCH UID {minimum_uid}:* failed")
        uids = self._parse_uid_list(data)
        return [uid for uid in uids if uid >= minimum_uid]

    @staticmethod
    def _parse_uid_list(data: list[bytes | None] | None) -> list[int]:
        if not data or data[0] is None or data[0] == b"":
            return []
        return [int(part) for part in data[0].split() if part.isdigit() or part]

    def uid_fetch_peek(self, uids: list[int]) -> list[RawImapMessage]:
        if not uids:
            return []
        client = self._require_client()
        uid_set = ",".join(str(uid) for uid in uids)
        # BODY.PEEK[] avoids setting \Seen
        typ, data = client.uid("FETCH", uid_set, "(BODY.PEEK[])")
        if typ != "OK":
            raise RuntimeError("UID FETCH BODY.PEEK[] failed")

        results: list[RawImapMessage] = []
        if not data:
            return results

        index = 0
        while index < len(data):
            item = data[index]
            if item is None or item == b")":
                index += 1
                continue
            if isinstance(item, tuple) and len(item) >= 2:
                meta = item[0]
                raw = item[1]
                if isinstance(meta, bytes) and isinstance(raw, bytes):
                    uid = self._extract_uid(meta)
                    if uid is not None:
                        results.append(
                            RawImapMessage(
                                uid=uid,
                                raw_bytes=raw,
                                message=message_from_bytes(raw),
                            )
                        )
            index += 1

        # Preserve requested order
        by_uid = {msg.uid: msg for msg in results}
        ordered = [by_uid[uid] for uid in uids if uid in by_uid]
        logger.info("Fetched %s/%s messages via BODY.PEEK[]", len(ordered), len(uids))
        return ordered

    @staticmethod
    def _extract_uid(meta: bytes) -> int | None:
        text = meta.decode(errors="replace")
        marker = "UID "
        pos = text.find(marker)
        if pos < 0:
            return None
        rest = text[pos + len(marker) :]
        digits = ""
        for ch in rest:
            if ch.isdigit():
                digits += ch
            elif digits:
                break
        return int(digits) if digits else None
