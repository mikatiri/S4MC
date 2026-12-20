"""JSON persistence for portable S4MC projects."""

import json
import os
import shutil
import tempfile
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from domain.project import CURRENT_SCHEMA_VERSION, Project, utc_now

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
        self._migrations = dict(migrations or {})

    def create(self, path: Path, name: str, description: str = "") -> Project:
        project = Project(name=name, description=description)
        return self.save(path, project)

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
            migrated = migration(migrated)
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
