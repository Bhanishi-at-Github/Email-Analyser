from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app as fastapi_app

client = TestClient(fastapi_app)


def test_health(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "mock")
    get_settings.cache_clear()
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["service"] == "ai-email-intelligence"
    assert body["status"] in {"ok", "degraded"}
    assert body["email_sending_enabled"] is False
    assert "version" in body
    assert "ai" in body
    assert body["ai"]["configured_provider"]
    assert "api_key" not in str(body).lower()
    get_settings.cache_clear()


def test_health_ai(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "mock")
    get_settings.cache_clear()
    response = client.get("/health/ai")
    assert response.status_code == 200
    body = response.json()
    assert "ai" in body
    assert body["ai"]["ok"] is True
    assert body["ai"]["resolved_provider"] == "mock"
    assert "gsk_" not in str(body).lower()
    get_settings.cache_clear()


def test_root_disables_email_sending():
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["email_sending_enabled"] is False
