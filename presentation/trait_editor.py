"""Presentation widget for editing confirmed Trait authoring data."""

from pathlib import Path

from pydantic import ValidationError
from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QImageReader, QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from application.project_asset_service import ProjectAssetError, ProjectAssetService
from domain.elements import IconCatalogReference, Trait, TraitLocalization
from domain.locales import VERIFIED_GAME_LOCALES
from presentation.messages import make_labels_selectable, show_error_message


class TraitEditor(QWidget):
    trait_changed = Signal(object)
    input_state_changed = Signal(bool)
    save_requested = Signal(object)
    catalog_icon_requested = Signal(object)
    delete_requested = Signal(object)
    catalog_import_requested = Signal()

    def __init__(
        self,
        trait: Trait,
        parent: QWidget | None = None,
        *,
        committed_trait: Trait | None = None,
        project_path: Path | None = None,
        asset_service: ProjectAssetService | None = None,
        catalog_preview_path: Path | None = None,
    ) -> None:
        super().__init__(parent)
        self._trait = trait
        self._saved_trait = committed_trait or trait
        self._project_path = project_path
        self._asset_service = asset_service or ProjectAssetService()
        self._catalog_preview_path = catalog_preview_path
        self._loading = False
        self._input_valid = True
        self._build_ui()
        self._load_trait(trait)
        self._refresh_trait_state()

    @property
    def trait(self) -> Trait:
        return self._trait

    @property
    def has_invalid_input(self) -> bool:
        return not self._input_valid

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QScrollArea.Shape.NoFrame)
        content = QWidget()
        content_layout = QVBoxLayout(content)
        heading = QLabel("Trait")
        heading.setStyleSheet("font-size: 22px; font-weight: 600;")
        content_layout.addWidget(heading)

        general = QGroupBox("General")
        general_form = QFormLayout(general)
        self.name_input = QLineEdit()
        self.internal_name_input = QLineEdit()
        self.description_input = QPlainTextEdit()
        self.description_input.setMaximumHeight(100)
        general_form.addRow("Name", self.name_input)
        general_form.addRow("Internal name", self.internal_name_input)
        general_form.addRow("Description", self.description_input)
        content_layout.addWidget(general)

        localization = QGroupBox("Localization")
        localization_layout = QVBoxLayout(localization)
        self.localization_note = QLabel(
            "Locale codes currently verified against local STBL samples: "
            "English (United States) and Russian (Russia). This is not a "
            "complete Sims 4 locale list."
        )
        self.localization_note.setWordWrap(True)
        self.localization_note.setProperty("role", "muted")
        self.localization_note.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
            | Qt.TextInteractionFlag.TextSelectableByKeyboard
        )
        localization_layout.addWidget(self.localization_note)
        self.localization_table = QTableWidget(0, 3)
        self.localization_table.setHorizontalHeaderLabels(
            ["Language (locale code)", "Name", "Description"]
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
        content_layout.addWidget(localization)

        icon_group = QGroupBox("Icon")
        icon_layout = QVBoxLayout(icon_group)
        icon_row = QHBoxLayout()
        self.icon_preview = QLabel("No preview")
        self.icon_preview.setFixedSize(96, 96)
        self.icon_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon_preview.setStyleSheet(
            "background: #f4f6fa; border: 1px solid #dfe4ee;"
        )
        self.icon_path_label = QLabel("No icon selected")
        self.icon_path_label.setWordWrap(True)
        self.icon_path_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
            | Qt.TextInteractionFlag.TextSelectableByKeyboard
        )
        icon_row.addWidget(self.icon_preview)
        icon_row.addWidget(self.icon_path_label, 1)
        icon_layout.addLayout(icon_row)
        icon_actions = QHBoxLayout()
        self.choose_icon_button = QPushButton("Import image…")
        self.choose_icon_button.setToolTip(
            "Validate and copy one image into this project's assets/icons folder."
        )
        self.choose_catalog_icon_button = QPushButton("Choose from Icon Catalog…")
        self.choose_catalog_icon_button.setToolTip(
            "Store a catalog Resource Key reference; do not copy catalog files."
        )
        self.import_catalog_button = QPushButton("Import Catalog…")
        self.import_catalog_button.setToolTip(
            "Import an icon catalog HTML file exported from Sims 4 Studio."
        )
        self.clear_icon_button = QPushButton("Clear")
        icon_actions.addWidget(self.choose_icon_button)
        icon_actions.addWidget(self.choose_catalog_icon_button)
        icon_actions.addWidget(self.import_catalog_button)
        icon_actions.addWidget(self.clear_icon_button)
        icon_layout.addLayout(icon_actions)
        self.icon_status_label = QLabel("")
        self.icon_status_label.setWordWrap(True)
        self.icon_status_label.setProperty("role", "muted")
        self.icon_status_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
            | Qt.TextInteractionFlag.TextSelectableByKeyboard
        )
        icon_layout.addWidget(self.icon_status_label)
        content_layout.addWidget(icon_group)

        resource_group = QGroupBox("Trait Game Resource Key")
        resource_layout = QVBoxLayout(resource_group)
        self.resource_key_label = QLabel()
        self.resource_key_label.setWordWrap(True)
        self.resource_key_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
            | Qt.TextInteractionFlag.TextSelectableByKeyboard
        )
        self.resource_key_description = QLabel(
            "A TGI identifies the Trait tuning resource. Assigning, validating, "
            "and generating Trait keys are not implemented. An Icon Catalog key "
            "is stored separately."
        )
        self.resource_key_description.setWordWrap(True)
        self.resource_key_description.setProperty("role", "muted")
        resource_layout.addWidget(self.resource_key_label)
        resource_layout.addWidget(self.resource_key_description)
        content_layout.addWidget(resource_group)

        tuning_group = QGroupBox("Tuning")
        tuning_layout = QVBoxLayout(tuning_group)
        self.tuning_notice = QLabel(
            "Coming soon. Tuning contains game-side Trait data; no independent "
            "Trait gameplay fields are confirmed for editing, and no tuning or "
            "PACKAGE export is generated."
        )
        self.tuning_notice.setWordWrap(True)
        self.tuning_notice.setProperty("role", "muted")
        self.tuning_notice.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
            | Qt.TextInteractionFlag.TextSelectableByKeyboard
        )
        tuning_layout.addWidget(self.tuning_notice)
        content_layout.addWidget(tuning_group)

        self.delete_button = QPushButton("Delete Trait…")
        self.delete_button.setObjectName("deleteTraitButton")
        content_layout.addWidget(
            self.delete_button, alignment=Qt.AlignmentFlag.AlignLeft
        )
        content_layout.addStretch(1)
        self.scroll_area.setWidget(content)
        layout.addWidget(self.scroll_area, 1)

        footer = QHBoxLayout()
        self.trait_status_label = QLabel("No unsaved Trait edits.")
        self.trait_status_label.setWordWrap(True)
        self.trait_status_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
            | Qt.TextInteractionFlag.TextSelectableByKeyboard
        )
        self.save_trait_button = QPushButton("Save Trait")
        self.save_trait_button.setObjectName("saveTraitButton")
        self.save_trait_button.setEnabled(False)
        footer.addWidget(self.trait_status_label, 1)
        footer.addWidget(self.save_trait_button)
        layout.addLayout(footer)

        self.name_input.textChanged.connect(self._emit_trait_changed)
        self.internal_name_input.textChanged.connect(self._emit_trait_changed)
        self.description_input.textChanged.connect(self._emit_trait_changed)
        self.localization_table.itemChanged.connect(self._emit_trait_changed)
        self.add_localization_button.clicked.connect(self._add_localization_row)
        self.remove_localization_button.clicked.connect(
            self._remove_selected_localization
        )
        self.choose_icon_button.clicked.connect(self._choose_icon)
        self.choose_catalog_icon_button.clicked.connect(
            lambda: self.catalog_icon_requested.emit(self._trait.element_id)
        )
        self.import_catalog_button.clicked.connect(
            lambda: self.catalog_import_requested.emit()
        )
        self.clear_icon_button.clicked.connect(self._clear_icon)
        self.save_trait_button.clicked.connect(
            lambda: self.save_requested.emit(self._trait)
        )
        self.delete_button.clicked.connect(self._request_delete)
        make_labels_selectable(self)

    def set_trait(self, trait: Trait) -> None:
        self._saved_trait = trait
        self._catalog_preview_path = None
        self._load_trait(trait)
        self._refresh_trait_state()

    def mark_saved_to_project(self, trait: Trait) -> None:
        self._saved_trait = trait
        self._catalog_preview_path = None
        self._load_trait(trait)
        self.trait_status_label.setText(
            "Trait saved to the project. Use Save Project to write it to disk."
        )
        self.save_trait_button.setEnabled(False)

    def set_catalog_icon(
        self,
        reference: IconCatalogReference,
        preview_path: Path | None,
    ) -> None:
        self._catalog_preview_path = preview_path
        self._trait = Trait.model_validate(
            {
                **self._trait.model_dump(),
                "icon_path": None,
                "icon_catalog_reference": reference,
            }
        )
        self._refresh_icon()
        self._emit_trait_changed()

    def set_catalog_preview(self, path: Path | None) -> None:
        self._catalog_preview_path = path
        self._refresh_icon()

    def _load_trait(self, trait: Trait) -> None:
        self._loading = True
        self._trait = trait
        self.name_input.setText(trait.name)
        self.internal_name_input.setText(trait.internal_name)
        self.description_input.setPlainText(trait.description)
        self.localization_table.setRowCount(0)
        for locale_code, strings in trait.localizations.items():
            row = self.localization_table.rowCount()
            self.localization_table.insertRow(row)
            locale_combo = self._locale_combo(locale_code)
            locale_combo.currentIndexChanged.connect(self._emit_trait_changed)
            self.localization_table.setCellWidget(row, 0, locale_combo)
            self.localization_table.setItem(row, 1, QTableWidgetItem(strings.name))
            self.localization_table.setItem(
                row, 2, QTableWidgetItem(strings.description)
            )
        if trait.resource_key is None:
            self.resource_key_label.setText(
                "Not assigned — key assignment and generation are not implemented."
            )
        else:
            key = trait.resource_key
            self.resource_key_label.setText(
                f"{key.type:08X}:{key.group:08X}:{key.instance:016X}"
            )
        self._refresh_icon()
        self._loading = False

    @staticmethod
    def _locale_combo(locale_code: str | None) -> QComboBox:
        combo = QComboBox()
        combo.addItem("Select a verified locale…", None)
        for locale in VERIFIED_GAME_LOCALES:
            combo.addItem(
                f"{locale.display_name} ({locale.code})",
                locale.code,
            )
        if locale_code and locale_code not in {
            locale.code for locale in VERIFIED_GAME_LOCALES
        }:
            combo.insertItem(
                1,
                f"Unverified existing locale ({locale_code})",
                locale_code,
            )
        if locale_code is not None:
            index = combo.findData(locale_code)
            if index >= 0:
                combo.setCurrentIndex(index)
        return combo

    def _emit_trait_changed(self, *_: object) -> None:
        if self._loading:
            return
        localizations: dict[str, TraitLocalization] = {}
        for row in range(self.localization_table.rowCount()):
            combo = self.localization_table.cellWidget(row, 0)
            locale_code = combo.currentData() if isinstance(combo, QComboBox) else None
            if not locale_code:
                continue
            if locale_code in localizations:
                self._input_valid = False
                self.trait_status_label.setText(
                    f"Locale '{locale_code}' is listed more than once."
                )
                self.save_trait_button.setEnabled(False)
                self.input_state_changed.emit(False)
                return
            localizations[locale_code] = TraitLocalization(
                name=self._cell_text(row, 1),
                description=self._cell_text(row, 2),
            )

        try:
            updated = Trait.model_validate(
                {
                    **self._trait.model_dump(),
                    "name": self.name_input.text(),
                    "internal_name": self.internal_name_input.text(),
                    "description": self.description_input.toPlainText(),
                    "localizations": localizations,
                }
            )
        except ValidationError as error:
            self._input_valid = False
            self.trait_status_label.setText(str(error))
            self.save_trait_button.setEnabled(False)
            self.input_state_changed.emit(False)
            return
        self._input_valid = True
        self._trait = updated
        self.trait_changed.emit(updated)
        self.input_state_changed.emit(True)
        self._refresh_trait_state()

    def _refresh_trait_state(self) -> None:
        if not self._input_valid:
            self.save_trait_button.setEnabled(False)
            return
        dirty = self._trait != self._saved_trait
        self.save_trait_button.setEnabled(dirty)
        if dirty:
            self.trait_status_label.setText(
                "Unsaved Trait edits. Save Trait commits them to the project; "
                "Save Project writes the project file."
            )
        else:
            self.trait_status_label.setText("No unsaved Trait edits.")

    def _cell_text(self, row: int, column: int) -> str:
        item = self.localization_table.item(row, column)
        return item.text() if item is not None else ""

    def _add_localization_row(self) -> None:
        row = self.localization_table.rowCount()
        self.localization_table.insertRow(row)
        locale_combo = self._locale_combo(None)
        locale_combo.currentIndexChanged.connect(self._emit_trait_changed)
        self.localization_table.setCellWidget(row, 0, locale_combo)
        for column in (1, 2):
            self.localization_table.setItem(row, column, QTableWidgetItem(""))
        self.localization_table.setCurrentCell(row, 1)
        self.localization_table.editItem(self.localization_table.item(row, 1))

    def _remove_selected_localization(self) -> None:
        row = self.localization_table.currentRow()
        if row >= 0:
            self.localization_table.removeRow(row)
            self._emit_trait_changed()

    def _choose_icon(self) -> None:
        if self._project_path is None:
            self._show_image_error(
                "Save the project before importing an image asset."
            )
            return
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Import Trait Image",
            str(Path.home()),
            "Raster images (*.png *.jpg *.jpeg *.bmp *.gif *.webp *.tif *.tiff);;"
            "All Files (*)",
        )
        if not file_path:
            return
        try:
            relative_path = self._asset_service.import_trait_icon(
                self._project_path, Path(file_path)
            )
        except ProjectAssetError as error:
            self._show_image_error(str(error))
            return
        self._catalog_preview_path = None
        self._trait = Trait.model_validate(
            {
                **self._trait.model_dump(),
                "icon_path": relative_path,
                "icon_catalog_reference": None,
            }
        )
        self._refresh_icon()
        self._emit_trait_changed()

    def _clear_icon(self) -> None:
        if self._trait.icon_path is None and self._trait.icon_catalog_reference is None:
            return
        self._catalog_preview_path = None
        self._trait = Trait.model_validate(
            {
                **self._trait.model_dump(),
                "icon_path": None,
                "icon_catalog_reference": None,
            }
        )
        self._refresh_icon()
        self._emit_trait_changed()

    def _refresh_icon(self) -> None:
        self.icon_preview.clear()
        self.icon_preview.setText("No preview")
        self.icon_preview.setPixmap(QPixmap())
        self.clear_icon_button.setEnabled(
            self._trait.icon_path is not None
            or self._trait.icon_catalog_reference is not None
        )

        preview_path: Path | None = None
        if self._trait.icon_catalog_reference is not None:
            reference = self._trait.icon_catalog_reference
            key = reference.resource_key
            self.icon_path_label.setText(
                f"Icon Catalog: {reference.name} · {reference.pack_identifier}\n"
                f"{key.type:08X}:{key.group:08X}:{key.instance:016X}"
            )
            preview_path = self._catalog_preview_path
            if preview_path is None or not preview_path.is_file():
                self.icon_status_label.setText(
                    "Catalog reference is saved. Its preview is unavailable until "
                    "the matching catalog is present on this computer."
                )
            else:
                self.icon_status_label.setText(
                    "Catalog icon reference only; the catalog image is not copied "
                    "into the project and PACKAGE export is not implemented."
                )
        elif self._trait.icon_path is None:
            self.icon_path_label.setText("No icon selected")
            self.icon_status_label.setText(
                "Imported images are copied into assets/icons. Catalog selections "
                "store a Resource Key reference instead."
            )
        else:
            is_legacy_external = Path(self._trait.icon_path).is_absolute()
            try:
                preview_path = self._asset_service.resolve_icon_path(
                    self._project_path or Path(),
                    self._trait.icon_path,
                )
            except ProjectAssetError:
                self.icon_path_label.setText(self._trait.icon_path)
                self.icon_status_label.setText(
                    "The project-relative image path is invalid or unavailable."
                )
            else:
                prefix = "Legacy external image" if is_legacy_external else "Project image"
                self.icon_path_label.setText(f"{prefix}: {self._trait.icon_path}")
                if is_legacy_external and preview_path.is_file():
                    self.icon_status_label.setText(
                        "This legacy image remains at an external absolute path and "
                        "will not move with the project. Re-import it to embed a "
                        "portable copy."
                    )
                elif not is_legacy_external and preview_path.is_file():
                    self.icon_status_label.setText(
                        "This image is stored inside the project and moves with it. "
                        "Its dimensions and format passed technical safety checks; "
                        "game export constraints are not confirmed."
                    )
                elif is_legacy_external:
                    self.icon_status_label.setText(
                        "This legacy external image is unavailable at its saved "
                        "absolute path. Re-select and re-import it to embed a "
                        "portable copy."
                    )
                else:
                    self.icon_status_label.setText(
                        "The referenced project image is missing."
                    )

        if preview_path is not None and preview_path.is_file():
            reader = QImageReader(str(preview_path))
            reader.setAutoTransform(True)
            dimensions = reader.size()
            if dimensions.isValid():
                reader.setScaledSize(
                    dimensions.scaled(
                        QSize(96, 96),
                        Qt.AspectRatioMode.KeepAspectRatio,
                    )
                )
            image = reader.read()
            if not image.isNull():
                self.icon_preview.setPixmap(QPixmap.fromImage(image))
            else:
                self.icon_status_label.setText(
                    "Image preview could not be decoded; re-import the image or "
                    "catalog entry."
                )

    def _show_image_error(self, message: str) -> None:
        self.icon_status_label.setText(message)
        show_error_message(self, "Trait Image Error", message)

    def _request_delete(self) -> None:
        self.delete_requested.emit(self._trait.element_id)
