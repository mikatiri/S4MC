"""JSON persistence for portable S4MC projects."""

import json
import os
import re
import shutil
import tempfile
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from domain.project import CURRENT_SCHEMA_VERSION, Project, utc_now
from storage.project_migrations import PROJECT_MIGRATIONS

ProjectPayload = dict[str, Any]
ProjectMigration = Callable[[ProjectPayload], ProjectPayload]


class ProjectRepositoryError(Exception):
    """Base error for project persistence failures."""


class InvalidProjectFileError(ProjectRepositoryError):
    """Raised when a project file cannot be parsed or validated."""


class UnsupportedSchemaVersionError(ProjectRepositoryError):
    """Raised when no migration path exists for a project's schema version."""


class ProjectRepository:
    def __init__(
        self, migrations: Mapping[int, ProjectMigration] | None = None
    ) -> None:
        self._migrations = {**PROJECT_MIGRATIONS, **dict(migrations or {})}

    def create(self, path: Path, name: str, description: str = "") -> Project:
        project = Project(name=name, description=description)
        return self.save(path, project)

    def create_in_directory(
        self, directory: Path, name: str, description: str = ""
    ) -> tuple[Project, Path]:
        project = Project(name=name, description=description)
        projects_directory = self.ensure_directory(directory)
        project_directory = self._create_project_directory(
            projects_directory, project.name
        )
        project_path = project_directory / "project.json"
        return self.save(project_path, project), project_path

    @staticmethod
    def ensure_directory(directory: Path) -> Path:
        target = Path(directory).expanduser()
        try:
            target.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            raise ProjectRepositoryError(
                f"Could not create projects directory '{target}': {error}"
            ) from error
        return target

    def open(self, path: Path) -> Project:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
            raise InvalidProjectFileError(
                f"Could not read project file '{path}': {error}"
            ) from error

        if not isinstance(payload, dict):
            raise InvalidProjectFileError(
                f"Project file '{path}' must contain a JSON object"
            )

        migrated_payload = self._migrate_payload(payload, path)
        try:
            return Project.model_validate(migrated_payload)
        except ValidationError as error:
            raise InvalidProjectFileError(
                f"Project file '{path}' has invalid data: {error}"
            ) from error

    def save(self, path: Path, project: Project) -> Project:
        target = Path(path)
        updated_project = Project.model_validate(
            {**project.model_dump(), "updated_at": utc_now()}
        )
        content = json.dumps(
            updated_project.model_dump(mode="json"),
            ensure_ascii=False,
            indent=2,
        ) + "\n"

        temporary_path: Path | None = None
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                newline="\n",
                dir=target.parent,
                prefix=f".{target.name}.",
                suffix=".tmp",
                delete=False,
            ) as temporary_file:
                temporary_path = Path(temporary_file.name)
                temporary_file.write(content)
                temporary_file.flush()
                os.fsync(temporary_file.fileno())

            if target.exists():
                self._create_backup(target)
            os.replace(temporary_path, target)
        except OSError as error:
            raise ProjectRepositoryError(
                f"Could not save project file '{target}': {error}"
            ) from error
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)

        return updated_project

    def _migrate_payload(self, payload: ProjectPayload, path: Path) -> ProjectPayload:
        version = payload.get("schema_version")
        if not isinstance(version, int) or isinstance(version, bool):
            raise InvalidProjectFileError(
                f"Project file '{path}' has no valid schema_version"
            )
        if version > CURRENT_SCHEMA_VERSION:
            raise UnsupportedSchemaVersionError(
                f"Project file '{path}' uses schema version {version}; "
                f"this application supports up to {CURRENT_SCHEMA_VERSION}"
            )

        migrated = payload
        while version < CURRENT_SCHEMA_VERSION:
            migration = self._migrations.get(version)
            if migration is None:
                raise UnsupportedSchemaVersionError(
                    f"No migration is available for project schema version {version}"
                )
            try:
                migrated = migration(migrated)
            except (TypeError, ValueError, ValidationError) as error:
                raise InvalidProjectFileError(
                    f"Could not migrate project file '{path}' from schema "
                    f"version {version}: {error}"
                ) from error
            next_version = migrated.get("schema_version")
            if next_version != version + 1:
                raise InvalidProjectFileError(
                    f"Migration from schema version {version} must produce "
                    f"version {version + 1}"
                )
            version = next_version
        return migrated

    @staticmethod
    def _create_backup(target: Path) -> Path:
        backup_directory = target.parent / ".s4mc" / "backups"
        backup_directory.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S.%fZ")
        backup_path = backup_directory / f"{target.stem}.{timestamp}{target.suffix}"

        temporary_backup: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                dir=backup_directory,
                prefix=f".{backup_path.name}.",
                suffix=".tmp",
                delete=False,
            ) as temporary_file:
                temporary_backup = Path(temporary_file.name)
            shutil.copy2(target, temporary_backup)
            os.replace(temporary_backup, backup_path)
        finally:
            if temporary_backup is not None:
                temporary_backup.unlink(missing_ok=True)
        return backup_path

    @classmethod
    def _create_project_directory(cls, parent: Path, project_name: str) -> Path:
        base_name = cls._project_directory_name(project_name)
        suffix = 1
        while True:
            name = base_name if suffix == 1 else f"{base_name} ({suffix})"
            candidate = parent / name
            try:
                candidate.mkdir()
            except FileExistsError:
                suffix += 1
                continue
            except OSError as error:
                raise ProjectRepositoryError(
                    f"Could not create project directory '{candidate}': {error}"
                ) from error
            return candidate

    @staticmethod
    def _project_directory_name(project_name: str) -> str:
        name = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "-", project_name).strip(" .")
        if not name:
            name = "Project"
        reserved_names = {
            "CON",
            "PRN",
            "AUX",
            "NUL",
            *(f"COM{number}" for number in range(1, 10)),
            *(f"LPT{number}" for number in range(1, 10)),
        }
        if name.split(".", maxsplit=1)[0].upper() in reserved_names:
            name = f"_{name}"
        while len(name.encode("utf-8")) > 180:
            name = name[:-1].rstrip(" .")
        return name or "Project"
