"""FastAPI application entrypoint."""

from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.db.session import init_engine
from app.routes.ai import router as ai_router
from app.routes.clients import router as clients_router
from app.routes.emails import router as emails_router
from app.routes.health import router as health_router
from app.routes.inbox import router as inbox_router
from app.routes.mailboxes import router as mailboxes_router
from app.routes.organizations import router as organizations_router
from app.routes.projects import router as projects_router
from app.routes.users import router as users_router
from app.routes.zoho_sync import router as zoho_sync_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Reload env-backed settings on each process start (e.g. after .env edits).
    get_settings.cache_clear()
    init_engine()
    yield


settings = get_settings()

app = FastAPI(
    title="AI Email Intelligence API",
    version=settings.app_version,
    description=(
        "Prototype API for email ingestion and classification. "
        "Email sending is intentionally not implemented."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router)
prefix = settings.api_v1_prefix
app.include_router(organizations_router, prefix=prefix)
app.include_router(users_router, prefix=prefix)
app.include_router(clients_router, prefix=prefix)
app.include_router(projects_router, prefix=prefix)
app.include_router(mailboxes_router, prefix=prefix)
app.include_router(emails_router, prefix=prefix)

# Phase 2 public/integration routes under /api
app.include_router(zoho_sync_router, prefix="/api")
app.include_router(inbox_router, prefix="/api")
# Phase 3 AI intelligence routes under /api
app.include_router(ai_router, prefix="/api")


@app.get("/")
def root():
    return {
        "service": settings.app_name,
        "version": settings.app_version,
        "email_sending_enabled": settings.enable_email_sending,
    }
