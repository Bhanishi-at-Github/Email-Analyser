"""Client CRUD endpoints (organization-scoped)."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.dependencies import get_verified_organization
from app.models.organization import Organization
from app.repositories.client import ClientRepository
from app.schemas.client import ClientCreate, ClientRead, ClientUpdate

router = APIRouter(prefix="/clients", tags=["clients"])


@router.post("", response_model=ClientRead, status_code=status.HTTP_201_CREATED)
def create_client(
    payload: ClientCreate,
    organization: Organization = Depends(get_verified_organization),
    db: Session = Depends(get_db),
) -> ClientRead:
    client = ClientRepository(db).create(organization.id, payload)
    return ClientRead.model_validate(client)


@router.get("", response_model=list[ClientRead])
def list_clients(
    organization: Organization = Depends(get_verified_organization),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[ClientRead]:
    clients = ClientRepository(db).list_for_organization(
        organization.id,
        limit=limit,
        offset=offset,
    )
    return [ClientRead.model_validate(c) for c in clients]


@router.get("/{client_id}", response_model=ClientRead)
def get_client(
    client_id: UUID,
    organization: Organization = Depends(get_verified_organization),
    db: Session = Depends(get_db),
) -> ClientRead:
    client = ClientRepository(db).get_by_id(client_id, organization_id=organization.id)
    if client is None:
        raise HTTPException(status_code=404, detail="Client not found")
    return ClientRead.model_validate(client)


@router.patch("/{client_id}", response_model=ClientRead)
def update_client(
    client_id: UUID,
    payload: ClientUpdate,
    organization: Organization = Depends(get_verified_organization),
    db: Session = Depends(get_db),
) -> ClientRead:
    repo = ClientRepository(db)
    client = repo.get_by_id(client_id, organization_id=organization.id)
    if client is None:
        raise HTTPException(status_code=404, detail="Client not found")
    updated = repo.update(client, payload)
    return ClientRead.model_validate(updated)
