"""MIME email parsing helpers. Treat all content as untrusted data."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.header import decode_header, make_header
from email.message import Message
from email.utils import getaddresses, parsedate_to_datetime
from typing import Any


@dataclass
class ParsedAttachment:
    filename: str
    content_type: str
    size: int | None = None
    content_id: str | None = None
    is_inline: bool = False


@dataclass
class ParsedEmail:
    internet_message_id: str | None
    in_reply_to: str | None
    references: list[str]
    references_header: str | None
    from_address: str
    from_name: str | None
    to_recipients: list[dict[str, Any]] = field(default_factory=list)
    cc_recipients: list[dict[str, Any]] = field(default_factory=list)
    subject: str = ""
    received_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    body_text: str = ""
    body_html: str | None = None
    body_preview: str | None = None
    has_attachments: bool = False
    attachments: list[ParsedAttachment] = field(default_factory=list)


_ANGLE_RE = re.compile(r"<([^>]+)>")


def decode_mime_header(value: str | None) -> str:
    if not value:
        return ""
    try:
        return str(make_header(decode_header(value)))
    except Exception:
        return value


def normalize_message_id(value: str | None) -> str | None:
    if not value:
        return None
    value = value.strip()
    match = _ANGLE_RE.search(value)
    if match:
        return f"<{match.group(1).strip()}>"
    if value:
        return value if value.startswith("<") else f"<{value}>"
    return None


def parse_message_id_list(value: str | None) -> list[str]:
    if not value:
        return []
    ids: list[str] = []
    for match in _ANGLE_RE.finditer(value):
        mid = normalize_message_id(match.group(0))
        if mid:
            ids.append(mid)
    if not ids and value.strip():
        # Fallback: whitespace-separated bare IDs
        for token in value.split():
            mid = normalize_message_id(token)
            if mid:
                ids.append(mid)
    return ids


def _addresses(header_value: str | None) -> list[dict[str, Any]]:
    if not header_value:
        return []
    decoded = decode_mime_header(header_value)
    results: list[dict[str, Any]] = []
    for name, addr in getaddresses([decoded]):
        if not addr:
            continue
        results.append(
            {
                "address": addr.lower(),
                "name": name or None,
            }
        )
    return results


def _parse_date(message: Message) -> datetime:
    raw = message.get("Date")
    if raw:
        try:
            dt = parsedate_to_datetime(raw)
            if dt.tzinfo is None:
                return dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc)
        except Exception:
            pass
    return datetime.now(timezone.utc)


def _walk_bodies_and_attachments(
    message: Message,
) -> tuple[str, str | None, list[ParsedAttachment]]:
    text_parts: list[str] = []
    html_parts: list[str] = []
    attachments: list[ParsedAttachment] = []

    if message.is_multipart():
        for part in message.walk():
            content_disposition = (part.get_content_disposition() or "").lower()
            content_type = part.get_content_type()
            filename = part.get_filename()
            if filename:
                filename = decode_mime_header(filename)

            if content_disposition == "attachment" or (
                filename and content_disposition != "inline"
            ):
                payload = part.get_payload(decode=True) or b""
                attachments.append(
                    ParsedAttachment(
                        filename=filename or "attachment",
                        content_type=content_type,
                        size=len(payload) if payload else None,
                        content_id=part.get("Content-ID"),
                        is_inline=False,
                    )
                )
                continue

            if content_disposition == "inline" and filename:
                payload = part.get_payload(decode=True) or b""
                attachments.append(
                    ParsedAttachment(
                        filename=filename,
                        content_type=content_type,
                        size=len(payload) if payload else None,
                        content_id=part.get("Content-ID"),
                        is_inline=True,
                    )
                )

            if content_type == "text/plain" and content_disposition != "attachment":
                text_parts.append(_decode_part(part))
            elif content_type == "text/html" and content_disposition != "attachment":
                html_parts.append(_decode_part(part))
    else:
        content_type = message.get_content_type()
        if content_type == "text/html":
            html_parts.append(_decode_part(message))
        else:
            text_parts.append(_decode_part(message))

    body_text = "\n".join(part for part in text_parts if part).strip()
    body_html = "\n".join(part for part in html_parts if part).strip() or None
    if not body_text and body_html:
        body_text = re.sub(r"<[^>]+>", " ", body_html)
        body_text = re.sub(r"\s+", " ", body_text).strip()
    return body_text, body_html, attachments


def _decode_part(part: Message) -> str:
    try:
        payload = part.get_payload(decode=True)
        if payload is None:
            raw = part.get_payload()
            return raw if isinstance(raw, str) else ""
        charset = part.get_content_charset() or "utf-8"
        return payload.decode(charset, errors="replace")
    except Exception:
        return ""


def parse_email_message(message: Message) -> ParsedEmail:
    from_list = _addresses(message.get("From"))
    from_address = from_list[0]["address"] if from_list else "unknown@unknown"
    from_name = from_list[0]["name"] if from_list else None

    references_header = message.get("References")
    references = parse_message_id_list(references_header)
    body_text, body_html, attachments = _walk_bodies_and_attachments(message)
    preview = body_text[:512] if body_text else None

    return ParsedEmail(
        internet_message_id=normalize_message_id(message.get("Message-ID")),
        in_reply_to=normalize_message_id(message.get("In-Reply-To")),
        references=references,
        references_header=references_header,
        from_address=from_address,
        from_name=from_name,
        to_recipients=_addresses(message.get("To")),
        cc_recipients=_addresses(message.get("Cc")),
        subject=decode_mime_header(message.get("Subject"))[:998],
        received_at=_parse_date(message),
        body_text=body_text,
        body_html=body_html,
        body_preview=preview,
        has_attachments=bool(attachments),
        attachments=attachments,
    )


def conversation_root_id(parsed: ParsedEmail) -> str:
    """Prefer References root, then In-Reply-To, then own Message-ID."""
    if parsed.references:
        return parsed.references[0]
    if parsed.in_reply_to:
        return parsed.in_reply_to
    if parsed.internet_message_id:
        return parsed.internet_message_id
    # Last resort stable-ish synthetic key from subject+from+date
    stamp = parsed.received_at.isoformat()
    return f"synthetic:{parsed.from_address}:{parsed.subject}:{stamp}"
