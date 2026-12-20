"""Presentation widget for editing confirmed Trait authoring data."""

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QImageReader
from PySide6.QtWidgets import (
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from domain.elements import Trait, TraitLocalization


class TraitEditor(QWidget):
    trait_changed = Signal(object)
    delete_requested = Signal(object)

    def __init__(self, trait: Trait, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._trait = trait
        self._loading = False
        self._build_ui()
        self.set_trait(trait)

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        heading = QLabel("Trait")
        heading.setStyleSheet("font-size: 22px; font-weight: 600;")
        layout.addWidget(heading)

        general = QGroupBox("General")
        general_form = QFormLayout(general)
        self.name_input = QLineEdit()
        self.internal_name_input = QLineEdit()
        self.description_input = QPlainTextEdit()
        self.description_input.setMaximumHeight(100)
        general_form.addRow("Name", self.name_input)
        general_form.addRow("Internal name", self.internal_name_input)
        general_form.addRow("Description", self.description_input)
        layout.addWidget(general)

        localization = QGroupBox("Localization")
        localization_layout = QVBoxLayout(localization)
        self.localization_table = QTableWidget(0, 3)
        self.localization_table.setHorizontalHeaderLabels(
            ["Language", "Name", "Description"]
        )
        self.localization_table.horizontalHeader().setStretchLastSection(True)
        localization_layout.addWidget(self.localization_table)
        localization_actions = QHBoxLayout()
        self.add_localization_button = QPushButton("Add language")
        self.remove_localization_button = QPushButton("Remove selected")
        localization_actions.addWidget(self.add_localization_button)
        localization_actions.addWidget(self.remove_localization_button)
        localization_actions.addStretch(1)
        localization_layout.addLayout(localization_actions)
        layout.addWidget(localization)

        icon_group = QGroupBox("Icon")
        icon_layout = QVBoxLayout(icon_group)
        icon_row = QHBoxLayout()
        self.icon_path_label = QLabel("No icon selected")
        self.icon_path_label.setWordWrap(True)
        self.choose_icon_button = QPushButton("Choose image…")
        self.clear_icon_button = QPushButton("Clear")
        icon_row.addWidget(self.icon_path_label, 1)
        icon_row.addWidget(self.choose_icon_button)
        icon_row.addWidget(self.clear_icon_button)
        icon_layout.addLayout(icon_row)
        self.icon_status_label = QLabel(
            "The image remains at its original path; it is not copied into the project."
        )
        self.icon_status_label.setWordWrap(True)
        self.icon_status_label.setProperty("role", "muted")
        icon_layout.addWidget(self.icon_status_label)
        layout.addWidget(icon_group)

        resource_group = QGroupBox("Game Resource Key")
        resource_layout = QVBoxLayout(resource_group)
        self.resource_key_label = QLabel()
        resource_layout.addWidget(self.resource_key_label)
        layout.addWidget(resource_group)

        tuning_group = QGroupBox("Tuning")
        tuning_layout = QVBoxLayout(tuning_group)
        tuning_notice = QLabel(
            "No independent Trait tuning fields are confirmed for editing yet."
        )
        tuning_notice.setWordWrap(True)
        tuning_notice.setProperty("role", "muted")
        tuning_layout.addWidget(tuning_notice)
        layout.addWidget(tuning_group)

        self.delete_button = QPushButton("Delete Trait…")
        self.delete_button.setObjectName("deleteTraitButton")
        layout.addWidget(self.delete_button, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addStretch(1)

        self.name_input.textChanged.connect(self._emit_trait_changed)
        self.internal_name_input.textChanged.connect(self._emit_trait_changed)
        self.description_input.textChanged.connect(self._emit_trait_changed)
        self.localization_table.itemChanged.connect(self._emit_trait_changed)
        self.add_localization_button.clicked.connect(self._add_localization_row)
        self.remove_localization_button.clicked.connect(
            self._remove_selected_localization
        )
        self.choose_icon_button.clicked.connect(self._choose_icon)
        self.clear_icon_button.clicked.connect(self._clear_icon)
        self.delete_button.clicked.connect(self._request_delete)

    def set_trait(self, trait: Trait) -> None:
        self._loading = True
        self._trait = trait
        self.name_input.setText(trait.name)
        self.internal_name_input.setText(trait.internal_name)
        self.description_input.setPlainText(trait.description)
        self.localization_table.setRowCount(0)
        for language, strings in trait.localizations.items():
            row = self.localization_table.rowCount()
            self.localization_table.insertRow(row)
            for column, value in enumerate(
                (language, strings.name, strings.description)
            ):
                self.localization_table.setItem(row, column, QTableWidgetItem(value))
        self._refresh_icon()
        if trait.resource_key is None:
            self.resource_key_label.setText("Not assigned")
        else:
            key = trait.resource_key
            self.resource_key_label.setText(
                f"{key.type:08X}:{key.group:08X}:{key.instance:016X}"
            )
        self._loading = False

    def _emit_trait_changed(self, *_: object) -> None:
        if self._loading:
            return
        localizations: dict[str, TraitLocalization] = {}
        for row in range(self.localization_table.rowCount()):
            language = self._cell_text(row, 0).strip()
            if not language:
                continue
            if language in localizations:
                self.icon_status_label.setText(
                    f"Language '{language}' is listed more than once."
                )
                return
            localizations[language] = TraitLocalization(
                name=self._cell_text(row, 1),
                description=self._cell_text(row, 2),
            )

        updated = Trait.model_validate(
            {
                **self._trait.model_dump(),
                "name": self.name_input.text(),
                "internal_name": self.internal_name_input.text(),
                "description": self.description_input.toPlainText(),
                "localizations": localizations,
            }
        )
        self._trait = updated
        self.trait_changed.emit(updated)
        self.icon_status_label.setText(
            "The image remains at its original path; it is not copied into the project."
        )

    def _cell_text(self, row: int, column: int) -> str:
        item = self.localization_table.item(row, column)
        return item.text() if item is not None else ""

    def _add_localization_row(self) -> None:
        row = self.localization_table.rowCount()
        self.localization_table.insertRow(row)
        for column in range(self.localization_table.columnCount()):
            self.localization_table.setItem(row, column, QTableWidgetItem(""))
        self.localization_table.setCurrentCell(row, 0)
        self.localization_table.editItem(self.localization_table.item(row, 0))

    def _remove_selected_localization(self) -> None:
        row = self.localization_table.currentRow()
        if row >= 0:
            self.localization_table.removeRow(row)
            self._emit_trait_changed()

    def _choose_icon(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Choose Trait Icon",
            str(Path.home()),
            "Images (*.png *.jpg *.jpeg *.bmp *.gif *.webp *.tif *.tiff);;All Files (*)",
        )
        if not file_path:
            return
        reader = QImageReader(file_path)
        if not reader.canRead():
            QMessageBox.warning(
                self,
                "Unsupported image",
                "The selected file is missing, damaged, or not a supported image.",
            )
            return
        self._trait = Trait.model_validate(
            {**self._trait.model_dump(), "icon_path": str(Path(file_path).resolve())}
        )
        self._refresh_icon()
        self.trait_changed.emit(self._trait)

    def _clear_icon(self) -> None:
        if self._trait.icon_path is None:
            return
        self._trait = Trait.model_validate(
            {**self._trait.model_dump(), "icon_path": None}
        )
        self._refresh_icon()
        self.trait_changed.emit(self._trait)

    def _refresh_icon(self) -> None:
        has_icon = self._trait.icon_path is not None
        self.icon_path_label.setText(self._trait.icon_path or "No icon selected")
        self.clear_icon_button.setEnabled(has_icon)
        if has_icon and not Path(self._trait.icon_path or "").is_file():
            self.icon_status_label.setText(
                "The linked image file is not currently available."
            )
        else:
            self.icon_status_label.setText(
                "The image remains at its original path; it is not copied into the project."
            )

    def _request_delete(self) -> None:
        self.delete_requested.emit(self._trait.element_id)
