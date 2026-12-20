"""SQLite index and bounded local cache for imported icon catalogs."""

import json
import os
import sqlite3
import sys
import tempfile
import unicodedata
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from domain.elements import GameResourceKey
from domain.icon_catalog import IconCatalogRecord

MAX_CACHE_BYTES = 512 * 1024 * 1024
MAX_CATALOG_RECORDS = 250_000


class IconCatalogStorageError(Exception):
    """Raised when the local icon catalog cannot be read or written."""


class IconCatalogCacheLimitError(IconCatalogStorageError):
    """Raised when an import would exceed the local cache budget."""


class IconCatalogRepository:
    def __init__(
        self,
        database_path: Path,
        cache_directory: Path,
        max_cache_bytes: int = MAX_CACHE_BYTES,
        max_records: int = MAX_CATALOG_RECORDS,
    ) -> None:
        self.database_path = Path(database_path).expanduser()
        self.cache_directory = Path(cache_directory).expanduser()
        self.max_cache_bytes = max_cache_bytes
        self.max_records = max_records

    @classmethod
    def from_default_location(cls) -> "IconCatalogRepository":
        if sys.platform == "darwin":
            data_directory = Path.home() / "Library" / "Application Support" / "S4MC"
        elif os.name == "nt":
            data_directory = Path(
                os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")
            ) / "S4MC"
        else:
            data_directory = Path(
                os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")
            ) / "S4MC"
        return cls(
            database_path=data_directory / "icon-catalog.sqlite3",
            cache_directory=data_directory / "icon-cache",
        )

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        with self._connection() as connection:
            try:
                connection.execute("BEGIN IMMEDIATE")
                yield connection
                connection.commit()
            except BaseException:
                connection.rollback()
                raise

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        connection: sqlite3.Connection | None = None
        try:
            self.database_path.parent.mkdir(parents=True, exist_ok=True)
            self.cache_directory.mkdir(parents=True, exist_ok=True)
            connection = sqlite3.connect(self.database_path, timeout=30)
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("PRAGMA journal_mode = WAL")
            self._create_schema(connection)
            yield connection
        except (OSError, sqlite3.Error) as error:
            raise IconCatalogStorageError(
                f"Could not access local icon catalog: {error}"
            ) from error
        finally:
            if connection is not None:
                connection.close()

    @contextmanager
    def read_connection(self) -> Iterator[sqlite3.Connection]:
        with self._connection() as connection:
            yield connection

    @staticmethod
    def _create_schema(connection: sqlite3.Connection) -> None:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS icon_import_sources (
                source_id TEXT PRIMARY KEY,
                source_path TEXT NOT NULL UNIQUE,
                source_sha256 TEXT NOT NULL,
                imported_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS icon_records (
                record_id TEXT PRIMARY KEY,
                source_id TEXT NOT NULL REFERENCES icon_import_sources(source_id),
                name TEXT NOT NULL,
                name_folded TEXT NOT NULL,
                pack_identifier TEXT NOT NULL,
                resource_type INTEGER NOT NULL,
                resource_group INTEGER NOT NULL,
                resource_instance_hex TEXT NOT NULL,
                resource_key TEXT NOT NULL,
                image_format TEXT NOT NULL,
                width INTEGER NOT NULL,
                height INTEGER NOT NULL,
                source_texture_format TEXT,
                source_mip_metadata TEXT,
                source_width INTEGER,
                source_height INTEGER,
                image_slots TEXT NOT NULL,
                image_cache_key TEXT NOT NULL,
                thumbnail_cache_key TEXT NOT NULL,
                last_seen_import TEXT NOT NULL,
                UNIQUE(source_id, resource_key)
            );
            CREATE INDEX IF NOT EXISTS icon_records_name_index
                ON icon_records(name_folded);
            CREATE INDEX IF NOT EXISTS icon_records_pack_index
                ON icon_records(pack_identifier);
            CREATE INDEX IF NOT EXISTS icon_records_resource_key_index
                ON icon_records(resource_key);
            """
        )

    def begin_source(
        self,
        connection: sqlite3.Connection,
        source_path: Path,
        source_sha256: str,
    ) -> UUID:
        canonical_path = str(source_path.resolve())
        row = connection.execute(
            "SELECT source_id FROM icon_import_sources WHERE source_path = ?",
            (canonical_path,),
        ).fetchone()
        if row is not None:
            return UUID(row["source_id"])

        source_id = uuid4()
        connection.execute(
            """
            INSERT INTO icon_import_sources
                (source_id, source_path, source_sha256, imported_at)
            VALUES (?, ?, ?, ?)
            """,
            (
                str(source_id),
                canonical_path,
                source_sha256,
                datetime.now(UTC).isoformat(),
            ),
        )
        return source_id

    @staticmethod
    def update_source_metadata(
        connection: sqlite3.Connection,
        source_id: UUID,
        source_sha256: str,
    ) -> None:
        connection.execute(
            """
            UPDATE icon_import_sources
            SET source_sha256 = ?, imported_at = ?
            WHERE source_id = ?
            """,
            (source_sha256, datetime.now(UTC).isoformat(), str(source_id)),
        )

    @staticmethod
    def get_existing_record_id(
        connection: sqlite3.Connection, source_id: UUID, resource_key: str
    ) -> UUID | None:
        row = connection.execute(
            """
            SELECT record_id FROM icon_records
            WHERE source_id = ? AND resource_key = ?
            """,
            (str(source_id), resource_key),
        ).fetchone()
        return UUID(row["record_id"]) if row is not None else None

    @staticmethod
    def upsert_record(
        connection: sqlite3.Connection,
        record: IconCatalogRecord,
        import_token: UUID,
    ) -> bool:
        key = record.resource_key
        resource_key = f"{key.type:08X}:{key.group:08X}:{key.instance:016X}"
        exists = IconCatalogRepository.get_existing_record_id(
            connection, record.source_id, resource_key
        )
        if exists is not None:
            record = record.model_copy(update={"record_id": exists})
        connection.execute(
            """
            INSERT INTO icon_records (
                record_id, source_id, name, name_folded, pack_identifier,
                resource_type, resource_group,
                resource_instance_hex, resource_key,
                image_format, width, height, source_texture_format,
                source_mip_metadata, source_width, source_height, image_slots,
                image_cache_key, thumbnail_cache_key, last_seen_import
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(source_id, resource_key) DO UPDATE SET
                name = excluded.name,
                name_folded = excluded.name_folded,
                pack_identifier = excluded.pack_identifier,
                resource_type = excluded.resource_type,
                resource_group = excluded.resource_group,
                resource_instance_hex = excluded.resource_instance_hex,
                image_format = excluded.image_format,
                width = excluded.width,
                height = excluded.height,
                source_texture_format = excluded.source_texture_format,
                source_mip_metadata = excluded.source_mip_metadata,
                source_width = excluded.source_width,
                source_height = excluded.source_height,
                image_slots = excluded.image_slots,
                image_cache_key = excluded.image_cache_key,
                thumbnail_cache_key = excluded.thumbnail_cache_key,
                last_seen_import = excluded.last_seen_import
            """,
            (
                str(record.record_id),
                str(record.source_id),
                record.name,
                unicodedata.normalize("NFKC", record.name).casefold(),
                record.pack_identifier,
                key.type,
                key.group,
                f"{key.instance:016X}",
                resource_key,
                record.image_format,
                record.width,
                record.height,
                record.source_texture_format,
                record.source_mip_metadata,
                record.source_width,
                record.source_height,
                json.dumps(record.image_slots),
                record.image_cache_key,
                record.thumbnail_cache_key,
                str(import_token),
            ),
        )
        return exists is None

    @staticmethod
    def remove_unseen_records(
        connection: sqlite3.Connection, source_id: UUID, import_token: UUID
    ) -> int:
        cursor = connection.execute(
            """
            DELETE FROM icon_records
            WHERE source_id = ? AND last_seen_import != ?
            """,
            (str(source_id), str(import_token)),
        )
        return cursor.rowcount

    @staticmethod
    def record_count(connection: sqlite3.Connection) -> int:
        row = connection.execute(
            "SELECT COUNT(*) AS count FROM icon_records"
        ).fetchone()
        return int(row["count"])

    def cache_usage_bytes(self) -> int:
        if not self.cache_directory.exists():
            return 0
        return sum(
            path.stat().st_size
            for path in self.cache_directory.rglob("*")
            if path.is_file() and not path.is_symlink()
        )

    def write_cached_image(
        self,
        cache_key: str,
        content: bytes,
        thumbnail: bool,
        used_bytes: int,
    ) -> tuple[Path, bool]:
        directory = (
            self.cache_directory / "thumbnails"
            if thumbnail
            else self.cache_directory
        )
        target = directory / f"{cache_key}.png"
        if target.is_symlink():
            raise IconCatalogStorageError(
                "Icon cache target unexpectedly resolves through a symbolic link"
            )
        if target.exists():
            if target.is_file():
                return target, False
            raise IconCatalogStorageError(
                "Icon cache target exists but is not a regular file"
            )
        if used_bytes + len(content) > self.max_cache_bytes:
            raise IconCatalogCacheLimitError(
                f"Import would exceed the {self.max_cache_bytes}-byte icon cache limit"
            )

        temporary_path: Path | None = None
        try:
            directory.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                dir=directory,
                prefix=f".{cache_key}.",
                suffix=".tmp",
                delete=False,
            ) as temporary_file:
                temporary_path = Path(temporary_file.name)
                temporary_file.write(content)
                temporary_file.flush()
                os.fsync(temporary_file.fileno())
            os.replace(temporary_path, target)
        except OSError as error:
            raise IconCatalogStorageError(
                f"Could not cache icon image: {error}"
            ) from error
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
        return target, True

    def image_path(self, cache_key: str, thumbnail: bool = False) -> Path:
        directory = (
            self.cache_directory / "thumbnails"
            if thumbnail
            else self.cache_directory
        )
        return directory / f"{cache_key}.png"

    def search(
        self,
        query: str = "",
        pack_identifier: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[IconCatalogRecord]:
        if not 1 <= limit <= 100:
            raise ValueError("Icon search limit must be between 1 and 100")
        if offset < 0:
            raise ValueError("Icon search offset cannot be negative")

        escaped_query = (
            unicodedata.normalize("NFKC", query.strip())
            .casefold()
            .replace("\\", "\\\\")
            .replace("%", "\\%")
            .replace("_", "\\_")
        )
        conditions: list[str] = []
        parameters: list[Any] = []
        if escaped_query:
            pattern = f"%{escaped_query}%"
            conditions.append(
                "(name_folded LIKE ? ESCAPE '\\' "
                "OR resource_key LIKE ? ESCAPE '\\')"
            )
            parameters.extend((pattern, pattern.upper()))
        if pack_identifier:
            conditions.append("pack_identifier = ?")
            parameters.append(pack_identifier)
        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        parameters.extend((limit, offset))

        with self.read_connection() as connection:
            rows = connection.execute(
                f"""
                SELECT * FROM icon_records {where}
                ORDER BY name_folded, record_id
                LIMIT ? OFFSET ?
                """,
                parameters,
            ).fetchall()
        return [self._record_from_row(row) for row in rows]

    def get_record(self, record_id: UUID) -> IconCatalogRecord | None:
        with self.read_connection() as connection:
            row = connection.execute(
                "SELECT * FROM icon_records WHERE record_id = ?",
                (str(record_id),),
            ).fetchone()
        return self._record_from_row(row) if row is not None else None

    def get_icon_reference(
        self,
        source_id: UUID,
        resource_key: GameResourceKey,
        pack_identifier: str,
    ) -> IconCatalogRecord | None:
        key_text = (
            f"{resource_key.type:08X}:{resource_key.group:08X}:"
            f"{resource_key.instance:016X}"
        )
        with self.read_connection() as connection:
            row = connection.execute(
                """
                SELECT * FROM icon_records
                WHERE resource_key = ? AND pack_identifier = ?
                ORDER BY CASE WHEN source_id = ? THEN 0 ELSE 1 END, record_id
                LIMIT 1
                """,
                (key_text, pack_identifier, str(source_id)),
            ).fetchone()
        return self._record_from_row(row) if row is not None else None

    def list_packs(self) -> list[str]:
        with self.read_connection() as connection:
            rows = connection.execute(
                """
                SELECT DISTINCT pack_identifier FROM icon_records
                ORDER BY pack_identifier COLLATE NOCASE
                """
            ).fetchall()
        return [str(row["pack_identifier"]) for row in rows]

    def prune_orphaned_cache_files(self) -> None:
        if not self.cache_directory.exists():
            return
        with self.read_connection() as connection:
            rows = connection.execute(
                "SELECT image_cache_key, thumbnail_cache_key FROM icon_records"
            ).fetchall()
        retained_images = {str(row["image_cache_key"]) for row in rows}
        retained_thumbnails = {str(row["thumbnail_cache_key"]) for row in rows}
        self._remove_orphans(self.cache_directory, retained_images)
        self._remove_orphans(
            self.cache_directory / "thumbnails", retained_thumbnails
        )

    @staticmethod
    def _remove_orphans(directory: Path, retained_keys: set[str]) -> None:
        if not directory.exists():
            return
        for path in directory.glob("*.png"):
            if path.stem not in retained_keys:
                path.unlink()

    @staticmethod
    def _record_from_row(row: sqlite3.Row) -> IconCatalogRecord:
        resource_key = GameResourceKey(
            type=int(row["resource_type"]),
            group=int(row["resource_group"]),
            instance=int(str(row["resource_instance_hex"]), 16),
        )
        image_slots = json.loads(row["image_slots"])
        if not isinstance(image_slots, list) or not all(
            isinstance(slot, str) for slot in image_slots
        ):
            raise IconCatalogStorageError(
                "Local icon catalog contains invalid image slot metadata"
            )
        return IconCatalogRecord(
            record_id=UUID(row["record_id"]),
            name=row["name"],
            pack_identifier=row["pack_identifier"],
            resource_key=resource_key,
            image_format=row["image_format"],
            width=row["width"],
            height=row["height"],
            source_texture_format=row["source_texture_format"],
            source_mip_metadata=row["source_mip_metadata"],
            source_width=row["source_width"],
            source_height=row["source_height"],
            image_slots=tuple(image_slots),
            source_id=UUID(row["source_id"]),
            image_cache_key=row["image_cache_key"],
            thumbnail_cache_key=row["thumbnail_cache_key"],
        )
