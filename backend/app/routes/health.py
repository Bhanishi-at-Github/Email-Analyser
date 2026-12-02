"""Health check endpoints."""

from fastapi import APIRouter

from app.ai.provider import check_ai_provider
from app.config import get_settings
from app.db.session import check_database_connection

router = APIRouter(tags=["health"])


@router.get("/health")
def health():
    get_settings.cache_clear()
    settings = get_settings()
    database_ok = False
    try:
        database_ok = check_database_connection()
    except Exception:
        database_ok = False

    ai = check_ai_provider(settings)
    # Remote probe failures degrade status; mock/local resolution stays ok when DB is up.
    ai_ok = bool(ai.get("ok"))
    if database_ok and ai_ok:
        status = "ok"
    elif database_ok:
        status = "degraded"
    else:
        status = "degraded"

    return {
        "status": status,
        "service": settings.app_name,
        "version": settings.app_version,
        "database": "up" if database_ok else "down",
        "ai": {
            "status": ai.get("status"),
            "configured_provider": ai.get("configured_provider"),
            "resolved_provider": ai.get("resolved_provider"),
            "model": ai.get("model"),
            # Never expose keys; detail is sanitized provider metadata only.
            "detail": ai.get("detail"),
        },
        "email_sending_enabled": settings.enable_email_sending,
    }


@router.get("/health/ai")
def health_ai():
    """Dedicated AI provider probe (no email content, no secrets)."""
    get_settings.cache_clear()
    settings = get_settings()
    ai = check_ai_provider(settings)
    return {
        "service": settings.app_name,
        "ai": ai,
    }
