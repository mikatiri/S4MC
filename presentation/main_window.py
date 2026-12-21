"""Main S4MC project window."""

from pathlib import Path
from uuid import UUID

from pydantic import ValidationError
from PySide6.QtCore import Qt, QThread
from PySide6.QtGui import QAction, QCloseEvent, QKeySequence
from PySide6.QtWidgets import (
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from application.icon_catalog_service import IconCatalogService
from application.project_asset_service import ProjectAssetError, ProjectAssetService
from application.project_service import ProjectService, TraitService
from domain.elements import IconCatalogReference, LegacyElement, Trait
from domain.icon_catalog import IconCatalogImportSummary
from domain.project import Project
from presentation.icon_browser import IconBrowserDialog
from presentation.icon_import_worker import IconCatalogImportWorker
from presentation.messages import make_labels_selectable, show_error_message
from presentation.trait_editor import TraitEditor
from storage.icon_catalog_repository import (
    IconCatalogRepository,
    IconCatalogStorageError,
)
from storage.project_repository import ProjectRepositoryError


class MainWindow(QMainWindow):
    def __init__(
        self,
        project_service: ProjectService,
        project: Project | None = None,
        project_path: Path | None = None,
        trait_service: TraitService | None = None,
        icon_catalog_service: IconCatalogService | None = None,
    ) -> None:
        super().__init__()
        self._project_service = project_service
        self._trait_service = trait_service or TraitService()
        self._project_asset_service = ProjectAssetService()
        self._icon_catalog_service = icon_catalog_service
        self._project: Project | None = None
        self._saved_project: Project | None = None
        self._project_path: Path | None = None
        self._trait_drafts: dict[UUID, Trait] = {}
        self._loading = False
        self._trait_editors: dict[UUID, TraitEditor] = {}
        self._icon_import_thread: QThread | None = None
        self._icon_import_worker: IconCatalogImportWorker | None = None

        self.setWindowTitle("S4MC")
        self.setMinimumSize(760, 560)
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
        self.save_button = QPushButton("Save Project")
        self.save_button.setObjectName("saveButton")
        self.save_button.setToolTip(
            "Write all project data, including committed Trait edits, to project.json."
        )
        self.save_button.clicked.connect(self._save_project)
        header.addWidget(self.save_button)
        root_layout.addLayout(header)
        self.export_notice = QLabel(
            "Save Project stores authoring data only. Mod/PACKAGE export is not implemented."
        )
        self.export_notice.setWordWrap(True)
        self.export_notice.setProperty("role", "muted")
        self.export_notice.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
            | Qt.TextInteractionFlag.TextSelectableByKeyboard
        )
        root_layout.addWidget(self.export_notice)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self._build_navigation())
        splitter.addWidget(self._build_workspace())
        splitter.addWidget(self._build_properties())
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setStretchFactor(2, 0)
        splitter.setSizes([150, 560, 240])
        splitter.setCollapsible(0, True)
        splitter.setCollapsible(2, True)
        root_layout.addWidget(splitter, 1)

        self.message_label = QLabel("Ready")
        self.message_label.setObjectName("messagePanel")
        self.message_label.setWordWrap(True)
        self.message_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
            | Qt.TextInteractionFlag.TextSelectableByKeyboard
        )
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
        make_labels_selectable(self)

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
        self.project_description_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
            | Qt.TextInteractionFlag.TextSelectableByKeyboard
        )
        projects_layout.addWidget(self.project_description_label)
        self.project_details = QLabel("")
        self.project_details.setWordWrap(True)
        self.project_details.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
            | Qt.TextInteractionFlag.TextSelectableByKeyboard
        )
        projects_layout.addWidget(self.project_details)
        self.project_element_counts = QLabel("Traits: 0 · Buffs: 0 · Other: 0")
        self.project_element_counts.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
            | Qt.TextInteractionFlag.TextSelectableByKeyboard
        )
        projects_layout.addWidget(self.project_element_counts)
        self.project_elements_summary = QPlainTextEdit()
        self.project_elements_summary.setReadOnly(True)
        self.project_elements_summary.setPlaceholderText("No project elements yet.")
        projects_layout.addWidget(self.project_elements_summary, 1)
        projects_layout.addStretch(1)
        self.projects_scroll_area = QScrollArea()
        self.projects_scroll_area.setWidgetResizable(True)
        self.projects_scroll_area.setWidget(projects_panel)
        self.workspace_pages.addWidget(self.projects_scroll_area)

        elements_panel = QWidget()
        elements_panel.setObjectName("workPanel")
        elements_layout = QVBoxLayout(elements_panel)
        elements_header = QHBoxLayout()
        elements_title = QLabel("Elements")
        elements_title.setStyleSheet("font-size: 24px; font-weight: 600;")
        elements_header.addWidget(elements_title)
        elements_header.addStretch(1)
        self.add_element_button = QPushButton("Add Element")
        self.add_element_menu = QMenu(self.add_element_button)
        self.add_trait_action = self.add_element_menu.addAction("Trait")
        self.add_trait_action.triggered.connect(self._add_trait)
        self.add_element_button.setMenu(self.add_element_menu)
        elements_header.addWidget(self.add_element_button)
        elements_layout.addLayout(elements_header)
        self.elements_empty_label = QLabel(
            "Open or create a project to view its elements."
        )
        self.elements_empty_label.setWordWrap(True)
        self.elements_empty_label.setProperty("role", "muted")
        elements_layout.addWidget(self.elements_empty_label)
        self.elements_content = QWidget()
        elements_content_layout = QHBoxLayout(self.elements_content)
        self.elements_list = QListWidget()
        self.elements_list.setMinimumWidth(150)
        self.elements_list.setVisible(False)
        self.elements_list.currentRowChanged.connect(self._show_selected_element)
        elements_content_layout.addWidget(self.elements_list)
        self.element_editor_stack = QStackedWidget()
        self.element_editor_placeholder = QLabel(
            "Select an element to edit it."
        )
        self.element_editor_placeholder.setWordWrap(True)
        self.element_editor_placeholder.setProperty("role", "muted")
        self.element_editor_stack.addWidget(self.element_editor_placeholder)
        elements_content_layout.addWidget(self.element_editor_stack, 1)
        self.elements_content.setVisible(False)
        elements_layout.addWidget(self.elements_content, 1)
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
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll_area.setWidget(panel)
        return scroll_area

    def _build_menu(self) -> None:
        file_menu = self.menuBar().addMenu("&File")
        new_action = file_menu.addAction("New Project…")
        new_action.setShortcut("Ctrl+N")
        new_action.triggered.connect(self._new_project)
        open_action = file_menu.addAction("Open Project…")
        open_action.setShortcut("Ctrl+O")
        open_action.triggered.connect(self._open_project)
        self.save_action = QAction("Save Project", self)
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

        tools_menu = self.menuBar().addMenu("&Tools")
        self.import_icons_action = tools_menu.addAction("Import Icon Catalog…")
        self.import_icons_action.triggered.connect(self._import_icon_catalog)
        self.browse_icons_action = tools_menu.addAction("Browse Icons…")
        self.browse_icons_action.triggered.connect(self._browse_icon_catalog)

    def _get_icon_catalog_service(self) -> IconCatalogService:
        if self._icon_catalog_service is None:
            repository = IconCatalogRepository.from_default_location()
            self._icon_catalog_service = IconCatalogService(repository)
        return self._icon_catalog_service

    def _import_icon_catalog(self) -> None:
        if self._icon_import_thread is not None:
            return
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Import Icon Catalog",
            str(Path.home()),
            "HTML files (*.html *.htm);;All Files (*)",
        )
        if not file_path:
            return

        thread = QThread(self)
        worker = IconCatalogImportWorker(
            self._get_icon_catalog_service(), Path(file_path)
        )
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.completed.connect(self._icon_import_completed)
        worker.failed.connect(self._icon_import_failed)
        worker.completed.connect(thread.quit)
        worker.failed.connect(thread.quit)
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(self._icon_import_thread_finished)
        self._icon_import_thread = thread
        self._icon_import_worker = worker
        self.import_icons_action.setEnabled(False)
        self.browse_icons_action.setEnabled(False)
        self.message_label.setText("Importing icon catalog…")
        thread.start()

    def _icon_import_completed(self, value: object) -> None:
        if not isinstance(value, IconCatalogImportSummary):
            self._icon_import_failed("Icon catalog import returned an invalid result")
            return
        self.message_label.setText(
            f"Icon catalog imported: {value.records_inserted} added, "
            f"{value.records_updated} updated, {value.records_skipped} skipped "
            f"in {value.elapsed_seconds:.1f}s"
        )

    def _icon_import_failed(self, message: str) -> None:
        self.message_label.setText(f"Icon catalog import failed: {message}")
        show_error_message(self, "Icon Catalog Import Failed", message)

    def _icon_import_thread_finished(self) -> None:
        self._icon_import_thread = None
        self._icon_import_worker = None
        self.import_icons_action.setEnabled(True)
        self.browse_icons_action.setEnabled(True)

    def _browse_icon_catalog(self) -> None:
        try:
            service = self._get_icon_catalog_service()
            # Проверяем, есть ли записи в каталоге
            packs = service.list_packs()
            if not packs:
                show_error_message(
                    self,
                    "Icon Catalog is Empty",
                    "No icon catalog has been imported.\n\n"
                    "Please import an icon catalog first via Tools → Import Icon Catalog…\n\n"
                    "You can export an icon catalog from Sims 4 Studio and import it into S4MC."
                )
                return
            dialog = IconBrowserDialog(service, self)
        except IconCatalogStorageError as error:
            # Добавляем диагностическую информацию
            show_error_message(
                self,
                "Icon Catalog Unavailable",
                f"{error}\n\n"
                f"Database path: {service._repository.database_path}\n"
                f"Cache directory: {service._repository.cache_directory}"
            )
            return
        if dialog.exec() != IconBrowserDialog.DialogCode.Accepted:
            return
        record = dialog.selected_record
        if record is None:
            return
        key = record.resource_key
        self.message_label.setText(
            f"Selected icon {record.name} — "
            f"{key.type:08X}:{key.group:08X}:{key.instance:016X}. "
            "The selection has not been applied to a Trait."
        )

    def _set_project(self, project: Project | None, path: Path | None) -> None:
        self._loading = True
        self._project = project
        self._saved_project = project
        self._project_path = path
        self._trait_drafts.clear()
        has_project = project is not None
        self.name_input.setEnabled(has_project)
        self.description_input.setEnabled(has_project)
        self.save_as_action.setEnabled(has_project)
        self.add_element_button.setEnabled(has_project)

        if project is None:
            self.name_input.clear()
            self.description_input.clear()
            self.project_heading.setText("No project open")
            self.project_name_label.setText("No project open")
            self.project_description_label.setText(
                "Create or open a project to see its details."
            )
            self.project_details.clear()
            self.project_element_counts.setText("Traits: 0 · Buffs: 0 · Other: 0")
            self.project_elements_summary.clear()
            self.elements_empty_label.setText(
                "Open or create a project to view its elements."
            )
            self.message_label.setText("Ready")
            self._refresh_elements_list()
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
            self.message_label.setText(
                f"Saved · {path}" if path is not None else "Project ready"
            )
            self._refresh_elements_list()
            self._refresh_project_summary()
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
        if self._project is None or self._saved_project is None:
            return False
        pending_details = (
            self.name_input.text() != self._project.name
            or self.description_input.toPlainText() != self._project.description
        )
        current_data = self._project.model_dump(exclude={"updated_at"})
        saved_data = self._saved_project.model_dump(exclude={"updated_at"})
        invalid_trait_input = any(
            editor.has_invalid_input for editor in self._trait_editors.values()
        )
        return (
            pending_details
            or current_data != saved_data
            or bool(self._trait_drafts)
            or invalid_trait_input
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
            "Unsaved project or Trait changes"
            if self._is_dirty()
            else "No unsaved changes"
        )
        self._refresh_save_state()

    def _refresh_elements_list(self, select_id: UUID | None = None) -> None:
        self._trait_editors.clear()
        self.elements_list.clear()
        while self.element_editor_stack.count() > 1:
            page = self.element_editor_stack.widget(1)
            self.element_editor_stack.removeWidget(page)
            page.deleteLater()
        self.element_editor_stack.setCurrentWidget(self.element_editor_placeholder)

        if self._project is None:
            self.add_element_button.setEnabled(False)
            self.elements_content.setVisible(False)
            self.elements_empty_label.setText(
                "Open or create a project to view its elements."
            )
            self.elements_empty_label.setVisible(True)
            self._refresh_project_summary()
            return

        self.add_element_button.setEnabled(True)
        self.elements_empty_label.setText(
            "No elements have been created in this project yet."
        )
        if not self._project.elements:
            self.elements_content.setVisible(False)
            self.elements_empty_label.setVisible(True)
            self._refresh_project_summary()
            return

        self.elements_empty_label.setVisible(False)
        self.elements_content.setVisible(True)
        for element in self._project.elements:
            if isinstance(element, Trait):
                draft = self._trait_drafts.get(element.element_id, element)
                label = draft.name or "Untitled Trait"
                if draft != element:
                    label = f"{label}  •"
                item_data = str(element.element_id)
                preview_path = self._catalog_preview_path(element)
                editor = TraitEditor(
                    draft,
                    self,
                    committed_trait=element,
                    project_path=self._project_path,
                    asset_service=self._project_asset_service,
                    catalog_preview_path=preview_path,
                )
                editor.trait_changed.connect(self._on_trait_changed)
                editor.input_state_changed.connect(
                    self._on_trait_input_state_changed
                )
                editor.save_requested.connect(self._save_trait)
                editor.catalog_icon_requested.connect(self._choose_catalog_icon)
                editor.catalog_import_requested.connect(self._import_icon_catalog)
                editor.delete_requested.connect(self._delete_trait)
                self._trait_editors[element.element_id] = editor
                self.element_editor_stack.addWidget(editor)
            elif isinstance(element, LegacyElement):
                label = "Legacy element (preserved)"
                item_data = str(element.element_id)
            else:
                continue
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, item_data)
            self.elements_list.addItem(item)

        self.elements_list.setVisible(True)
        selected_row = 0
        if select_id is not None:
            for row in range(self.elements_list.count()):
                item = self.elements_list.item(row)
                if item.data(Qt.ItemDataRole.UserRole) == str(select_id):
                    selected_row = row
                    break
        self.elements_list.setCurrentRow(selected_row)
        self._show_selected_element(selected_row)
        self._refresh_project_summary()

    def _catalog_preview_path(self, trait: Trait) -> Path | None:
        reference = trait.icon_catalog_reference
        if reference is None:
            return None
        try:
            record = self._get_icon_catalog_service().find_icon_reference(reference)
        except IconCatalogStorageError:
            return None
        if record is None:
            return None
        return self._get_icon_catalog_service().image_path(record)

    def _refresh_project_summary(self) -> None:
        if self._project is None:
            self.project_element_counts.setText("Traits: 0 · Buffs: 0 · Other: 0")
            self.project_elements_summary.clear()
            return
        traits = 0
        buffs = 0
        others = 0
        summary_lines: list[str] = []
        for element in self._project.elements:
            if isinstance(element, Trait):
                traits += 1
                current = self._trait_drafts.get(element.element_id, element)
                summary_lines.append(f"Trait · {current.name or 'Untitled Trait'}")
            elif getattr(element, "element_type", None) == "buff":
                buffs += 1
                summary_lines.append("Buff · element")
            elif isinstance(element, LegacyElement):
                summary_lines.append("Legacy · preserved element")
            else:
                others += 1
                element_type = str(getattr(element, "element_type", "element"))
                name = str(getattr(element, "name", ""))
                summary_lines.append(
                    f"{element_type} · {name}" if name else element_type
                )
        self.project_element_counts.setText(
            f"Traits: {traits} · Buffs: {buffs} · Other: {others}"
        )
        self.project_elements_summary.setPlainText(
            "\n".join(summary_lines) if summary_lines else "No project elements yet."
        )

    def _show_selected_element(self, row: int) -> None:
        if row < 0:
            self.element_editor_stack.setCurrentWidget(self.element_editor_placeholder)
            return
        item = self.elements_list.item(row)
        if item is None:
            return
        try:
            element_id = UUID(item.data(Qt.ItemDataRole.UserRole))
        except (TypeError, ValueError):
            return
        editor = self._trait_editors.get(element_id)
        if editor is not None:
            self.element_editor_stack.setCurrentWidget(editor)
            return
        self.element_editor_placeholder.setText(
            "This older project element is preserved, but its type is not supported "
            "by the current editor."
        )
        self.element_editor_stack.setCurrentWidget(self.element_editor_placeholder)

    def _add_trait(self) -> None:
        if self._project is None:
            return
        self._project, trait = self._trait_service.add_trait(self._project)
        self._refresh_elements_list(trait.element_id)
        self.message_label.setText(
            "Trait added to project. Save Project to persist it to disk."
        )
        self._refresh_save_state()

    def _on_trait_changed(self, value: object) -> None:
        if self._project is None or not isinstance(value, Trait):
            return
        if not any(
            isinstance(element, Trait) and element.element_id == value.element_id
            for element in self._project.elements
        ):
            self.message_label.setText(
                f"Trait '{value.element_id}' is not part of this project."
            )
            return
        committed = next(
            element
            for element in self._project.elements
            if isinstance(element, Trait) and element.element_id == value.element_id
        )
        if value == committed:
            self._trait_drafts.pop(value.element_id, None)
        else:
            self._trait_drafts[value.element_id] = value
        for row in range(self.elements_list.count()):
            item = self.elements_list.item(row)
            if item.data(Qt.ItemDataRole.UserRole) == str(value.element_id):
                item.setText(
                    f"{value.name or 'Untitled Trait'}"
                    f"{'  •' if value != committed else ''}"
                )
                break
        self._refresh_project_summary()
        self.message_label.setText(
            "Unsaved Trait edits" if self._trait_drafts else "No unsaved Trait edits"
        )
        self._refresh_save_state()

    def _on_trait_input_state_changed(self, is_valid: bool) -> None:
        if not is_valid:
            self.message_label.setText(
                "Trait has invalid input. Correct it before saving."
            )
        self._refresh_save_state()

    def _save_trait(self, value: object) -> None:
        if self._project is None or not isinstance(value, Trait):
            return
        try:
            self._project = self._trait_service.update_trait(self._project, value)
        except (ValueError, ValidationError) as error:
            self.message_label.setText(f"Could not save Trait to project: {error}")
            show_error_message(self, "Could Not Save Trait", str(error))
            return
        self._trait_drafts.pop(value.element_id, None)
        editor = self._trait_editors.get(value.element_id)
        if editor is not None:
            editor.mark_saved_to_project(value)
        for row in range(self.elements_list.count()):
            item = self.elements_list.item(row)
            if item.data(Qt.ItemDataRole.UserRole) == str(value.element_id):
                item.setText(value.name or "Untitled Trait")
                break
        self._refresh_project_summary()
        self.message_label.setText(
            "Trait saved to project. Save Project to write it to disk."
        )
        self._refresh_save_state()

    def _commit_trait_drafts(self) -> bool:
        if self._project is None:
            return True
        invalid_editors = [
            editor
            for editor in self._trait_editors.values()
            if editor.has_invalid_input
        ]
        if invalid_editors:
            message = (
                "Resolve invalid Trait input before saving the project. "
                "Check duplicate or unselected locale values."
            )
            self.message_label.setText(message)
            show_error_message(self, "Invalid Trait Input", message)
            return False
        try:
            for element_id, draft in list(self._trait_drafts.items()):
                self._project = self._trait_service.update_trait(
                    self._project, draft
                )
                editor = self._trait_editors.get(element_id)
                if editor is not None:
                    editor.mark_saved_to_project(draft)
            self._trait_drafts.clear()
        except (ValueError, ValidationError) as error:
            self.message_label.setText(f"Could not commit Trait changes: {error}")
            show_error_message(self, "Could Not Save Trait", str(error))
            return False
        self._refresh_project_summary()
        return True

    def _choose_catalog_icon(self, element_id: object) -> None:
        if not isinstance(element_id, UUID):
            return
        editor = self._trait_editors.get(element_id)
        if editor is None:
            return
        try:
            service = self._get_icon_catalog_service()
            # Проверяем, есть ли записи в каталоге
            packs = service.list_packs()
            if not packs:
                show_error_message(
                    self,
                    "Icon Catalog is Empty",
                    "No icon catalog has been imported.\n\n"
                    "Please import an icon catalog first via Tools → Import Icon Catalog…\n\n"
                    "You can export an icon catalog from Sims 4 Studio and import it into S4MC."
                )
                return
            dialog = IconBrowserDialog(service, self)
        except IconCatalogStorageError as error:
            # Добавляем диагностическую информацию
            show_error_message(
                self,
                "Icon Catalog Unavailable",
                f"{error}\n\n"
                f"Database path: {service._repository.database_path}\n"
                f"Cache directory: {service._repository.cache_directory}"
            )
            return
        if dialog.exec() != IconBrowserDialog.DialogCode.Accepted:
            return
        record = dialog.selected_record
        if record is None:
            return
        reference = IconCatalogReference(
            source_id=record.source_id,
            resource_key=record.resource_key,
            name=record.name,
            pack_identifier=record.pack_identifier,
            image_format=record.image_format,
            width=record.width,
            height=record.height,
            source_texture_format=record.source_texture_format,
            source_mip_metadata=record.source_mip_metadata,
            source_width=record.source_width,
            source_height=record.source_height,
        )
        editor.set_catalog_icon(reference, service.image_path(record))

    def _delete_trait(self, element_id: object) -> None:
        if self._project is None or not isinstance(element_id, UUID):
            return
        answer = QMessageBox.question(
            self,
            "Delete Trait",
            "Delete this Trait from the project? Any unsaved Trait edits will also be discarded.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self._project = self._trait_service.delete_trait(
                self._project, element_id
            )
        except ValueError as error:
            self.message_label.setText(f"Could not delete Trait: {error}")
            return
        self._trait_drafts.pop(element_id, None)
        self._refresh_elements_list()
        self.message_label.setText(
            "Trait deleted from project. Save Project to persist the deletion."
        )
        self._refresh_save_state()

    def _confirm_unsaved_changes(self) -> bool:
        if not self._is_dirty():
            return True
        answer = QMessageBox.question(
            self,
            "Unsaved changes",
            "Save Trait edits and project changes to the project file before continuing?",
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
            show_error_message(self, "Could Not Prepare Projects Folder", str(error))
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
            show_error_message(self, "Could Not Create Project", str(error))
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
            show_error_message(self, "Could Not Open Project", str(error))
            return
        self._set_project(project, Path(file_path))
        self.navigation.setCurrentRow(0)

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
                show_error_message(
                    self, "Could Not Prepare Projects Folder", str(error)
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
        if not self._commit_trait_drafts():
            return
        try:
            if self._project is None:
                return
            edited_project = self._project_service.update_project_details(
                self._project,
                self.name_input.text(),
                self.description_input.toPlainText(),
            )
            saved_project = self._project_service.save_project(
                path,
                edited_project,
                source_path=self._project_path,
            )
        except (ProjectAssetError, ProjectRepositoryError, ValidationError) as error:
            self.message_label.setText(f"Could not save project: {error}")
            show_error_message(self, "Could Not Save Project", str(error))
            return
        self._set_project(saved_project, path)

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._icon_import_thread is not None:
            self.message_label.setText(
                "Wait for the icon catalog import to finish before closing."
            )
            event.ignore()
            return
        if self._confirm_unsaved_changes():
            event.accept()
        else:
            event.ignore()
