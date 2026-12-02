"""FastAPI dependency providers with organization scoping."""

from collections.abc import Generator
from uuid import UUID

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.organization import Organization


def db_session() -> Generator[Session, None, None]:
    yield from get_db()


def get_organization_id(
    x_organization_id: UUID | None = Header(
        default=None,
        alias="X-Organization-Id",
        description="Organization scope for tenant isolation",
    ),
) -> UUID:
    if x_organization_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="X-Organization-Id header is required",
        )
    return x_organization_id


def get_verified_organization(
    organization_id: UUID = Depends(get_organization_id),
    db: Session = Depends(get_db),
) -> Organization:
    organization = db.get(Organization, organization_id)
    if organization is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organization not found",
        )
    return organization
