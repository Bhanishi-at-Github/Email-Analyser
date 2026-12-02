"""Database engine and session lifecycle management."""

from collections.abc import Generator
from typing import Optional

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings

_engine: Optional[Engine] = None
SessionLocal: sessionmaker[Session] | None = None


def init_engine(database_url: str | None = None) -> Engine:
    """Create (or recreate) the global engine and session factory."""
    global _engine, SessionLocal

    url = database_url or get_settings().database_url
    connect_args: dict = {}
    if url.startswith("sqlite"):
        connect_args["check_same_thread"] = False

    _engine = create_engine(
        url,
        pool_pre_ping=True,
        future=True,
        connect_args=connect_args,
    )
    SessionLocal = sessionmaker(
        bind=_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
        class_=Session,
    )
    return _engine


def get_engine() -> Engine:
    """Return the configured engine, initializing lazily if needed."""
    if _engine is None:
        return init_engine()
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    """
    Return the live SQLAlchemy session factory.

    Always look up SessionLocal through this helper (or get_db). Do not
    `from app.db.session import SessionLocal` in other modules — that captures
    the initial None binding and stays stale after init_engine().
    """
    global SessionLocal
    if SessionLocal is None:
        init_engine()
    if SessionLocal is None:
        raise RuntimeError("Database session factory failed to initialize")
    return SessionLocal


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that yields a request-scoped session."""
    session_factory = get_session_factory()
    session = session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()



def check_database_connection() -> bool:
    """Return True when a simple SELECT 1 succeeds."""
    engine = get_engine()
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    return True
