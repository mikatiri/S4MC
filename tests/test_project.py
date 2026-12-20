from datetime import datetime
from uuid import UUID

import pytest
from pydantic import ValidationError

from domain.project import CURRENT_SCHEMA_VERSION, Project


def test_project_has_stable_identity_and_empty_elements() -> None:
    project = Project(name="  Sample project  ")

    assert project.name == "Sample project"
    assert project.schema_version == CURRENT_SCHEMA_VERSION
    assert isinstance(project.project_id, UUID)
    assert project.elements == []
    assert project.created_at.tzinfo is not None
    assert project.updated_at.tzinfo is not None


@pytest.mark.parametrize(
    "values",
    [
        {"name": "   "},
        {"name": ""},
        {"name": "A" * 121},
        {"name": "Valid", "schema_version": 0},
        {
            "name": "Valid",
            "created_at": datetime(2026, 1, 1),
        },
    ],
)
def test_project_rejects_invalid_values(values: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        Project(**values)


def test_project_rejects_unconfirmed_fields() -> None:
    with pytest.raises(ValidationError):
        Project(name="Valid", trait_data={"game_field": True})
