"""Typed project elements and their non-gameplay data."""

from typing import Annotated, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator


class GameResourceKey(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    type: int = Field(ge=0, le=0xFFFFFFFF)
    group: int = Field(ge=0, le=0xFFFFFFFF)
    instance: int = Field(ge=0, le=0xFFFFFFFFFFFFFFFF)


class TraitLocalization(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    description: str = ""


class TraitTuning(BaseModel):
    """Reserved for separately verified gameplay tuning fields."""

    model_config = ConfigDict(extra="forbid")


class IconCatalogReference(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: UUID
    resource_key: GameResourceKey
    name: str = Field(min_length=1, max_length=512)
    pack_identifier: str = Field(min_length=1, max_length=128)
    image_format: Literal["png"] = "png"
    width: int = Field(gt=0, le=8192)
    height: int = Field(gt=0, le=8192)
    source_texture_format: str | None = Field(default=None, max_length=64)
    source_mip_metadata: str | None = Field(default=None, max_length=64)
    source_width: int | None = Field(default=None, gt=0, le=8192)
    source_height: int | None = Field(default=None, gt=0, le=8192)


class Trait(BaseModel):
    model_config = ConfigDict(extra="forbid")

    element_type: Literal["trait"] = "trait"
    element_id: UUID = Field(default_factory=uuid4)
    name: str
    internal_name: str
    description: str = ""
    localizations: dict[str, TraitLocalization] = Field(default_factory=dict)
    icon_path: str | None = None
    icon_catalog_reference: IconCatalogReference | None = None
    resource_key: GameResourceKey | None = None
    tuning: TraitTuning = Field(default_factory=TraitTuning)

    @model_validator(mode="after")
    def icon_sources_must_be_exclusive(self) -> "Trait":
        if self.icon_path is not None and self.icon_catalog_reference is not None:
            raise ValueError("Trait icon must use either a project asset or catalog reference")
        return self


class LegacyElement(BaseModel):
    """Preserves project elements written before typed element models existed."""

    model_config = ConfigDict(extra="forbid")

    element_type: Literal["legacy"] = "legacy"
    element_id: UUID = Field(default_factory=uuid4)
    legacy_data: dict[str, object]


ProjectElement = Annotated[
    Trait | LegacyElement,
    Field(discriminator="element_type"),
]
