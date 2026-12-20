import base64
import os
import time
import tracemalloc
from collections.abc import Generator
from pathlib import Path
from unittest.mock import Mock
from uuid import UUID

import pytest
from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QDialog

from application import icon_html_importer
from application.icon_catalog_service import (
    IconCatalogService,
)
from application.icon_html_importer import (
    HtmlCatalogFormatError,
    HtmlCatalogInputError,
    inspect_html_source,
    iter_html_cards,
)
from application.project_service import ProjectService
from presentation.icon_browser import IconBrowserDialog
from presentation.main_window import MainWindow
from storage.icon_catalog_repository import (
    IconCatalogCacheLimitError,
    IconCatalogRepository,
)
from storage.project_repository import ProjectRepository


@pytest.fixture(scope="module")
def qt_app() -> Generator[QApplication, None, None]:
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    application = QApplication.instance() or QApplication([])
    yield application


def _png_data_url() -> str:
    image = QImage(3, 2, QImage.Format.Format_RGB32)
    image.fill(0xFF336699)
    buffer = QBuffer()
    assert buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    assert image.save(buffer, "PNG")
    return "data:image/png;base64," + base64.b64encode(bytes(buffer.data())).decode()


def _card(
    name: str = "Café icon",
    pack: str | None = "BaseGame",
    key: str | None = "00000001:00000002:FFFFFFFFFFFFFFFF",
    image: str | None = None,
    source_info: str = "DST5 (No Mips) 3 x 2",
    complete: bool = True,
) -> str:
    pack_html = (
        f'<div class="pack-icon {pack}" title="Base Game"></div>'
        if pack is not None
        else ""
    )
    key_text = f"<span>{key}</span>" if key is not None else ""
    image_html = f'<img src="{image or _png_data_url()}">' if image else (
        f'<img src="{_png_data_url()}">'
    )
    closing = "</div>" if complete else ""
    return (
        '<div class="icon-item"><div class="icon-name"><span>'
        f"{name}</span></div>{pack_html}<div>{key_text} {source_info}</div>"
        f"{image_html}{closing}"
    )


def _service(tmp_path: Path, max_cache_bytes: int = 512 * 1024 * 1024):
    repository = IconCatalogRepository(
        tmp_path / "catalog.sqlite3",
        tmp_path / "icon-cache",
        max_cache_bytes=max_cache_bytes,
    )
    return IconCatalogService(repository), repository


def test_streaming_parser_collects_split_text_and_optional_fields(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(icon_html_importer, "READ_CHUNK_CHARS", 13)
    path = tmp_path / "catalog.html"
    path.write_text(_card(), encoding="utf-8")

    [card] = list(iter_html_cards(path))

    assert card.name == "Café icon"
    assert card.pack_identifier == "BaseGame"
    assert card.pack_display_name == "Base Game"
    assert card.resource_key_text == "00000001:00000002:FFFFFFFFFFFFFFFF"
    assert card.image_count == 1
    assert card.source_texture_format == "DST5"
    assert card.source_mip_metadata == "No Mips"
    assert (card.source_width, card.source_height) == (3, 2)
    assert card.image_slots == ()
    assert card.structurally_complete


def test_parser_keeps_incomplete_and_missing_fields_for_explicit_skip_reasons(
    tmp_path: Path,
) -> None:
    path = tmp_path / "catalog.html"
    path.write_text(
        _card(pack=None, key=None, complete=False),
        encoding="utf-8",
    )

    [card] = list(iter_html_cards(path))

    assert not card.structurally_complete
    assert card.pack_identifier is None
    assert card.resource_key_text is None
    assert card.image_count == 1


def test_parser_requires_at_least_one_catalog_card(tmp_path: Path) -> None:
    path = tmp_path / "not-a-catalog.html"
    path.write_text("<html><body>No catalog here</body></html>", encoding="utf-8")

    with pytest.raises(HtmlCatalogFormatError, match="no div elements"):
        list(iter_html_cards(path))


def test_input_preflight_rejects_oversized_markup_and_empty_files(
    tmp_path: Path,
) -> None:
    oversized = tmp_path / "oversized.html"
    oversized.write_text(f'<div title="{"x" * 140_000}"></div>', encoding="utf-8")
    empty = tmp_path / "empty.html"
    empty.touch()

    with pytest.raises(HtmlCatalogInputError, match="markup token"):
        inspect_html_source(oversized)
    with pytest.raises(HtmlCatalogInputError, match="empty"):
        inspect_html_source(empty)


def test_import_round_trip_preserves_uint64_key_and_supports_search_and_pack_filter(
    tmp_path: Path,
) -> None:
    service, _repository = _service(tmp_path)
    path = tmp_path / "catalog.html"
    path.write_text(
        _card()
        + _card(
            name="Space icon",
            pack="EP01",
            key="00000003:00000004:8000000000000001",
        ),
        encoding="utf-8",
    )

    summary = service.import_html(path)
    by_name = service.search("café", pack_identifier="BaseGame")
    by_key = service.search("8000000000000001")

    assert summary.records_inserted == 2
    assert summary.records_skipped == 0
    assert len(service.list_packs()) == 2
    assert len(by_name) == 1
    assert by_name[0].name == "Café icon"
    assert by_name[0].resource_key.instance == 0xFFFFFFFFFFFFFFFF
    assert by_key[0].resource_key.instance == 0x8000000000000001
    assert service.image_path(by_name[0], thumbnail=True).is_file()
    assert service.image_path(by_name[0]).is_file()


def test_bad_keys_images_and_incomplete_cards_are_reported_as_skips(
    tmp_path: Path,
) -> None:
    service, _repository = _service(tmp_path)
    path = tmp_path / "catalog.html"
    path.write_text(
        _card(name="Good")
        + _card(name="Bad key", key="not-a-key")
        + _card(
            name="Bad base64",
            image="data:image/png;base64,%%%",
        )
        + _card(
            name="External",
            image="https://example.invalid/icon.png",
        )
        + _card(name="Incomplete", complete=False),
        encoding="utf-8",
    )

    summary = service.import_html(path)

    assert summary.cards_seen == 5
    assert summary.records_inserted == 1
    assert summary.records_skipped == 4
    assert summary.skipped_by_reason == {
        "incomplete_card": 1,
        "invalid_base64": 1,
        "missing_or_ambiguous_resource_key": 1,
        "unsupported_or_external_image": 1,
    }


def test_damaged_png_and_excessive_dimensions_are_skipped(
    tmp_path: Path,
) -> None:
    service, _repository = _service(tmp_path)

    def png_header(width: int, height: int) -> str:
        payload = (
            b"\x89PNG\r\n\x1a\n"
            + b"\x00" * 8
            + width.to_bytes(4, "big")
            + height.to_bytes(4, "big")
        )
        return "data:image/png;base64," + base64.b64encode(payload).decode()

    path = tmp_path / "damaged-images.html"
    path.write_text(
        _card(name="Good PNG")
        + _card(name="Damaged PNG", image=png_header(3, 2))
        + _card(name="Huge PNG", image=png_header(8193, 2)),
        encoding="utf-8",
    )

    summary = service.import_html(path)

    assert summary.records_inserted == 1
    assert summary.skipped_by_reason == {
        "image_decode_failed": 1,
        "image_dimension_limit": 1,
    }


def test_reimport_updates_records_without_duplicates_and_search_escapes_wildcards(
    tmp_path: Path,
) -> None:
    service, _repository = _service(tmp_path)
    path = tmp_path / "catalog.html"
    path.write_text(_card(name="100% icon"), encoding="utf-8")

    first = service.import_html(path)
    second = service.import_html(path)

    assert first.records_inserted == 1
    assert second.records_inserted == 0
    assert second.records_updated == 1
    assert second.source_id == first.source_id
    assert len(service.search("%")) == 1
    assert len(service.search("_")) == 0


def test_cache_limit_rejects_import_without_committing_records(
    tmp_path: Path,
) -> None:
    service, repository = _service(tmp_path, max_cache_bytes=1)
    path = tmp_path / "catalog.html"
    path.write_text(_card(), encoding="utf-8")

    with pytest.raises(IconCatalogCacheLimitError, match="cache limit"):
        service.import_html(path)

    assert service.search() == []
    assert repository.cache_usage_bytes() == 0


def test_streaming_parser_memory_stays_bounded_for_large_html(
    tmp_path: Path,
) -> None:
    path = tmp_path / "large.html"
    card = _card(name="A" * 4000)
    path.write_text(card * 1000, encoding="utf-8")

    tracemalloc.start()
    count = sum(1 for _ in iter_html_cards(path))
    _current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    assert count == 1000
    assert path.stat().st_size > 4_000_000
    assert peak < 8 * 1024 * 1024


def test_icon_browser_returns_selected_record_only_after_confirmation(
    tmp_path: Path,
    qt_app: QApplication,
) -> None:
    del qt_app
    service, _repository = _service(tmp_path)
    path = tmp_path / "catalog.html"
    path.write_text(_card(), encoding="utf-8")
    service.import_html(path)

    dialog = IconBrowserDialog(service)
    assert dialog.results.count() == 1
    assert not dialog.ok_button.isEnabled()
    dialog.results.setCurrentRow(0)
    selected_id = UUID(
        dialog.results.currentItem().data(Qt.ItemDataRole.UserRole)
    )

    assert dialog.selected_record is not None
    assert dialog.selected_record.record_id == selected_id
    assert dialog.ok_button.isEnabled()
    dialog.ok_button.click()
    assert dialog.result() == QDialog.DialogCode.Accepted


def test_main_window_import_action_uses_background_worker(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    qt_app: QApplication,
) -> None:
    source = tmp_path / "catalog.html"
    source.write_text(_card(), encoding="utf-8")
    service, _repository = _service(tmp_path / "app-data")
    monkeypatch.setattr(
        "presentation.main_window.QFileDialog.getOpenFileName",
        Mock(return_value=(str(source), "HTML files")),
    )
    window = MainWindow(
        ProjectService(ProjectRepository()),
        icon_catalog_service=service,
    )

    window.import_icons_action.trigger()

    assert not window.import_icons_action.isEnabled()
    deadline = time.monotonic() + 10
    while window._icon_import_thread is not None and time.monotonic() < deadline:
        qt_app.processEvents()
        time.sleep(0.005)
    qt_app.processEvents()

    assert window._icon_import_thread is None
    assert service.search("Café")
    assert window.import_icons_action.isEnabled()
    assert "Icon catalog imported" in window.message_label.text()
    window.close()
