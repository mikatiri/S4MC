import os
from collections.abc import Generator
from pathlib import Path
from unittest.mock import Mock

import pytest
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QInputDialog,
    QMessageBox,
)

from application.project_service import ProjectService
from domain.project import Project
from presentation.main_window import MainWindow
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


def test_elements_page_lists_only_existing_project_entries() -> None:
    project = Project(name="Project with stored entries", elements=[{}, {}])
    window = MainWindow(ProjectService(ProjectRepository()), project)
    window.navigation.setCurrentRow(1)

    assert window.elements_list.count() == 2
    assert window.elements_list.item(0).text() == "Element 1"
    assert window.elements_list.item(1).text() == "Element 2"
    assert window.elements_empty_label.isHidden()
    window.close()
