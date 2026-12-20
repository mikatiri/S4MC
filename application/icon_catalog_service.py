"""Use cases for importing and querying a local icon catalog."""

import base64
import binascii
import hashlib
import re
import time
from collections import Counter
from pathlib import Path
from uuid import UUID, uuid4

from pydantic import ValidationError
from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtGui import QImage

from application.icon_html_importer import (
    HtmlCatalogFormatError,
    HtmlCatalogInputError,
    RawIconCard,
    inspect_html_source,
    iter_html_cards,
)
from domain.elements import GameResourceKey, IconCatalogReference
from domain.icon_catalog import IconCatalogImportSummary, IconCatalogRecord
from storage.icon_catalog_repository import (
    IconCatalogCacheLimitError,
    IconCatalogRepository,
)

MAX_IMAGE_BYTES = 16 * 1024 * 1024
MAX_IMAGE_DIMENSION = 8192
MAX_IMAGE_PIXELS = 16_777_216
THUMBNAIL_SIZE = 64
_DATA_URL_RE = re.compile(
    r"(?is)^data:image/png;base64,(.*)$"
)


class IconCatalogImportError(Exception):
    """Raised when an HTML catalog cannot be imported safely."""


class IconCatalogService:
    def __init__(self, repository: IconCatalogRepository) -> None:
        self._repository = repository

    def import_html(self, path: Path) -> IconCatalogImportSummary:
        started = time.perf_counter()
        source_path = Path(path).expanduser()
        try:
            source_path = source_path.resolve(strict=True)
            source_info = inspect_html_source(source_path)
        except (OSError, HtmlCatalogInputError) as error:
            raise IconCatalogImportError(str(error)) from error

        import_token = uuid4()
        skipped: Counter[str] = Counter()
        inserted = 0
        updated = 0
        removed = 0
        cards_seen = 0
        created_cache_files: list[Path] = []
        succeeded = False
        used_cache_bytes = self._repository.cache_usage_bytes()

        try:
            with self._repository.transaction() as connection:
                source_id = self._repository.begin_source(
                    connection, source_path, source_info.sha256
                )
                record_count = self._repository.record_count(connection)
                for card in iter_html_cards(source_path):
                    cards_seen += 1
                    converted, reason = self._build_record(
                        card,
                        source_id,
                        used_cache_bytes,
                        created_cache_files,
                    )
                    if reason is not None:
                        skipped[reason] += 1
                        continue
                    if converted is None:
                        raise IconCatalogImportError(
                            "Icon card conversion returned no record or reason"
                        )

                    record, cache_bytes = converted
                    existing_id = self._repository.get_existing_record_id(
                        connection,
                        source_id,
                        self._resource_key_text(record.resource_key),
                    )
                    if (
                        existing_id is None
                        and record_count >= self._repository.max_records
                    ):
                        raise IconCatalogCacheLimitError(
                            "The local catalog has reached its record limit"
                        )
                    is_new = self._repository.upsert_record(
                        connection, record, import_token
                    )
                    if is_new:
                        inserted += 1
                        record_count += 1
                    else:
                        updated += 1
                    used_cache_bytes += cache_bytes

                if cards_seen == 0:
                    raise HtmlCatalogFormatError(
                        "HTML file contains no icon catalog cards"
                    )
                if inserted + updated == 0:
                    details = ", ".join(
                        f"{reason}: {count}" for reason, count in sorted(skipped.items())
                    )
                    raise HtmlCatalogFormatError(
                        f"No valid icon records were found ({details})"
                    )

                if not skipped:
                    removed = self._repository.remove_unseen_records(
                        connection, source_id, import_token
                    )
                self._repository.update_source_metadata(
                    connection, source_id, source_info.sha256
                )
            succeeded = True
        finally:
            if not succeeded:
                for cache_path in created_cache_files:
                    cache_path.unlink(missing_ok=True)

        self._repository.prune_orphaned_cache_files()
        return IconCatalogImportSummary(
            source_id=source_id,
            source_bytes=source_info.size_bytes,
            source_sha256=source_info.sha256,
            cards_seen=cards_seen,
            records_inserted=inserted,
            records_updated=updated,
            records_skipped=sum(skipped.values()),
            records_removed=removed,
            skipped_by_reason=dict(skipped),
            elapsed_seconds=time.perf_counter() - started,
        )

    def search(
        self,
        query: str = "",
        pack_identifier: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[IconCatalogRecord]:
        return self._repository.search(query, pack_identifier, limit, offset)

    def list_packs(self) -> list[str]:
        return self._repository.list_packs()

    def image_path(
        self, record: IconCatalogRecord, thumbnail: bool = False
    ) -> Path:
        return self._repository.image_path(
            record.thumbnail_cache_key if thumbnail else record.image_cache_key,
            thumbnail=thumbnail,
        )

    def find_icon_reference(
        self, reference: IconCatalogReference
    ) -> IconCatalogRecord | None:
        return self._repository.get_icon_reference(
            reference.source_id,
            reference.resource_key,
            reference.pack_identifier,
        )

    def _build_record(
        self,
        card: RawIconCard,
        source_id: UUID,
        used_cache_bytes: int,
        created_cache_files: list[Path],
    ) -> tuple[tuple[IconCatalogRecord, int] | None, str | None]:
        if not card.structurally_complete:
            return None, "incomplete_card"
        if card.text_too_large:
            return None, "card_text_limit"
        if not card.name:
            return None, "missing_name"
        if len(card.name) > 512:
            return None, "name_too_long"
        if card.pack_identifier is None:
            return None, "missing_pack_identifier"
        if len(card.pack_identifier) > 128:
            return None, "pack_identifier_too_long"
        if card.resource_key_text is None:
            return None, "missing_or_ambiguous_resource_key"
        if card.image_count != 1 or card.image_data_url is None:
            return None, "missing_or_multiple_images"

        try:
            type_hex, group_hex, instance_hex = card.resource_key_text.split(":")
            resource_key = GameResourceKey(
                type=int(type_hex, 16),
                group=int(group_hex, 16),
                instance=int(instance_hex, 16),
            )
        except (ValueError, ValidationError):
            return None, "invalid_resource_key"

        image_bytes, reason = IconCatalogService._decode_image(card.image_data_url)
        if reason is not None:
            return None, reason
        if image_bytes is None:
            return None, "invalid_png"
        image = QImage.fromData(image_bytes, "PNG")
        if image.isNull():
            return None, "image_decode_failed"
        width, height = image.width(), image.height()
        if (
            width <= 0
            or height <= 0
            or width > MAX_IMAGE_DIMENSION
            or height > MAX_IMAGE_DIMENSION
            or width * height > MAX_IMAGE_PIXELS
        ):
            return None, "image_dimension_limit"

        image_cache_key = hashlib.sha256(image_bytes).hexdigest()
        thumbnail_bytes = IconCatalogService._make_thumbnail(image)
        thumbnail_cache_key = hashlib.sha256(thumbnail_bytes).hexdigest()
        image_path, image_created = self._repository.write_cached_image(
            image_cache_key, image_bytes, thumbnail=False, used_bytes=used_cache_bytes
        )
        if image_created:
            created_cache_files.append(image_path)
        cache_bytes = len(image_bytes) if image_created else 0
        thumbnail_path, thumbnail_created = self._repository.write_cached_image(
            thumbnail_cache_key,
            thumbnail_bytes,
            thumbnail=True,
            used_bytes=used_cache_bytes + cache_bytes,
        )
        if thumbnail_created:
            created_cache_files.append(thumbnail_path)
        cache_bytes += len(thumbnail_bytes) if thumbnail_created else 0

        source_width, source_height = card.source_width, card.source_height
        if (
            source_width is None
            or source_height is None
            or source_width <= 0
            or source_height <= 0
            or source_width > MAX_IMAGE_DIMENSION
            or source_height > MAX_IMAGE_DIMENSION
            or source_width * source_height > MAX_IMAGE_PIXELS
        ):
            source_width = None
            source_height = None
        record_id = uuid4()
        record = IconCatalogRecord(
            record_id=record_id,
            name=card.name,
            pack_identifier=card.pack_identifier,
            resource_key=resource_key,
            image_format="png",
            width=width,
            height=height,
            source_texture_format=(
                card.source_texture_format
                if card.source_texture_format
                and len(card.source_texture_format) <= 64
                else None
            ),
            source_mip_metadata=(
                card.source_mip_metadata
                if card.source_mip_metadata and len(card.source_mip_metadata) <= 64
                else None
            ),
            source_width=source_width,
            source_height=source_height,
            image_slots=card.image_slots,
            source_id=source_id,
            image_cache_key=image_cache_key,
            thumbnail_cache_key=thumbnail_cache_key,
        )
        return (record, cache_bytes), None

    @staticmethod
    def _decode_image(image_data_url: str) -> tuple[bytes | None, str | None]:
        match = _DATA_URL_RE.fullmatch(image_data_url)
        if match is None:
            return None, "unsupported_or_external_image"
        encoded = "".join(match.group(1).split())
        if not encoded:
            return None, "invalid_base64"
        if len(encoded) > ((MAX_IMAGE_BYTES + 2) // 3) * 4 + 4:
            return None, "image_byte_limit"
        try:
            image_bytes = base64.b64decode(encoded, validate=True)
        except (binascii.Error, ValueError):
            return None, "invalid_base64"
        if len(image_bytes) > MAX_IMAGE_BYTES:
            return None, "image_byte_limit"
        if image_bytes[:8] != b"\x89PNG\r\n\x1a\n" or len(image_bytes) < 24:
            return None, "invalid_png"
        width = int.from_bytes(image_bytes[16:20], "big")
        height = int.from_bytes(image_bytes[20:24], "big")
        if (
            width <= 0
            or height <= 0
            or width > MAX_IMAGE_DIMENSION
            or height > MAX_IMAGE_DIMENSION
            or width * height > MAX_IMAGE_PIXELS
        ):
            return None, "image_dimension_limit"
        return image_bytes, None

    @staticmethod
    def _make_thumbnail(image: QImage) -> bytes:
        thumbnail = image.scaled(
            THUMBNAIL_SIZE,
            THUMBNAIL_SIZE,
            aspectMode=Qt.AspectRatioMode.KeepAspectRatio,
            mode=Qt.TransformationMode.SmoothTransformation,
        )
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        if not thumbnail.save(buffer, "PNG"):
            buffer.close()
            raise IconCatalogImportError("Could not encode an icon thumbnail")
        result = bytes(buffer.data())
        buffer.close()
        return result

    @staticmethod
    def _resource_key_text(resource_key: GameResourceKey) -> str:
        return (
            f"{resource_key.type:08X}:{resource_key.group:08X}:"
            f"{resource_key.instance:016X}"
        )
