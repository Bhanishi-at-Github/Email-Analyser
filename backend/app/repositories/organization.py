"""Organization persistence helpers."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.organization import Organization
from app.schemas.organization import OrganizationCreate, OrganizationUpdate


class OrganizationRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, organization_id: UUID) -> Organization | None:
        return self._session.get(Organization, organization_id)

    def list(self, *, limit: int = 50, offset: int = 0) -> list[Organization]:
        statement = (
            select(Organization)
            .order_by(Organization.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(self._session.scalars(statement).all())

    def create(self, payload: OrganizationCreate) -> Organization:
        organization = Organization(name=payload.name)
        self._session.add(organization)
        self._session.flush()
        return organization

    def update(
        self,
        organization: Organization,
        payload: OrganizationUpdate,
    ) -> Organization:
        data = payload.model_dump(exclude_unset=True)
        for key, value in data.items():
            setattr(organization, key, value)
        self._session.add(organization)
        self._session.flush()
        return organization
