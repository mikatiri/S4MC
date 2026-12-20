"""Use cases for creating, opening, and saving projects."""

from pathlib import Path
from uuid import UUID

from application.project_asset_service import ProjectAssetService
from domain.elements import ProjectElement, Trait
from domain.project import Project
from storage.project_repository import ProjectRepository


class TraitService:
    """Application use cases for project Trait elements."""

    def add_trait(self, project: Project) -> tuple[Project, Trait]:
        trait = Trait(name="New Trait", internal_name="new_trait")
        updated_project = self._replace_elements(project, [*project.elements, trait])
        return updated_project, trait

    def update_trait(self, project: Project, trait: Trait) -> Project:
        if not any(
            isinstance(element, Trait) and element.element_id == trait.element_id
            for element in project.elements
        ):
            raise ValueError(f"Trait '{trait.element_id}' is not in this project")
        updated_elements = [
            trait
            if isinstance(element, Trait) and element.element_id == trait.element_id
            else element
            for element in project.elements
        ]
        return self._replace_elements(project, updated_elements)

    def delete_trait(self, project: Project, element_id: UUID) -> Project:
        if not any(
            isinstance(element, Trait) and element.element_id == element_id
            for element in project.elements
        ):
            raise ValueError(f"Trait '{element_id}' is not in this project")
        return self._replace_elements(
            project,
            [
                element
                for element in project.elements
                if not (
                    isinstance(element, Trait) and element.element_id == element_id
                )
            ],
        )

    @staticmethod
    def _replace_elements(
        project: Project, elements: list[ProjectElement]
    ) -> Project:
        return Project.model_validate(
            {
                **project.model_dump(),
                "elements": elements,
            }
        )


class ProjectService:
    def __init__(
        self,
        repository: ProjectRepository,
        asset_service: ProjectAssetService | None = None,
    ) -> None:
        self._repository = repository
        self._asset_service = asset_service or ProjectAssetService()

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

    def save_project(
        self,
        path: Path,
        project: Project,
        source_path: Path | None = None,
    ) -> Project:
        if source_path is not None:
            source = Path(source_path).expanduser().resolve()
            target = Path(path).expanduser().resolve()
            if source != target:
                self._asset_service.copy_referenced_assets(
                    source_path, path, project
                )
        return self._repository.save(path, project)

    def update_project_details(
        self, project: Project, name: str, description: str
    ) -> Project:
        return Project.model_validate(
            {
                **project.model_dump(),
                "name": name,
                "description": description,
            }
        )
