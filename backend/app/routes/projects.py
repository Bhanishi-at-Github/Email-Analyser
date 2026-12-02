"""Project CRUD endpoints (organization-scoped)."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.dependencies import get_verified_organization
from app.models.organization import Organization
from app.repositories.client import ClientRepository
from app.repositories.project import ProjectRepository
from app.schemas.project import ProjectCreate, ProjectRead, ProjectUpdate

router = APIRouter(prefix="/projects", tags=["projects"])


@router.post("", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreate,
    organization: Organization = Depends(get_verified_organization),
    db: Session = Depends(get_db),
) -> ProjectRead:
    if payload.client_id is not None:
        client = ClientRepository(db).get_by_id(
            payload.client_id,
            organization_id=organization.id,
        )
        if client is None:
            raise HTTPException(status_code=400, detail="Client not found in organization")
    project = ProjectRepository(db).create(organization.id, payload)
    return ProjectRead.model_validate(project)


@router.get("", response_model=list[ProjectRead])
def list_projects(
    organization: Organization = Depends(get_verified_organization),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[ProjectRead]:
    projects = ProjectRepository(db).list_for_organization(
        organization.id,
        limit=limit,
        offset=offset,
    )
    return [ProjectRead.model_validate(p) for p in projects]


@router.get("/{project_id}", response_model=ProjectRead)
def get_project(
    project_id: UUID,
    organization: Organization = Depends(get_verified_organization),
    db: Session = Depends(get_db),
) -> ProjectRead:
    project = ProjectRepository(db).get_by_id(
        project_id,
        organization_id=organization.id,
    )
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return ProjectRead.model_validate(project)


@router.patch("/{project_id}", response_model=ProjectRead)
def update_project(
    project_id: UUID,
    payload: ProjectUpdate,
    organization: Organization = Depends(get_verified_organization),
    db: Session = Depends(get_db),
) -> ProjectRead:
    repo = ProjectRepository(db)
    project = repo.get_by_id(project_id, organization_id=organization.id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    if payload.client_id is not None:
        client = ClientRepository(db).get_by_id(
            payload.client_id,
            organization_id=organization.id,
        )
        if client is None:
            raise HTTPException(status_code=400, detail="Client not found in organization")
    updated = repo.update(project, payload)
    return ProjectRead.model_validate(updated)
