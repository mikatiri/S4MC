import os
from collections.abc import Generator
from pathlib import Path
from unittest.mock import Mock
from uuid import UUID

import pytest
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QImage, QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFileDialog,
    QInputDialog,
    QLabel,
    QMessageBox,
)

from application.project_service import ProjectService, TraitService
from domain.elements import GameResourceKey, LegacyElement, Trait
from domain.icon_catalog import IconCatalogRecord
from domain.locales import VERIFIED_GAME_LOCALES
from domain.project import Project
from presentation.main_window import MainWindow
from presentation.messages import CopyableMessageBox
from presentation.trait_editor import TraitEditor
from storage.project_repository import ProjectRepository


@pytest.fixture(scope="module")
def qt_app() -> Generator[QApplication, None, None]:
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    application = QApplication.instance() or QApplication([])
    yield application


pytestmark = pytest.mark.usefixtures("qt_app")


def test_new_project_creates_folder_in_selected_directory(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository = ProjectRepository()
    service = ProjectService(repository)
    default_directory = tmp_path / "home" / "Documents" / "S4MC Projects"
    selected_directory = tmp_path / "chosen-projects"
    selected_directory.mkdir()
    monkeypatch.setattr(
        service,
        "default_projects_directory",
        lambda: default_directory,
    )
    directory_dialog = Mock(return_value=str(selected_directory))
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", directory_dialog)
    monkeypatch.setattr(
        QInputDialog,
        "getText",
        Mock(return_value=("First project", True)),
    )
    window = MainWindow(service)
    window._new_project()

    project_path = selected_directory / "First project" / "project.json"
    assert default_directory.is_dir()
    assert directory_dialog.call_args.args[2] == str(default_directory)
    assert project_path.is_file()
    assert repository.open(project_path).name == "First project"
    assert str(project_path) in window.project_details.text()
    assert not window.save_button.isEnabled()
    window.close()


def test_service_default_projects_directory_is_home_documents() -> None:
    service = ProjectService(ProjectRepository())

    assert service.default_projects_directory() == (
        Path.home() / "Documents" / "S4MC Projects"
    )


def test_existing_project_opens_from_arbitrary_directory(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = tmp_path / "user-chosen" / "nested" / "existing.json"
    service = ProjectService(ProjectRepository())
    service.create_project(path, "Existing project", "Do not move this project")
    original_contents = path.read_bytes()
    monkeypatch.setattr(
        QFileDialog,
        "getOpenFileName",
        Mock(return_value=(str(path), "S4MC Project (*.json)")),
    )
    window = MainWindow(service)

    window._open_project()

    assert str(path) in window.project_details.text()
    assert window.project_name_label.text() == "Existing project"
    assert path.read_bytes() == original_contents
    window.close()


def test_save_button_tracks_changes_and_saves_through_service(
    tmp_path: Path,
) -> None:
    service = ProjectService(ProjectRepository())
    path = tmp_path / "existing" / "project.json"
    project = service.create_project(path, "Original")
    original_updated_at = project.updated_at
    original_contents = path.read_bytes()
    window = MainWindow(service, project, path)

    assert not window.save_button.isEnabled()
    assert not window.save_action.isEnabled()
    assert window.save_action.shortcut() == QKeySequence(
        QKeySequence.StandardKey.Save
    )
    window._save_project()
    assert path.read_bytes() == original_contents

    window.description_input.setPlainText("Updated description")

    assert window.save_button.isEnabled()
    assert window.save_action.isEnabled()
    assert "Unsaved" in window.message_label.text()
    window.save_button.click()

    saved = service.open_project(path)
    assert saved.description == "Updated description"
    assert saved.updated_at >= original_updated_at
    assert not window.save_button.isEnabled()
    assert not window.save_action.isEnabled()
    assert "Saved" in window.message_label.text()
    window.close()


@pytest.mark.parametrize(
    ("answer", "closed", "saved_name"),
    [
        (QMessageBox.StandardButton.Save, True, "Edited"),
        (QMessageBox.StandardButton.Discard, True, "Original"),
        (QMessageBox.StandardButton.Cancel, False, "Original"),
    ],
)
def test_close_prompts_to_save_discard_or_cancel(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    answer: QMessageBox.StandardButton,
    closed: bool,
    saved_name: str,
) -> None:
    service = ProjectService(ProjectRepository())
    path = tmp_path / "close-test" / "project.json"
    project = service.create_project(path, "Original")
    window = MainWindow(service, project, path)
    window.name_input.setText("Edited")
    prompt = Mock(return_value=answer)
    monkeypatch.setattr(QMessageBox, "question", prompt)

    assert window.close() is closed
    buttons = prompt.call_args.args[3]
    assert buttons & QMessageBox.StandardButton.Save
    assert buttons & QMessageBox.StandardButton.Discard
    assert buttons & QMessageBox.StandardButton.Cancel
    assert service.open_project(path).name == saved_name

    if not closed:
        monkeypatch.setattr(
            QMessageBox,
            "question",
            Mock(return_value=QMessageBox.StandardButton.Discard),
        )
        window.close()


def test_close_save_for_unlocated_project_completes_after_save_as_selection(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository = ProjectRepository()
    service = ProjectService(repository)
    window = MainWindow(service, Project(name="Unlocated project"))
    path = tmp_path / "chosen-location" / "project.json"
    monkeypatch.setattr(
        service,
        "prepare_default_projects_directory",
        lambda: tmp_path,
    )
    monkeypatch.setattr(
        QMessageBox,
        "question",
        Mock(return_value=QMessageBox.StandardButton.Save),
    )
    save_dialog = Mock(return_value=(str(path), "S4MC Project (*.json)"))
    monkeypatch.setattr(QFileDialog, "getSaveFileName", save_dialog)
    window.name_input.setText("Saved on close")

    assert window.close()
    save_dialog.assert_called_once()
    assert repository.open(path).name == "Saved on close"


def test_workspace_navigation_shows_project_and_empty_elements_state(
    tmp_path: Path,
) -> None:
    service = ProjectService(ProjectRepository())
    path = tmp_path / "project" / "project.json"
    project = service.create_project(path, "Empty project", "Project description")
    window = MainWindow(service, project, path)

    assert [window.navigation.item(index).text() for index in range(2)] == [
        "Projects",
        "Elements",
    ]
    assert window.workspace_pages.currentIndex() == 0
    assert window.project_name_label.text() == "Empty project"
    assert "Project description" in window.project_description_label.text()
    details = window.project_details.text()
    assert str(path) in details
    assert project.created_at.isoformat(timespec="seconds") in details
    assert project.updated_at.isoformat(timespec="seconds") in details

    window.navigation.setCurrentRow(1)

    assert window.workspace_pages.currentIndex() == 1
    assert window.elements_list.count() == 0
    assert not window.elements_empty_label.isHidden()
    assert "No elements" in window.elements_empty_label.text()
    window.close()


def test_empty_startup_has_no_project_or_fictitious_elements() -> None:
    window = MainWindow(ProjectService(ProjectRepository()))

    assert window.project_name_label.text() == "No project open"
    assert not window.save_button.isEnabled()
    assert window.elements_list.count() == 0
    assert "Open or create" in window.elements_empty_label.text()
    window.close()


def test_elements_page_lists_legacy_entries_without_losing_them() -> None:
    project = Project(
        name="Project with stored entries",
        elements=[
            LegacyElement(legacy_data={"old": "first"}),
            LegacyElement(legacy_data={"old": "second"}),
        ],
    )
    window = MainWindow(ProjectService(ProjectRepository()), project)
    window.navigation.setCurrentRow(1)

    assert window.elements_list.count() == 2
    assert window.elements_list.item(0).text() == "Legacy element (preserved)"
    assert window.elements_list.item(1).text() == "Legacy element (preserved)"
    assert window.elements_empty_label.isHidden()
    window.close()


def test_trait_can_be_created_edited_saved_and_reopened(
    tmp_path: Path,
) -> None:
    repository = ProjectRepository()
    service = ProjectService(repository)
    path = tmp_path / "traits" / "project.json"
    project = service.create_project(path, "Trait project")
    window = MainWindow(service, project, path)
    window.navigation.setCurrentRow(1)

    window.add_trait_action.trigger()

    assert window.elements_list.count() == 1
    trait = window._project.elements[0]
    assert isinstance(trait, Trait)
    assert (
        window.element_editor_stack.currentWidget()
        is window._trait_editors[trait.element_id]
    )

    editor = window._trait_editors[trait.element_id]
    editor.name_input.setText("Savant")
    editor.internal_name_input.setText("trait_Savant")
    editor.description_input.setPlainText("A verified sample Trait")
    editor._add_localization_row()
    locale_combo = editor.localization_table.cellWidget(0, 0)
    assert isinstance(locale_combo, QComboBox)
    locale_combo.setCurrentIndex(locale_combo.findData("en_US"))
    editor.localization_table.item(0, 1).setText("Savant")
    editor.localization_table.item(0, 2).setText("Localized description")

    assert editor.save_trait_button.isEnabled()
    assert window._project.elements[0].name == "New Trait"
    assert "Unsaved" in editor.trait_status_label.text()
    window.navigation.setCurrentRow(0)
    window.navigation.setCurrentRow(1)
    assert editor.name_input.text() == "Savant"
    assert window.save_button.isEnabled()
    editor.save_trait_button.click()

    committed_trait = window._project.elements[0]
    assert isinstance(committed_trait, Trait)
    assert committed_trait.name == "Savant"
    assert "Save Project" in editor.trait_status_label.text()
    assert window.save_button.isEnabled()
    window.save_button.click()

    reopened = service.open_project(path)
    saved_trait = reopened.elements[0]
    assert isinstance(saved_trait, Trait)
    assert saved_trait.name == "Savant"
    assert saved_trait.internal_name == "trait_Savant"
    assert saved_trait.localizations["en_US"].description == "Localized description"
    assert not window.save_button.isEnabled()
    window.close()


def test_switching_between_traits_preserves_unsaved_editor_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = ProjectService(ProjectRepository())
    project = Project(name="Project")
    trait_service = TraitService()
    project, first = trait_service.add_trait(project)
    project, second = trait_service.add_trait(project)
    window = MainWindow(service, project, trait_service=trait_service)
    window.navigation.setCurrentRow(1)

    first_editor = window._trait_editors[first.element_id]
    first_editor.name_input.setText("Edited before switching")
    window.elements_list.setCurrentRow(1)
    window.elements_list.setCurrentRow(0)

    assert window.element_editor_stack.currentWidget() is first_editor
    assert first_editor.name_input.text() == "Edited before switching"
    assert isinstance(window._project.elements[0], Trait)
    assert window._project.elements[0].name == "New Trait"
    assert window._trait_drafts[first.element_id].name == "Edited before switching"
    assert second.element_id != first.element_id
    first_editor.save_trait_button.click()
    assert window._project.elements[0].name == "Edited before switching"
    monkeypatch.setattr(
        QMessageBox,
        "question",
        Mock(return_value=QMessageBox.StandardButton.Discard),
    )
    window.close()


def test_trait_deletion_requires_confirmation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = ProjectService(ProjectRepository())
    path = tmp_path / "delete" / "project.json"
    project = service.create_project(path, "Project")
    project, trait = TraitService().add_trait(project)
    project = service.save_project(path, project)
    window = MainWindow(service, project, path)
    assert isinstance(trait, Trait)
    monkeypatch.setattr(
        QMessageBox,
        "question",
        Mock(return_value=QMessageBox.StandardButton.Yes),
    )

    window._trait_editors[trait.element_id]._request_delete()

    assert window._project.elements == []
    assert window.save_button.isEnabled()
    monkeypatch.setattr(
        QMessageBox,
        "question",
        Mock(return_value=QMessageBox.StandardButton.Discard),
    )
    window.close()


def test_unsaved_trait_is_saved_when_closing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = ProjectService(ProjectRepository())
    path = tmp_path / "close-trait" / "project.json"
    project = service.create_project(path, "Project")
    window = MainWindow(service, project, path)
    window._add_trait()
    monkeypatch.setattr(
        QMessageBox,
        "question",
        Mock(return_value=QMessageBox.StandardButton.Save),
    )

    assert window.close()
    saved = service.open_project(path)
    assert len(saved.elements) == 1
    assert isinstance(saved.elements[0], Trait)


def test_trait_icon_is_copied_into_project_and_invalid_images_are_rejected(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_path = tmp_path / "project" / "project.json"
    ProjectRepository().create(project_path, "Icon project")
    trait = Trait(name="Icon test", internal_name="icon_test")
    editor = TraitEditor(trait, project_path=project_path)
    image_path = tmp_path / "icon.png"
    image = QImage(2, 2, QImage.Format.Format_RGB32)
    assert image.save(str(image_path))
    monkeypatch.setattr(
        QFileDialog,
        "getOpenFileName",
        Mock(return_value=(str(image_path), "Images")),
    )

    editor._choose_icon()

    assert editor.trait.icon_path is not None
    assert editor.trait.icon_path.startswith("assets/icons/")
    assert (project_path.parent / editor.trait.icon_path).is_file()
    assert image_path.is_file()
    assert editor.save_trait_button.isEnabled()

    invalid_path = tmp_path / "not-an-image.png"
    invalid_path.write_text("not an image", encoding="utf-8")
    monkeypatch.setattr(
        QFileDialog,
        "getOpenFileName",
        Mock(return_value=(str(invalid_path), "Images")),
    )
    warning = Mock()
    monkeypatch.setattr("presentation.trait_editor.show_error_message", warning)

    editor._choose_icon()

    assert editor.trait.icon_path is not None
    warning.assert_called_once()


def test_catalog_icon_selection_saves_separate_reference_without_copying(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = ProjectService(ProjectRepository())
    path = tmp_path / "catalog-trait" / "project.json"
    project = service.create_project(path, "Catalog project")
    window = MainWindow(service, project, path)
    window._add_trait()
    element_id = window._project.elements[0].element_id
    preview = tmp_path / "catalog-preview.png"
    record = IconCatalogRecord(
        record_id=UUID("1b671a64-fdf6-49e1-a594-150726b2615b"),
        name="Catalog icon",
        pack_identifier="BaseGame",
        resource_key=GameResourceKey(
            type=0x2F7D0004,
            group=0,
            instance=0xFFFFFFFFFFFFFFFF,
        ),
        width=64,
        height=64,
        source_id=UUID("b7e52046-a043-4237-81ce-d22f5478f21c"),
        image_cache_key="a" * 64,
        thumbnail_cache_key="b" * 64,
    )

    class FakeCatalogService:
        def image_path(self, _record: IconCatalogRecord) -> Path:
            return preview

    class FakeDialog:
        DialogCode = QDialog.DialogCode

        def __init__(self, _service: FakeCatalogService, _parent: MainWindow) -> None:
            self.selected_record = record

        def exec(self) -> QDialog.DialogCode:
            return QDialog.DialogCode.Accepted

    window._icon_catalog_service = FakeCatalogService()
    monkeypatch.setattr("presentation.main_window.IconBrowserDialog", FakeDialog)
    window._choose_catalog_icon(element_id)

    editor = window._trait_editors[element_id]
    assert editor.trait.icon_path is None
    assert editor.trait.resource_key is None
    assert editor.trait.icon_catalog_reference is not None
    assert editor.trait.icon_catalog_reference.resource_key.instance == (
        0xFFFFFFFFFFFFFFFF
    )
    assert editor.trait.icon_catalog_reference.source_id == record.source_id
    assert not preview.exists()
    editor.save_trait_button.click()
    window.save_button.click()

    reopened = service.open_project(path)
    saved_trait = reopened.elements[0]
    assert isinstance(saved_trait, Trait)
    assert saved_trait.icon_catalog_reference == editor.trait.icon_catalog_reference
    assert saved_trait.resource_key is None
    assert not preview.exists()
    window.close()


def test_project_summary_tracks_trait_creation_edits_and_removal(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = ProjectService(ProjectRepository())
    path = tmp_path / "summary" / "project.json"
    project = service.create_project(path, "Summary project")
    window = MainWindow(service, project, path)
    window._add_trait()
    element_id = window._project.elements[0].element_id

    assert window.project_element_counts.text() == "Traits: 1 · Buffs: 0 · Other: 0"
    assert "Trait · New Trait" in window.project_elements_summary.toPlainText()

    editor = window._trait_editors[element_id]
    editor.name_input.setText("Renamed")
    assert "Trait · Renamed" in window.project_elements_summary.toPlainText()
    editor.save_trait_button.click()
    assert "Trait · Renamed" in window.project_elements_summary.toPlainText()

    monkeypatch.setattr(
        QMessageBox,
        "question",
        Mock(return_value=QMessageBox.StandardButton.Yes),
    )
    window._delete_trait(element_id)
    assert window.project_element_counts.text() == "Traits: 0 · Buffs: 0 · Other: 0"
    assert window.project_elements_summary.toPlainText() == "No project elements yet."
    monkeypatch.setattr(
        QMessageBox,
        "question",
        Mock(return_value=QMessageBox.StandardButton.Discard),
    )
    window.close()


def test_workspace_and_trait_editor_remain_scrollable_at_compact_size(
    tmp_path: Path,
    qt_app: QApplication,
) -> None:
    service = ProjectService(ProjectRepository())
    path = tmp_path / "compact" / "project.json"
    project = service.create_project(path, "Compact project")
    project, trait = TraitService().add_trait(project)
    window = MainWindow(service, project, path)
    window.navigation.setCurrentRow(1)
    editor = window._trait_editors[trait.element_id]
    window.resize(760, 560)
    window.show()
    qt_app.processEvents()

    assert editor.scroll_area.verticalScrollBar().maximum() > 0
    assert editor.save_trait_button.isVisible()
    editor.scroll_area.verticalScrollBar().setValue(
        editor.scroll_area.verticalScrollBar().maximum()
    )
    qt_app.processEvents()
    delete_button_rect = QRect(
        editor.delete_button.mapTo(editor.scroll_area.viewport(), QPoint(0, 0)),
        editor.delete_button.size(),
    )
    assert editor.scroll_area.viewport().rect().contains(delete_button_rect)
    assert window.projects_scroll_area.widgetResizable()
    window.close()


def test_localization_dropdown_preserves_unverified_existing_locale() -> None:
    trait = Trait(
        name="Localized",
        internal_name="localized",
        localizations={"fr_FR": {"name": "Nom", "description": "Description"}},
    )
    editor = TraitEditor(trait)
    combo = editor.localization_table.cellWidget(0, 0)
    assert isinstance(combo, QComboBox)

    assert combo.currentData() == "fr_FR"
    assert "Unverified existing locale (fr_FR)" == combo.currentText()
    emitted: list[Trait] = []
    editor.trait_changed.connect(emitted.append)
    editor.name_input.setText("Changed")

    assert emitted[-1].localizations["fr_FR"].name == "Nom"
    assert [locale.code for locale in VERIFIED_GAME_LOCALES] == ["en_US", "ru_RU"]


def test_invalid_trait_input_cannot_be_silently_discarded_by_save_on_close(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = ProjectService(ProjectRepository())
    path = tmp_path / "invalid-draft" / "project.json"
    project = service.create_project(path, "Project")
    window = MainWindow(service, project, path)
    window._add_trait()
    editor = next(iter(window._trait_editors.values()))
    editor._add_localization_row()
    first_locale = editor.localization_table.cellWidget(0, 0)
    assert isinstance(first_locale, QComboBox)
    first_locale.setCurrentIndex(first_locale.findData("en_US"))
    editor._add_localization_row()
    second_locale = editor.localization_table.cellWidget(1, 0)
    assert isinstance(second_locale, QComboBox)
    second_locale.setCurrentIndex(second_locale.findData("en_US"))
    editor.name_input.setText("Unsaved name")
    image_path = tmp_path / "icon.png"
    image = QImage(2, 2, QImage.Format.Format_RGB32)
    assert image.save(str(image_path))
    monkeypatch.setattr(
        QFileDialog,
        "getOpenFileName",
        Mock(return_value=(str(image_path), "Images")),
    )
    editor._choose_icon()

    assert editor.has_invalid_input
    assert not editor.save_trait_button.isEnabled()
    assert window.save_button.isEnabled()
    assert editor.name_input.text() == "Unsaved name"
    assert first_locale.currentData() == second_locale.currentData() == "en_US"
    assert editor.trait.icon_path is not None
    monkeypatch.setattr(
        "presentation.main_window.show_error_message",
        Mock(),
    )
    monkeypatch.setattr(
        QMessageBox,
        "question",
        Mock(return_value=QMessageBox.StandardButton.Save),
    )
    assert not window.close()
    assert editor.has_invalid_input

    monkeypatch.setattr(
        QMessageBox,
        "question",
        Mock(return_value=QMessageBox.StandardButton.Discard),
    )
    assert window.close()


def test_input_copy_and_full_error_copy_are_available(qt_app: QApplication) -> None:
    editor = TraitEditor(Trait(name="Copy text", internal_name="copy_text"))
    editor.name_input.selectAll()
    editor.name_input.copy()

    assert qt_app.clipboard().text() == "Copy text"
    dialog = CopyableMessageBox(
        "Error",
        "Complete error detail\nwith a second line",
    )
    dialog.copy_button.click()

    assert qt_app.clipboard().text() == "Complete error detail\nwith a second line"


def test_standard_copy_shortcuts_work_in_text_fields_and_info_labels(
    tmp_path: Path,
    qt_app: QApplication,
) -> None:
    service = ProjectService(ProjectRepository())
    path = tmp_path / "copyable" / "project.json"
    project = service.create_project(path, "Copyable project")
    window = MainWindow(service, project, path)
    window.navigation.setCurrentRow(1)
    window._add_trait()
    editor = next(iter(window._trait_editors.values()))
    window.show()
    qt_app.processEvents()
    expected_flags = (
        Qt.TextInteractionFlag.TextSelectableByMouse
        | Qt.TextInteractionFlag.TextSelectableByKeyboard
    )

    for label in window.findChildren(QLabel):
        assert label.textInteractionFlags() & expected_flags == expected_flags
    for label in editor.findChildren(QLabel):
        assert label.textInteractionFlags() & expected_flags == expected_flags

    editor.name_input.setText("Select, copy, and paste")
    editor.name_input.setFocus()
    QTest.keySequence(editor.name_input, QKeySequence.StandardKey.SelectAll)
    assert editor.name_input.selectedText() == "Select, copy, and paste"
    QTest.keySequence(editor.name_input, QKeySequence.StandardKey.Copy)
    assert qt_app.clipboard().text() == "Select, copy, and paste"
    qt_app.clipboard().setText("Pasted with Command-V")
    QTest.keySequence(editor.name_input, QKeySequence.StandardKey.SelectAll)
    QTest.keySequence(editor.name_input, QKeySequence.StandardKey.Paste)
    assert editor.name_input.text() == "Pasted with Command-V"
    editor.description_input.setPlainText("Plain text selection")
    editor.description_input.setFocus()
    QTest.keySequence(editor.description_input, QKeySequence.StandardKey.SelectAll)
    QTest.keySequence(editor.description_input, QKeySequence.StandardKey.Copy)
    assert qt_app.clipboard().text() == "Plain text selection"
    window._save_project()
    window.close()


def test_opening_legacy_absolute_icons_warns_and_preserves_paths(
    tmp_path: Path,
) -> None:
    repository = ProjectRepository()
    service = ProjectService(repository)
    path = tmp_path / "legacy-icons" / "project.json"
    existing_image = tmp_path / "outside.png"
    image = QImage(2, 2, QImage.Format.Format_RGB32)
    assert image.save(str(existing_image))
    missing_image = tmp_path / "missing.png"
    project = Project(
        name="Legacy icons",
        elements=[
            Trait(
                name="Available external image",
                internal_name="available",
                icon_path=str(existing_image),
            ),
            Trait(
                name="Missing external image",
                internal_name="missing",
                icon_path=str(missing_image),
            ),
        ],
    )
    repository.save(path, project)
    reopened = service.open_project(path)
    window = MainWindow(service, reopened, path)
    window.navigation.setCurrentRow(1)

    available, missing = [
        window._trait_editors[element.element_id]
        for element in reopened.elements
        if isinstance(element, Trait)
    ]
    assert "legacy image remains at an external absolute path" in (
        available.icon_status_label.text()
    )
    assert "unavailable at its saved absolute path" in (
        missing.icon_status_label.text()
    )
    assert available.trait.icon_path == str(existing_image)
    assert missing.trait.icon_path == str(missing_image)
    window.close()
