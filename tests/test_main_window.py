import os
from collections.abc import Generator
from pathlib import Path
from unittest.mock import Mock

import pytest
from PySide6.QtGui import QImage, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QInputDialog,
    QMessageBox,
)

from application.project_service import ProjectService, TraitService
from domain.elements import LegacyElement, Trait
from domain.project import Project
from presentation.main_window import MainWindow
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
    editor.localization_table.item(0, 0).setText("en_US")
    editor.localization_table.item(0, 1).setText("Savant")
    editor.localization_table.item(0, 2).setText("Localized description")

    window.navigation.setCurrentRow(0)
    window.navigation.setCurrentRow(1)
    assert editor.name_input.text() == "Savant"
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
    assert window._project.elements[0].name == "Edited before switching"
    assert second.element_id != first.element_id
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


def test_trait_icon_is_linked_not_copied_and_invalid_images_are_rejected(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    trait = Trait(name="Icon test", internal_name="icon_test")
    editor = TraitEditor(trait)
    image_path = tmp_path / "icon.png"
    image = QImage(2, 2, QImage.Format.Format_RGB32)
    assert image.save(str(image_path))
    monkeypatch.setattr(
        QFileDialog,
        "getOpenFileName",
        Mock(return_value=(str(image_path), "Images")),
    )

    editor._choose_icon()

    assert editor._trait.icon_path == str(image_path.resolve())
    assert list(tmp_path.iterdir()) == [image_path]

    invalid_path = tmp_path / "not-an-image.png"
    invalid_path.write_text("not an image", encoding="utf-8")
    monkeypatch.setattr(
        QFileDialog,
        "getOpenFileName",
        Mock(return_value=(str(invalid_path), "Images")),
    )
    warning = Mock()
    monkeypatch.setattr(QMessageBox, "warning", warning)

    editor._choose_icon()

    assert editor._trait.icon_path == str(image_path.resolve())
    warning.assert_called_once()
