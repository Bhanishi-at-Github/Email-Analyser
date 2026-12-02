"""Organization CRUD endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.repositories.organization import OrganizationRepository
from app.schemas.organization import OrganizationCreate, OrganizationRead, OrganizationUpdate

router = APIRouter(prefix="/organizations", tags=["organizations"])


@router.post("", response_model=OrganizationRead, status_code=status.HTTP_201_CREATED)
def create_organization(
    payload: OrganizationCreate,
    db: Session = Depends(get_db),
) -> OrganizationRead:
    org = OrganizationRepository(db).create(payload)
    return OrganizationRead.model_validate(org)


@router.get("", response_model=list[OrganizationRead])
def list_organizations(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[OrganizationRead]:
    orgs = OrganizationRepository(db).list(limit=limit, offset=offset)
    return [OrganizationRead.model_validate(o) for o in orgs]


@router.get("/{organization_id}", response_model=OrganizationRead)
def get_organization(
    organization_id: UUID,
    db: Session = Depends(get_db),
) -> OrganizationRead:
    org = OrganizationRepository(db).get_by_id(organization_id)
    if org is None:
        raise HTTPException(status_code=404, detail="Organization not found")
    return OrganizationRead.model_validate(org)


@router.patch("/{organization_id}", response_model=OrganizationRead)
def update_organization(
    organization_id: UUID,
    payload: OrganizationUpdate,
    db: Session = Depends(get_db),
) -> OrganizationRead:
    repo = OrganizationRepository(db)
    org = repo.get_by_id(organization_id)
    if org is None:
        raise HTTPException(status_code=404, detail="Organization not found")
    updated = repo.update(org, payload)
    return OrganizationRead.model_validate(updated)
