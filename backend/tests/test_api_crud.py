"""API tests for CRUD and mock ingestion with organization isolation."""

from datetime import datetime, timezone

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.mailbox import Mailbox
from app.models.organization import Organization


def test_organization_crud(api_client: TestClient) -> None:
    created = api_client.post("/api/v1/organizations", json={"name": "Acme Pilot"})
    assert created.status_code == 201
    org_id = created.json()["id"]

    listed = api_client.get("/api/v1/organizations")
    assert listed.status_code == 200
    assert any(item["id"] == org_id for item in listed.json())

    fetched = api_client.get(f"/api/v1/organizations/{org_id}")
    assert fetched.status_code == 200
    assert fetched.json()["name"] == "Acme Pilot"


def test_user_client_project_crud(
    api_client: TestClient,
    organization: Organization,
    org_headers: dict[str, str],
) -> None:
    user = api_client.post(
        "/api/v1/users",
        headers=org_headers,
        json={
            "auth_subject_id": "auth-1",
            "email": "lead@certaintyinfotech.com",
            "display_name": "Lead User",
            "role": "lead",
        },
    )
    assert user.status_code == 201

    client = api_client.post(
        "/api/v1/clients",
        headers=org_headers,
        json={"name": "Northwind", "primary_email": "ops@northwind.example"},
    )
    assert client.status_code == 201
    client_id = client.json()["id"]

    project = api_client.post(
        "/api/v1/projects",
        headers=org_headers,
        json={"name": "Portal Upgrade", "client_id": client_id, "code": "PU-1"},
    )
    assert project.status_code == 201
    assert project.json()["client_id"] == client_id

    # Cross-org isolation: missing/invalid org header
    missing = api_client.get("/api/v1/clients")
    assert missing.status_code == 400


def test_mock_email_ingestion_idempotent(
    api_client: TestClient,
    organization: Organization,
    mailbox: Mailbox,
    org_headers: dict[str, str],
    db_session: Session,
) -> None:
    payload = {
        "mailbox_id": str(mailbox.id),
        "external_message_id": "synthetic-ext-1",
        "graph_message_id": "synthetic-graph-1",
        "from_address": "client@example.com",
        "from_name": "Client",
        "to_recipients": [{"address": "bhanishi.sharma@certaintyinfotech.com"}],
        "subject": "Need estimate",
        "received_at": datetime(2025, 11, 28, 10, 0, tzinfo=timezone.utc).isoformat(),
        "body_text": "Can you estimate the portal work?",
        "external_conversation_id": "conv-synthetic-1",
    }

    first = api_client.post(
        "/api/v1/emails/ingest/mock",
        headers=org_headers,
        json=payload,
    )
    assert first.status_code == 201
    assert first.json()["created"] is True
    email_id = first.json()["email"]["id"]

    second = api_client.post(
        "/api/v1/emails/ingest/mock",
        headers=org_headers,
        json=payload,
    )
    assert second.status_code == 200
    assert second.json()["created"] is False
    assert second.json()["email"]["id"] == email_id

    listed = api_client.get("/api/v1/emails", headers=org_headers)
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    detail = api_client.get(f"/api/v1/emails/{email_id}", headers=org_headers)
    assert detail.status_code == 200
    assert detail.json()["external_message_id"] == "synthetic-ext-1"
    assert detail.json()["graph_message_id"] == "synthetic-graph-1"
