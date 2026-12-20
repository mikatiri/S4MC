"""Local icon-catalog records, separate from portable project data."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from domain.elements import GameResourceKey


class IconCatalogRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    record_id: UUID
    name: str = Field(min_length=1, max_length=512)
    pack_identifier: str = Field(min_length=1, max_length=128)
    resource_key: GameResourceKey
    image_format: Literal["png"] = "png"
    width: int = Field(gt=0, le=8192)
    height: int = Field(gt=0, le=8192)
    source_texture_format: str | None = Field(default=None, max_length=64)
    source_mip_metadata: str | None = Field(default=None, max_length=64)
    source_width: int | None = Field(default=None, gt=0, le=8192)
    source_height: int | None = Field(default=None, gt=0, le=8192)
    image_slots: tuple[str, ...] = ()
    source_id: UUID
    image_cache_key: str = Field(pattern=r"^[0-9a-f]{64}$")
    thumbnail_cache_key: str = Field(pattern=r"^[0-9a-f]{64}$")


class IconCatalogImportSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: UUID
    source_bytes: int = Field(ge=0)
    source_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    cards_seen: int = Field(ge=0)
    records_inserted: int = Field(ge=0)
    records_updated: int = Field(ge=0)
    records_skipped: int = Field(ge=0)
    records_removed: int = Field(ge=0)
    skipped_by_reason: dict[str, int] = Field(default_factory=dict)
    elapsed_seconds: float = Field(ge=0)
