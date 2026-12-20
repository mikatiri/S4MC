import json
from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import ValidationError

from application.project_service import TraitService
from domain.elements import GameResourceKey, LegacyElement, Trait, TraitLocalization
from domain.project import Project
from storage.project_repository import ProjectRepository


def test_trait_has_typed_authoring_data_and_separate_game_key() -> None:
    trait = Trait(
        name="Savant",
        internal_name="trait_Savant",
        description="A project description",
        localizations={
            "en_US": TraitLocalization(name="Savant"),
            "ru_RU": TraitLocalization(name="Знаток", description="Описание"),
        },
    )

    assert trait.element_id
    assert trait.element_type == "trait"
    assert trait.resource_key is None
    assert trait.tuning.model_dump() == {}
    assert trait.localizations["ru_RU"].name == "Знаток"


def test_trait_requires_name_and_internal_name() -> None:
    with pytest.raises(ValidationError):
        Trait(internal_name="trait_example")
    with pytest.raises(ValidationError):
        Trait(name="Example")


def test_game_resource_key_preserves_unsigned_64_bit_instance() -> None:
    key = GameResourceKey(
        type=0xFFFFFFFF,
        group=0,
        instance=0xFFFFFFFFFFFFFFFF,
    )

    assert key.instance == 0xFFFFFFFFFFFFFFFF
    assert GameResourceKey.model_validate_json(key.model_dump_json()) == key
    with pytest.raises(ValidationError):
        GameResourceKey(type=0, group=0, instance=0x10000000000000000)


def test_project_rejects_duplicate_element_ids() -> None:
    element_id = uuid4()
    first = Trait(name="First", internal_name="first", element_id=element_id)
    second = Trait(name="Second", internal_name="second", element_id=element_id)

    with pytest.raises(ValidationError, match="IDs must be unique"):
        Project(name="Project", elements=[first, second])


def test_trait_service_adds_updates_and_deletes_trait() -> None:
    service = TraitService()
    project = Project(name="Project")

    project, first = service.add_trait(project)
    project, second = service.add_trait(project)
    assert first.element_id != second.element_id
    assert len(project.elements) == 2

    updated = Trait.model_validate(
        {**first.model_dump(), "name": "Edited Trait"}
    )
    project = service.update_trait(project, updated)
    assert next(item for item in project.elements if item.element_id == first.element_id).name == "Edited Trait"

    project = service.delete_trait(project, first.element_id)
    assert [item.element_id for item in project.elements] == [second.element_id]


def test_trait_service_rejects_updates_for_other_projects() -> None:
    service = TraitService()
    with pytest.raises(ValueError, match="is not in this project"):
        service.update_trait(
            Project(name="Project"),
            Trait(name="External", internal_name="external"),
        )


def test_trait_survives_project_json_round_trip(tmp_path: Path) -> None:
    repository = ProjectRepository()
    path = tmp_path / "project.json"
    project, trait = TraitService().add_trait(Project(name="Project"))
    trait = Trait.model_validate(
        {
            **trait.model_dump(),
            "localizations": {
                "en_US": {"name": "Savant", "description": "Localized"}
            },
            "resource_key": {
                "type": 0xCB5FDDC7,
                "group": 0,
                "instance": 0xFFFFFFFFFFFFFFFF,
            },
        }
    )
    project = TraitService().update_trait(project, trait)

    repository.save(path, project)
    reopened = repository.open(path)

    assert reopened == repository.open(path)
    assert reopened.elements == [trait]
    assert reopened.elements[0].resource_key.instance == 0xFFFFFFFFFFFFFFFF


def test_schema_v1_project_migrates_without_dropping_legacy_elements(
    tmp_path: Path,
) -> None:
    path = tmp_path / "legacy-project.json"
    payload = Project(name="Old project").model_dump(mode="json")
    payload["schema_version"] = 1
    payload["elements"] = [{"old_field": "kept", "nested": {"value": 7}}]
    path.write_text(json.dumps(payload), encoding="utf-8")

    migrated = ProjectRepository().open(path)

    assert migrated.schema_version == 2
    assert len(migrated.elements) == 1
    assert isinstance(migrated.elements[0], LegacyElement)
    assert migrated.elements[0].legacy_data == {
        "old_field": "kept",
        "nested": {"value": 7},
    }


def test_schema_v1_empty_project_remains_openable(tmp_path: Path) -> None:
    path = tmp_path / "old-empty-project.json"
    payload = Project(name="Old project").model_dump(mode="json")
    payload["schema_version"] = 1
    path.write_text(json.dumps(payload), encoding="utf-8")

    assert ProjectRepository().open(path).elements == []
