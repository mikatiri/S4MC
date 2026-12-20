"""Typed project elements and their non-gameplay data."""

from typing import Annotated, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field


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


class Trait(BaseModel):
    model_config = ConfigDict(extra="forbid")

    element_type: Literal["trait"] = "trait"
    element_id: UUID = Field(default_factory=uuid4)
    name: str
    internal_name: str
    description: str = ""
    localizations: dict[str, TraitLocalization] = Field(default_factory=dict)
    icon_path: str | None = None
    resource_key: GameResourceKey | None = None
    tuning: TraitTuning = Field(default_factory=TraitTuning)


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
