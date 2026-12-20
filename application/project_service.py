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

    def create_project_in_directory(
        self, directory: Path, name: str, description: str = ""
    ) -> tuple[Project, Path]:
        return self._repository.create_in_directory(directory, name, description)

    def default_projects_directory(self) -> Path:
        return Path.home() / "Documents" / "S4MC Projects"

    def prepare_default_projects_directory(self) -> Path:
        return self._repository.ensure_directory(self.default_projects_directory())

    def open_project(self, path: Path) -> Project:
        return self._repository.open(path)

    def save_project(self, path: Path, project: Project) -> Project:
        return self._repository.save(path, project)
