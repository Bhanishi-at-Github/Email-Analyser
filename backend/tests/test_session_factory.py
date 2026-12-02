"""Regression tests for DB session factory initialization wiring."""

from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from app.db import session as db_session
from app.db.session import get_session_factory, init_engine
from app.main import app as fastapi_app
from app.routes import zoho_sync


def test_get_session_factory_initializes_after_import_binding() -> None:
    """
    Importing SessionLocal by name captures None permanently.

    get_session_factory must always return the live factory after init.
    """
    # Simulate the stale-import bug pattern, then ensure the accessor works.
    stale = db_session.SessionLocal
    assert stale is None or callable(stale)

    factory = get_session_factory()
    assert factory is not None
    assert callable(factory)
    assert db_session.SessionLocal is factory


def test_sync_service_uses_live_session_factory(monkeypatch) -> None:
    init_engine()
    captured: dict = {}

    class FakeZohoSyncService:
        def __init__(self, session_factory, settings=None):  # type: ignore[no-untyped-def]
            captured["session_factory"] = session_factory

    monkeypatch.setattr(zoho_sync, "ZohoSyncService", FakeZohoSyncService)
    monkeypatch.setattr(zoho_sync, "get_settings", lambda: MagicMock())

    service = zoho_sync._sync_service()
    assert isinstance(service, FakeZohoSyncService)
    assert captured["session_factory"] is get_session_factory()


def test_backfill_status_no_longer_500_on_missing_state(
    api_client: TestClient,
    organization,
    mailbox,
    org_headers: dict[str, str],
) -> None:
    response = api_client.get(
        f"/api/integrations/zoho/backfill/status?mailbox_id={mailbox.id}",
        headers=org_headers,
    )
    # Session wiring works; no sync state yet => 404, not 500 AssertionError.
    assert response.status_code == 404
    assert response.json()["detail"] == "Sync state not found"
