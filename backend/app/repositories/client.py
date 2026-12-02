"""Client persistence with organization scoping."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.client import Client
from app.schemas.client import ClientCreate, ClientUpdate


class ClientRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(
        self,
        client_id: UUID,
        *,
        organization_id: UUID,
    ) -> Client | None:
        client = self._session.get(Client, client_id)
        if client is None or client.organization_id != organization_id:
            return None
        return client

    def list_for_organization(
        self,
        organization_id: UUID,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Client]:
        statement = (
            select(Client)
            .where(Client.organization_id == organization_id)
            .order_by(Client.name.asc())
            .limit(limit)
            .offset(offset)
        )
        return list(self._session.scalars(statement).all())

    def create(self, organization_id: UUID, payload: ClientCreate) -> Client:
        client = Client(organization_id=organization_id, **payload.model_dump())
        self._session.add(client)
        self._session.flush()
        return client

    def update(self, client: Client, payload: ClientUpdate) -> Client:
        for key, value in payload.model_dump(exclude_unset=True).items():
            setattr(client, key, value)
        self._session.add(client)
        self._session.flush()
        return client
