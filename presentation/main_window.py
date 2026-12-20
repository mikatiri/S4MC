"""Main S4MC project window."""

from pathlib import Path

from pydantic import ValidationError
from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QCloseEvent, QKeySequence
from PySide6.QtWidgets import (
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QStackedWidget,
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

        header = QHBoxLayout()
        self.project_heading = QLabel("No project open")
        self.project_heading.setObjectName("projectHeading")
        header.addWidget(self.project_heading)
        header.addStretch(1)
        self.save_button = QPushButton("Save")
        self.save_button.setObjectName("saveButton")
        self.save_button.clicked.connect(self._save_project)
        header.addWidget(self.save_button)
        root_layout.addLayout(header)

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
        self.navigation.addItems(["Projects", "Elements"])
        self.navigation.setCurrentRow(0)
        self.navigation.currentRowChanged.connect(self._show_workspace_page)
        layout.addWidget(self.navigation, 1)

        self.new_button = QPushButton("New Project")
        self.new_button.clicked.connect(self._new_project)
        self.open_button = QPushButton("Open Project")
        self.open_button.clicked.connect(self._open_project)
        layout.addWidget(self.new_button)
        layout.addWidget(self.open_button)
        return panel

    def _build_workspace(self) -> QWidget:
        self.workspace_pages = QStackedWidget()

        projects_panel = QWidget()
        projects_panel.setObjectName("workPanel")
        projects_layout = QVBoxLayout(projects_panel)
        projects_title = QLabel("Project")
        projects_title.setStyleSheet("font-size: 24px; font-weight: 600;")
        projects_layout.addWidget(projects_title)
        self.project_name_label = QLabel("No project open")
        self.project_name_label.setStyleSheet("font-size: 18px; font-weight: 500;")
        projects_layout.addWidget(self.project_name_label)
        self.project_description_label = QLabel(
            "Create or open a project to see its details."
        )
        self.project_description_label.setWordWrap(True)
        self.project_description_label.setProperty("role", "muted")
        projects_layout.addWidget(self.project_description_label)
        self.project_details = QLabel("")
        self.project_details.setWordWrap(True)
        projects_layout.addWidget(self.project_details)
        projects_layout.addStretch(1)
        self.workspace_pages.addWidget(projects_panel)

        elements_panel = QWidget()
        elements_panel.setObjectName("workPanel")
        elements_layout = QVBoxLayout(elements_panel)
        elements_title = QLabel("Elements")
        elements_title.setStyleSheet("font-size: 24px; font-weight: 600;")
        elements_layout.addWidget(elements_title)
        self.elements_empty_label = QLabel(
            "Open or create a project to view its elements."
        )
        self.elements_empty_label.setWordWrap(True)
        self.elements_empty_label.setProperty("role", "muted")
        elements_layout.addWidget(self.elements_empty_label)
        self.elements_list = QListWidget()
        self.elements_list.setVisible(False)
        elements_layout.addWidget(self.elements_list, 1)
        self.workspace_pages.addWidget(elements_panel)
        return self.workspace_pages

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
        self.save_action = QAction("Save", self)
        self.save_action.setShortcut(QKeySequence(QKeySequence.StandardKey.Save))
        self.save_action.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
        self.save_action.triggered.connect(self._save_project)
        self.addAction(self.save_action)
        file_menu.addAction(self.save_action)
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
        self.save_as_action.setEnabled(has_project)

        if project is None:
            self.name_input.clear()
            self.description_input.clear()
            self.project_heading.setText("No project open")
            self.project_name_label.setText("No project open")
            self.project_description_label.setText(
                "Create or open a project to see its details."
            )
            self.project_details.clear()
            self.elements_list.clear()
            self.elements_list.setVisible(False)
            self.elements_empty_label.setText(
                "Open or create a project to view its elements."
            )
            self.elements_empty_label.setVisible(True)
            self.message_label.setText("Ready")
        else:
            self.name_input.setText(project.name)
            self.description_input.setPlainText(project.description)
            self.project_heading.setText(project.name)
            self.project_name_label.setText(project.name)
            self.project_description_label.setText(
                project.description or "This project does not have a description."
            )
            self.project_details.setText(
                f"Project file: {path}\n"
                f"Created: {project.created_at.isoformat(timespec='seconds')}\n"
                f"Last modified: {project.updated_at.isoformat(timespec='seconds')}"
            )
            self.elements_list.clear()
            self.elements_list.addItems(
                [
                    f"Element {index}"
                    for index, _ in enumerate(project.elements, start=1)
                ]
            )
            has_elements = bool(project.elements)
            self.elements_list.setVisible(has_elements)
            self.elements_empty_label.setText(
                "No elements have been created in this project yet."
            )
            self.elements_empty_label.setVisible(not has_elements)
            self.message_label.setText(f"Saved · {path}")
        self._loading = False
        self._refresh_save_state()

    def _update_title(self) -> None:
        name = self._project.name if self._project else "No project"
        state = " *" if self._is_dirty() else ""
        self.setWindowTitle(f"{name}{state} — S4MC")

    def _refresh_save_state(self) -> None:
        can_save = self._project is not None and self._is_dirty()
        self.save_action.setEnabled(can_save)
        self.save_button.setEnabled(can_save)
        self._update_title()

    def _show_workspace_page(self, page: int) -> None:
        if 0 <= page < self.workspace_pages.count():
            self.workspace_pages.setCurrentIndex(page)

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
        name = self.name_input.text() or "Untitled project"
        description = (
            self.description_input.toPlainText()
            or "This project does not have a description."
        )
        self.project_heading.setText(name)
        self.project_name_label.setText(name)
        self.project_description_label.setText(description)
        self.message_label.setText(
            "Unsaved changes" if self._is_dirty() else "No unsaved changes"
        )
        self._refresh_save_state()

    def _confirm_unsaved_changes(self) -> bool:
        if not self._is_dirty():
            return True
        answer = QMessageBox.question(
            self,
            "Unsaved changes",
            "Save changes before continuing?",
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Save,
        )
        if answer == QMessageBox.StandardButton.Save:
            self._save_project()
            return not self._is_dirty()
        return answer == QMessageBox.StandardButton.Discard

    def _new_project(self) -> None:
        if not self._confirm_unsaved_changes():
            return
        name, accepted = QInputDialog.getText(self, "New Project", "Project name:")
        if not accepted:
            return
        try:
            default_directory = (
                self._project_service.prepare_default_projects_directory()
            )
        except ProjectRepositoryError as error:
            self.message_label.setText(f"Could not prepare projects folder: {error}")
            return
        selected_directory = QFileDialog.getExistingDirectory(
            self,
            "Choose Projects Directory",
            str(default_directory),
            QFileDialog.Option.ShowDirsOnly,
        )
        if not selected_directory:
            return
        try:
            project, project_path = self._project_service.create_project_in_directory(
                Path(selected_directory), name.strip()
            )
        except (ProjectRepositoryError, ValidationError) as error:
            self.message_label.setText(f"Could not create project: {error}")
            return
        self._set_project(project, project_path)
        self.navigation.setCurrentRow(0)

    def _open_project(self) -> None:
        if not self._confirm_unsaved_changes():
            return
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Open Project",
            str(Path.home()),
            "S4MC Project (*.json);;All Files (*)",
        )
        if not file_path:
            return
        try:
            project = self._project_service.open_project(Path(file_path))
        except ProjectRepositoryError as error:
            self.message_label.setText(f"Could not open project: {error}")
            return
        self._set_project(project, Path(file_path))
        self.navigation.setCurrentRow(0)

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
        if self._project is None:
            self.message_label.setText("Create or open a project before saving.")
            return
        if not self._is_dirty():
            self.message_label.setText("No unsaved changes")
            return
        if self._project_path is None:
            self._save_as()
            return
        self._save_to(self._project_path)

    def _save_as(self) -> None:
        if self._project is None:
            self.message_label.setText("Create or open a project before saving.")
            return
        if self._project_path is None:
            try:
                default_directory = (
                    self._project_service.prepare_default_projects_directory()
                )
            except ProjectRepositoryError as error:
                self.message_label.setText(
                    f"Could not prepare projects folder: {error}"
                )
                return
            default_path = default_directory / "project.json"
        else:
            default_path = self._project_path
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Save Project As",
            str(default_path),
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
        if self._confirm_unsaved_changes():
            event.accept()
        else:
            event.ignore()
