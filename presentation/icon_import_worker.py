"""Qt worker for importing an icon catalog without blocking the GUI."""

from pathlib import Path

from PySide6.QtCore import QObject, Signal, Slot

from application.icon_catalog_service import (
    IconCatalogImportError,
    IconCatalogService,
)
from application.icon_html_importer import (
    HtmlCatalogFormatError,
    HtmlCatalogInputError,
)
from domain.icon_catalog import IconCatalogImportSummary
from storage.icon_catalog_repository import IconCatalogStorageError


class IconCatalogImportWorker(QObject):
    completed = Signal(object)
    failed = Signal(str)

    def __init__(self, service: IconCatalogService, path: Path) -> None:
        super().__init__()
        self._service = service
        self._path = path

    @Slot()
    def run(self) -> None:
        try:
            summary = self._service.import_html(self._path)
        except (
            IconCatalogImportError,
            HtmlCatalogFormatError,
            HtmlCatalogInputError,
            IconCatalogStorageError,
            OSError,
            UnicodeError,
        ) as error:
            self.failed.emit(str(error))
            return
        if not isinstance(summary, IconCatalogImportSummary):
            self.failed.emit("Icon catalog import returned an invalid result")
            return
        self.completed.emit(summary)
