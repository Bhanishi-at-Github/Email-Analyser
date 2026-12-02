"""User CRUD endpoints (organization-scoped)."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.dependencies import get_verified_organization
from app.models.organization import Organization
from app.repositories.user import UserRepository
from app.schemas.user import UserCreate, UserRead, UserUpdate

router = APIRouter(prefix="/users", tags=["users"])


@router.post("", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreate,
    organization: Organization = Depends(get_verified_organization),
    db: Session = Depends(get_db),
) -> UserRead:
    user = UserRepository(db).create(organization.id, payload)
    return UserRead.model_validate(user)


@router.get("", response_model=list[UserRead])
def list_users(
    organization: Organization = Depends(get_verified_organization),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[UserRead]:
    users = UserRepository(db).list_for_organization(
        organization.id,
        limit=limit,
        offset=offset,
    )
    return [UserRead.model_validate(u) for u in users]


@router.get("/{user_id}", response_model=UserRead)
def get_user(
    user_id: UUID,
    organization: Organization = Depends(get_verified_organization),
    db: Session = Depends(get_db),
) -> UserRead:
    user = UserRepository(db).get_by_id(user_id, organization_id=organization.id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return UserRead.model_validate(user)


@router.patch("/{user_id}", response_model=UserRead)
def update_user(
    user_id: UUID,
    payload: UserUpdate,
    organization: Organization = Depends(get_verified_organization),
    db: Session = Depends(get_db),
) -> UserRead:
    repo = UserRepository(db)
    user = repo.get_by_id(user_id, organization_id=organization.id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    updated = repo.update(user, payload)
    return UserRead.model_validate(updated)
