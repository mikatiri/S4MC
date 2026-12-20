"""Use cases for creating, opening, and saving projects."""

from pathlib import Path

from domain.project import Project
from storage.project_repository import ProjectRepository


class ProjectService:
    def __init__(self, repository: ProjectRepository) -> None:
        self._repository = repository

    def create_project(
        self, path: Path, name: str, description: str = ""
    ) -> Project:
        return self._repository.create(path, name, description)

    def open_project(self, path: Path) -> Project:
        return self._repository.open(path)

    def save_project(self, path: Path, project: Project) -> Project:
        return self._repository.save(path, project)
