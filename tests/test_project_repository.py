import json
import os
from pathlib import Path

import pytest

from domain.project import Project
from storage.project_repository import (
    InvalidProjectFileError,
    ProjectRepository,
    ProjectRepositoryError,
    UnsupportedSchemaVersionError,
)


def test_create_save_and_reopen_project(tmp_path: Path) -> None:
    path = tmp_path / "My Project" / "project.json"
    repository = ProjectRepository()
    created = repository.create(path, "My Project", "Portable project")

    reopened = repository.open(path)

    assert reopened == created
    assert reopened.project_id == created.project_id
    assert json.loads(path.read_text(encoding="utf-8"))["elements"] == []


def test_create_project_in_directory_makes_named_project_folder(
    tmp_path: Path,
) -> None:
    projects_directory = tmp_path / "Documents" / "S4MC Projects"
    repository = ProjectRepository()

    project, path = repository.create_in_directory(
        projects_directory, "Science Project"
    )

    assert projects_directory.is_dir()
    assert path == projects_directory / "Science Project" / "project.json"
    assert repository.open(path).project_id == project.project_id


def test_duplicate_project_name_uses_new_folder_without_overwriting(
    tmp_path: Path,
) -> None:
    repository = ProjectRepository()
    projects_directory = tmp_path / "projects"
    first, first_path = repository.create_in_directory(
        projects_directory, "Same name"
    )
    first_contents = first_path.read_bytes()

    second, second_path = repository.create_in_directory(
        projects_directory, "Same name"
    )

    assert second_path == projects_directory / "Same name (2)" / "project.json"
    assert first_path.read_bytes() == first_contents
    assert repository.open(first_path).project_id == first.project_id
    assert repository.open(second_path).project_id == second.project_id


def test_project_name_cannot_escape_selected_directory(tmp_path: Path) -> None:
    projects_directory = tmp_path / "projects"
    repository = ProjectRepository()

    _, path = repository.create_in_directory(projects_directory, "../outside")

    assert path.parent.parent == projects_directory
    assert path.is_file()


def test_open_rejects_corrupted_json(tmp_path: Path) -> None:
    path = tmp_path / "broken.json"
    path.write_text('{"schema_version": ', encoding="utf-8")

    with pytest.raises(InvalidProjectFileError, match="Could not read"):
        ProjectRepository().open(path)


def test_open_rejects_incompatible_schema_version(tmp_path: Path) -> None:
    path = tmp_path / "future.json"
    path.write_text(
        json.dumps({"schema_version": 99}),
        encoding="utf-8",
    )

    with pytest.raises(UnsupportedSchemaVersionError, match="supports up to"):
        ProjectRepository().open(path)


def test_open_applies_explicit_schema_migration(tmp_path: Path) -> None:
    path = tmp_path / "legacy.json"
    payload = Project(name="Migrated").model_dump(mode="json")
    payload["schema_version"] = 0
    path.write_text(json.dumps(payload), encoding="utf-8")

    def migrate_to_current(project_data: dict[str, object]) -> dict[str, object]:
        return {**project_data, "schema_version": 1}

    repository = ProjectRepository(migrations={0: migrate_to_current})
    assert repository.open(path).name == "Migrated"


def test_save_atomically_preserves_existing_file_on_replace_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "project.json"
    repository = ProjectRepository()
    original = repository.create(path, "Before")
    original_bytes = path.read_bytes()
    actual_replace = os.replace

    def fail_project_replace(
        source: str | os.PathLike[str], target: str | os.PathLike[str]
    ) -> None:
        if Path(target) == path:
            raise OSError("simulated replace failure")
        actual_replace(source, target)

    monkeypatch.setattr("storage.project_repository.os.replace", fail_project_replace)

    with pytest.raises(ProjectRepositoryError, match="simulated replace failure"):
        edited = Project.model_validate(
            {**original.model_dump(), "name": "After"}
        )
        repository.save(path, edited)

    assert path.read_bytes() == original_bytes
    assert list(tmp_path.glob(".project.json.*.tmp")) == []


def test_save_creates_backup_of_previous_version(tmp_path: Path) -> None:
    path = tmp_path / "project.json"
    repository = ProjectRepository()
    repository.create(path, "Before")
    previous_contents = path.read_bytes()

    repository.save(path, Project(name="After"))

    backups = list((tmp_path / ".s4mc" / "backups").glob("project.*.json"))
    assert len(backups) == 1
    assert backups[0].read_bytes() == previous_contents
    assert repository.open(path).name == "After"
