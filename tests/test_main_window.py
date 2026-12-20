import os
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QFileDialog, QInputDialog, QMessageBox

from application.project_service import ProjectService
from presentation.main_window import MainWindow
from storage.project_repository import ProjectRepository


@pytest.fixture(scope="module")
def qt_app() -> QApplication:
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    application = QApplication.instance() or QApplication([])
    yield application


def test_window_create_edit_save_and_reopen(
    qt_app: QApplication,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = tmp_path / "workspace" / "project.json"
    monkeypatch.setattr(
        QFileDialog,
        "getSaveFileName",
        lambda *args: (str(path), "S4MC Project (*.json)"),
    )
    monkeypatch.setattr(
        QInputDialog,
        "getText",
        lambda *args: ("First project", True),
    )
    service = ProjectService(ProjectRepository())
    window = MainWindow(service)
    window._new_project()

    assert path.exists()
    assert window.name_input.text() == "First project"
    assert "Saved" in window.message_label.text()

    window.name_input.setText("Renamed project")
    assert "Unsaved" in window.message_label.text()
    window._save_project()
    assert ProjectRepository().open(path).name == "Renamed project"

    monkeypatch.setattr(
        QFileDialog,
        "getOpenFileName",
        lambda *args: (str(path), "S4MC Project (*.json)"),
    )
    window.name_input.setText("Unsaved replacement")
    monkeypatch.setattr(
        QMessageBox,
        "question",
        lambda *args, **kwargs: QMessageBox.StandardButton.Discard,
    )
    window._open_project()
    assert window.name_input.text() == "Renamed project"
    window.close()
