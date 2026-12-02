"""Project persistence with organization scoping."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.project import Project
from app.schemas.project import ProjectCreate, ProjectUpdate


class ProjectRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(
        self,
        project_id: UUID,
        *,
        organization_id: UUID,
    ) -> Project | None:
        project = self._session.get(Project, project_id)
        if project is None or project.organization_id != organization_id:
            return None
        return project

    def list_for_organization(
        self,
        organization_id: UUID,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Project]:
        statement = (
            select(Project)
            .where(Project.organization_id == organization_id)
            .order_by(Project.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(self._session.scalars(statement).all())

    def create(self, organization_id: UUID, payload: ProjectCreate) -> Project:
        project = Project(organization_id=organization_id, **payload.model_dump())
        self._session.add(project)
        self._session.flush()
        return project

    def update(self, project: Project, payload: ProjectUpdate) -> Project:
        for key, value in payload.model_dump(exclude_unset=True).items():
            setattr(project, key, value)
        self._session.add(project)
        self._session.flush()
        return project
