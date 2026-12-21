"""Paginated icon-catalog browser dialog."""

from uuid import UUID

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from application.icon_catalog_service import IconCatalogService
from domain.icon_catalog import IconCatalogRecord
from presentation.messages import make_labels_selectable
from storage.icon_catalog_repository import IconCatalogStorageError

PAGE_SIZE = 60


class IconBrowserDialog(QDialog):
    def __init__(
        self, service: IconCatalogService, parent=None
    ) -> None:
        super().__init__(parent)
        self._service = service
        self._page = 0
        self._records: dict[UUID, IconCatalogRecord] = {}
        self._selected_record: IconCatalogRecord | None = None
        self._has_more = False

        self.setWindowTitle("Icon Catalog")
        self.resize(900, 600)
        self._build_ui()
        self._load_packs()
        self._refresh_results()

    @property
    def selected_record(self) -> IconCatalogRecord | None:
        return self._selected_record

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        filters = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search name or Resource Key")
        self.pack_filter = QComboBox()
        self.pack_filter.addItem("All packs", None)
        filters.addWidget(self.search_input, 1)
        filters.addWidget(self.pack_filter)
        layout.addLayout(filters)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.results = QListWidget()
        self.results.setViewMode(QListWidget.ViewMode.IconMode)
        self.results.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.results.setMovement(QListWidget.Movement.Static)
        self.results.setIconSize(QPixmap(64, 64).size())
        self.results.setGridSize(QPixmap(112, 116).size())
        self.results.setWordWrap(True)
        self.results.setUniformItemSizes(True)
        splitter.addWidget(self.results)

        details_panel = QVBoxLayout()
        self.preview = QLabel("Select an icon to inspect its details.")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumSize(200, 200)
        self.preview.setStyleSheet(
            "background: #f4f6fa; border: 1px solid #dfe4ee;"
        )
        details_panel.addWidget(self.preview)
        self.details = QLabel("")
        self.details.setWordWrap(True)
        self.details.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        details_panel.addWidget(self.details)
        details_panel.addStretch(1)
        details_widget = QWidget()
        details_widget.setLayout(details_panel)
        splitter.addWidget(details_widget)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        layout.addWidget(splitter, 1)

        paging = QHBoxLayout()
        self.previous_button = QPushButton("Previous")
        self.next_button = QPushButton("Next")
        self.page_label = QLabel("")
        paging.addWidget(self.previous_button)
        paging.addWidget(self.page_label, 1, Qt.AlignmentFlag.AlignCenter)
        paging.addWidget(self.next_button)
        layout.addLayout(paging)
        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)

        self.button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
        )
        self.ok_button = self.button_box.button(QDialogButtonBox.StandardButton.Ok)
        self.ok_button.setText("Choose Icon")
        self.ok_button.setEnabled(False)
        self.button_box.accepted.connect(self._accept_selection)
        self.button_box.rejected.connect(self.reject)
        layout.addWidget(self.button_box)

        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(180)
        self._search_timer.timeout.connect(self._apply_search)
        self.search_input.textChanged.connect(self._schedule_search)
        self.pack_filter.currentIndexChanged.connect(self._apply_search)
        self.previous_button.clicked.connect(self._previous_page)
        self.next_button.clicked.connect(self._next_page)
        self.results.currentItemChanged.connect(self._show_selection)
        self.results.itemDoubleClicked.connect(self._accept_selection)
        make_labels_selectable(self)

    def _load_packs(self) -> None:
        try:
            packs = self._service.list_packs()
            if not packs:
                self.status_label.setText(
                    "The icon catalog is empty. Import an icon catalog first via Tools → Import Icon Catalog…"
                )
                return
            for pack in packs:
                self.pack_filter.addItem(pack, pack)
        except IconCatalogStorageError as error:
            self.status_label.setText(f"Could not read icon catalog: {error}")

    def _schedule_search(self) -> None:
        self._search_timer.start()

    def _apply_search(self) -> None:
        self._page = 0
        self._refresh_results()

    def _refresh_results(self) -> None:
        self.results.clear()
        self.details.clear()
        self.preview.setText("Select an icon to inspect its details.")
        self.preview.setPixmap(QPixmap())
        self._records.clear()
        self._selected_record = None
        self.ok_button.setEnabled(False)
        pack_identifier = self.pack_filter.currentData()
        try:
            records = self._service.search(
                query=self.search_input.text(),
                pack_identifier=pack_identifier,
                limit=PAGE_SIZE,
                offset=self._page * PAGE_SIZE,
            )
            next_records = self._service.search(
                query=self.search_input.text(),
                pack_identifier=pack_identifier,
                limit=1,
                offset=(self._page + 1) * PAGE_SIZE,
            )
        except IconCatalogStorageError as error:
            self.status_label.setText(f"Could not search icon catalog: {error}")
            self.previous_button.setEnabled(self._page > 0)
            self.next_button.setEnabled(False)
            return

        self._has_more = bool(next_records)
        for record in records:
            self._records[record.record_id] = record
            item = QListWidgetItem(f"{record.name}\n{record.pack_identifier}")
            item.setData(Qt.ItemDataRole.UserRole, str(record.record_id))
            image_path = self._service.image_path(record, thumbnail=True)
            if image_path.is_file():
                pixmap = QPixmap(str(image_path))
                if not pixmap.isNull():
                    item.setIcon(QIcon(pixmap))
            self.results.addItem(item)

        start = self._page * PAGE_SIZE + 1 if records else 0
        end = self._page * PAGE_SIZE + len(records)
        self.page_label.setText(
            f"Showing {start}–{end}"
            if records
            else "No matching icons"
        )
        self.previous_button.setEnabled(self._page > 0)
        self.next_button.setEnabled(self._has_more)
        if not records:
            self.status_label.setText(
                "The local catalog is empty or no icons match this search."
            )
        else:
            self.status_label.setText(
                "Select a result, then choose it to return its Resource Key."
            )

    def _show_selection(
        self, current: QListWidgetItem | None, _previous: QListWidgetItem | None
    ) -> None:
        if current is None:
            self._selected_record = None
            self.ok_button.setEnabled(False)
            return
        try:
            record_id = UUID(current.data(Qt.ItemDataRole.UserRole))
        except (TypeError, ValueError):
            self._selected_record = None
            self.ok_button.setEnabled(False)
            return
        record = self._records.get(record_id)
        self._selected_record = record
        self.ok_button.setEnabled(record is not None)
        if record is None:
            return

        image_path = self._service.image_path(record, thumbnail=False)
        pixmap = QPixmap(str(image_path)) if image_path.is_file() else QPixmap()
        if pixmap.isNull():
            self.preview.setText("Preview is not available.")
        else:
            self.preview.setPixmap(
                pixmap.scaled(
                    192,
                    192,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
        key = record.resource_key
        detail_lines = [
            record.name,
            f"Pack: {record.pack_identifier}",
            (
                "Resource Key: "
                f"{key.type:08X}:{key.group:08X}:{key.instance:016X}"
            ),
            f"Image: {record.image_format.upper()} · {record.width} × {record.height}",
        ]
        if record.source_texture_format:
            source_size = (
                f" · {record.source_width} × {record.source_height}"
                if record.source_width and record.source_height
                else ""
            )
            detail_lines.append(
                f"Source texture: {record.source_texture_format}{source_size}"
            )
        if record.source_mip_metadata:
            detail_lines.append(f"Mip metadata: {record.source_mip_metadata}")
        if record.image_slots:
            detail_lines.append(f"Slots: {', '.join(record.image_slots)}")
        self.details.setText("\n".join(detail_lines))

    def _previous_page(self) -> None:
        if self._page > 0:
            self._page -= 1
            self._refresh_results()

    def _next_page(self) -> None:
        if self._has_more:
            self._page += 1
            self._refresh_results()

    def _accept_selection(self, *_args: object) -> None:
        if self._selected_record is not None:
            self.accept()
