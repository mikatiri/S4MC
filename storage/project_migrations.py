"""Explicit project schema migrations."""

from typing import Any

from domain.elements import LegacyElement

ProjectPayload = dict[str, Any]


def migrate_v1_to_v2(payload: ProjectPayload) -> ProjectPayload:
    elements = payload.get("elements", [])
    if not isinstance(elements, list):
        raise TypeError("Schema v1 project elements must be a list")

    migrated_elements: list[dict[str, object]] = []
    for element in elements:
        if not isinstance(element, dict):
            raise TypeError("Schema v1 project elements must be JSON objects")
        legacy_element = LegacyElement(legacy_data=element)
        migrated_elements.append(legacy_element.model_dump(mode="json"))

    return {
        **payload,
        "schema_version": 2,
        "elements": migrated_elements,
    }


def migrate_v2_to_v3(payload: ProjectPayload) -> ProjectPayload:
    elements = payload.get("elements", [])
    if not isinstance(elements, list):
        raise TypeError("Schema v2 project elements must be a list")

    migrated_elements: list[dict[str, object]] = []
    for element in elements:
        if not isinstance(element, dict):
            raise TypeError("Schema v2 project elements must be JSON objects")
        if element.get("element_type") == "trait":
            element = {**element, "icon_catalog_reference": None}
        migrated_elements.append(element)

    return {
        **payload,
        "schema_version": 3,
        "elements": migrated_elements,
    }


PROJECT_MIGRATIONS = {1: migrate_v1_to_v2, 2: migrate_v2_to_v3}
