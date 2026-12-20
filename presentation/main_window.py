"""Main S4MC project window."""

from pathlib import Path

from pydantic import ValidationError
from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QFileDialog,
    QFormLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from application.project_service import ProjectService
from domain.project import Project
from storage.project_repository import ProjectRepositoryError


class MainWindow(QMainWindow):
    def __init__(
        self,
        project_service: ProjectService,
        project: Project | None = None,
        project_path: Path | None = None,
    ) -> None:
        super().__init__()
        self._project_service = project_service
        self._project: Project | None = None
        self._project_path: Path | None = None
        self._loading = False

        self.setWindowTitle("S4MC")
        self.resize(1120, 720)
        self._build_ui()
        self._build_menu()
        self._set_project(project, project_path)

    def _build_ui(self) -> None:
        root = QWidget()
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(18, 14, 18, 14)
        root_layout.setSpacing(12)

        self.project_heading = QLabel("No project open")
        self.project_heading.setObjectName("projectHeading")
        root_layout.addWidget(self.project_heading)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self._build_navigation())
        splitter.addWidget(self._build_workspace())
        splitter.addWidget(self._build_properties())
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setStretchFactor(2, 0)
        splitter.setSizes([180, 640, 280])
        root_layout.addWidget(splitter, 1)

        self.message_label = QLabel("Ready")
        self.message_label.setObjectName("messagePanel")
        self.message_label.setWordWrap(True)
        root_layout.addWidget(self.message_label)

        self.setCentralWidget(root)
        self.setStyleSheet(
            """
            QMainWindow, QWidget { background: #f4f6fa; color: #20283a; }
            #projectHeading { font-size: 20px; font-weight: 600; padding: 4px; }
            #sidePanel, #workPanel, #propertyPanel {
                background: #ffffff; border: 1px solid #dfe4ee; border-radius: 8px;
            }
            #messagePanel {
                background: #e9edf5; border-radius: 6px; padding: 8px 12px;
                color: #39445a;
            }
            QLabel[role="muted"] { color: #69758b; }
            QPushButton { padding: 7px 12px; }
            QLineEdit, QPlainTextEdit {
                background: #ffffff; border: 1px solid #cbd3e1; border-radius: 4px;
                padding: 6px;
            }
            QListWidget { border: 0; background: transparent; }
            """
        )

    def _build_navigation(self) -> QWidget:
        panel = QWidget()
        panel.setObjectName("sidePanel")
        panel.setMinimumWidth(160)
        layout = QVBoxLayout(panel)
        title = QLabel("WORKSPACE")
        title.setProperty("role", "muted")
        layout.addWidget(title)

        self.navigation = QListWidget()
        self.navigation.addItems(["Project", "Elements"])
        self.navigation.setCurrentRow(0)
        layout.addWidget(self.navigation, 1)

        self.new_button = QPushButton("New Project")
        self.new_button.clicked.connect(self._new_project)
        self.open_button = QPushButton("Open Project")
        self.open_button.clicked.connect(self._open_project)
        layout.addWidget(self.new_button)
        layout.addWidget(self.open_button)
        return panel

    def _build_workspace(self) -> QWidget:
        panel = QWidget()
        panel.setObjectName("workPanel")
        layout = QVBoxLayout(panel)
        self.workspace_title = QLabel("Welcome to S4MC")
        self.workspace_title.setStyleSheet("font-size: 24px; font-weight: 600;")
        layout.addWidget(self.workspace_title)

        self.workspace_description = QLabel(
            "Create or open a project to begin. Projects are portable JSON files."
        )
        self.workspace_description.setWordWrap(True)
        self.workspace_description.setProperty("role", "muted")
        layout.addWidget(self.workspace_description)

        self.project_details = QLabel("")
        self.project_details.setWordWrap(True)
        layout.addWidget(self.project_details)
        layout.addStretch(1)
        return panel

    def _build_properties(self) -> QWidget:
        panel = QWidget()
        panel.setObjectName("propertyPanel")
        panel.setMinimumWidth(250)
        layout = QVBoxLayout(panel)
        title = QLabel("Properties")
        title.setStyleSheet("font-size: 16px; font-weight: 600;")
        layout.addWidget(title)

        form = QFormLayout()
        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("Project name")
        self.description_input = QPlainTextEdit()
        self.description_input.setPlaceholderText("Description")
        self.description_input.setMaximumHeight(150)
        form.addRow("Name", self.name_input)
        form.addRow("Description", self.description_input)
        layout.addLayout(form)
        layout.addStretch(1)

        self.name_input.textChanged.connect(self._mark_dirty)
        self.description_input.textChanged.connect(self._mark_dirty)
        return panel

    def _build_menu(self) -> None:
        file_menu = self.menuBar().addMenu("&File")
        new_action = file_menu.addAction("New Project…")
        new_action.setShortcut("Ctrl+N")
        new_action.triggered.connect(self._new_project)
        open_action = file_menu.addAction("Open Project…")
        open_action.setShortcut("Ctrl+O")
        open_action.triggered.connect(self._open_project)
        self.save_action = file_menu.addAction("Save")
        self.save_action.setShortcut("Ctrl+S")
        self.save_action.triggered.connect(self._save_project)
        self.save_as_action = file_menu.addAction("Save As…")
        self.save_as_action.triggered.connect(self._save_as)
        file_menu.addSeparator()
        exit_action = file_menu.addAction("Exit")
        exit_action.triggered.connect(self.close)

    def _set_project(self, project: Project | None, path: Path | None) -> None:
        self._loading = True
        self._project = project
        self._project_path = path
        has_project = project is not None
        self.name_input.setEnabled(has_project)
        self.description_input.setEnabled(has_project)
        self.save_action.setEnabled(has_project)
        self.save_as_action.setEnabled(has_project)

        if project is None:
            self.name_input.clear()
            self.description_input.clear()
            self.project_heading.setText("No project open")
            self.workspace_title.setText("Welcome to S4MC")
            self.workspace_description.setText(
                "Create or open a project to begin. Projects are portable JSON files."
            )
            self.project_details.clear()
            self.message_label.setText("Ready")
        else:
            self.name_input.setText(project.name)
            self.description_input.setPlainText(project.description)
            self.project_heading.setText(project.name)
            self.workspace_title.setText(project.name)
            self.workspace_description.setText(
                project.description or "This project does not have a description yet."
            )
            self.project_details.setText(
                f"Project ID: {project.project_id}\n"
                f"Schema version: {project.schema_version}\n"
                f"Elements: {len(project.elements)}\n"
                f"File: {path}"
            )
            self.message_label.setText(f"Saved · {path}")
        self._loading = False
        self._update_title()

    def _update_title(self) -> None:
        name = self._project.name if self._project else "No project"
        state = " *" if self._is_dirty() else ""
        self.setWindowTitle(f"{name}{state} — S4MC")

    def _is_dirty(self) -> bool:
        if self._project is None:
            return False
        return (
            self.name_input.text() != self._project.name
            or self.description_input.toPlainText() != self._project.description
        )

    def _mark_dirty(self) -> None:
        if self._loading or self._project is None:
            return
        self.project_heading.setText(self.name_input.text() or "Untitled project")
        self.message_label.setText("Unsaved changes")
        self._update_title()

    def _confirm_discard_changes(self) -> bool:
        if not self._is_dirty():
            return True
        answer = QMessageBox.question(
            self,
            "Unsaved changes",
            "Discard unsaved changes?",
            QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        return answer == QMessageBox.StandardButton.Discard

    def _new_project(self) -> None:
        if not self._confirm_discard_changes():
            return
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Create Project", "project.json", "S4MC Project (*.json)"
        )
        if not file_path:
            return
        name, accepted = QInputDialog.getText(self, "New Project", "Project name:")
        if not accepted:
            return
        try:
            project = self._project_service.create_project(
                Path(file_path), name.strip()
            )
        except (ProjectRepositoryError, ValidationError) as error:
            self.message_label.setText(f"Could not create project: {error}")
            return
        self._set_project(project, Path(file_path))

    def _open_project(self) -> None:
        if not self._confirm_discard_changes():
            return
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Open Project", "", "S4MC Project (*.json);;All Files (*)"
        )
        if not file_path:
            return
        try:
            project = self._project_service.open_project(Path(file_path))
        except ProjectRepositoryError as error:
            self.message_label.setText(f"Could not open project: {error}")
            return
        self._set_project(project, Path(file_path))

    def _current_project_with_edits(self) -> Project:
        if self._project is None:
            raise ProjectRepositoryError("There is no project to save")
        return Project.model_validate(
            {
                **self._project.model_dump(),
                "name": self.name_input.text(),
                "description": self.description_input.toPlainText(),
            }
        )

    def _save_project(self) -> None:
        if self._project is None or self._project_path is None:
            self._save_as()
            return
        self._save_to(self._project_path)

    def _save_as(self) -> None:
        if self._project is None:
            self.message_label.setText("Create or open a project before saving.")
            return
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Save Project As",
            str(self._project_path or Path("project.json")),
            "S4MC Project (*.json)",
        )
        if file_path:
            self._save_to(Path(file_path))

    def _save_to(self, path: Path) -> None:
        try:
            edited_project = self._current_project_with_edits()
            saved_project = self._project_service.save_project(path, edited_project)
        except (ProjectRepositoryError, ValidationError) as error:
            self.message_label.setText(f"Could not save project: {error}")
            return
        self._set_project(saved_project, path)

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._confirm_discard_changes():
            event.accept()
        else:
            event.ignore()
