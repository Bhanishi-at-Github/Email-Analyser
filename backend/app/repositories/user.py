"""User persistence with organization scoping."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.user import User
from app.schemas.user import UserCreate, UserUpdate


class UserRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(
        self,
        user_id: UUID,
        *,
        organization_id: UUID,
    ) -> User | None:
        user = self._session.get(User, user_id)
        if user is None or user.organization_id != organization_id:
            return None
        return user

    def list_for_organization(
        self,
        organization_id: UUID,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[User]:
        statement = (
            select(User)
            .where(User.organization_id == organization_id)
            .order_by(User.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(self._session.scalars(statement).all())

    def create(self, organization_id: UUID, payload: UserCreate) -> User:
        user = User(organization_id=organization_id, **payload.model_dump())
        self._session.add(user)
        self._session.flush()
        return user

    def update(self, user: User, payload: UserUpdate) -> User:
        for key, value in payload.model_dump(exclude_unset=True).items():
            setattr(user, key, value)
        self._session.add(user)
        self._session.flush()
        return user
