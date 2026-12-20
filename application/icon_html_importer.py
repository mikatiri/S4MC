"""Bounded, non-executing parser for Sims 4 Studio icon catalog HTML."""

import hashlib
import mmap
import re
from collections.abc import Iterator
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path

MAX_HTML_BYTES = 256 * 1024 * 1024
MAX_MARKUP_TOKEN_BYTES = 128 * 1024
MAX_CARD_TEXT_CHARS = 64 * 1024
MAX_CATALOG_CARDS = 100_000
READ_CHUNK_CHARS = 64 * 1024

_RESOURCE_KEY_RE = re.compile(
    r"(?i)\b([0-9a-f]{8}):([0-9a-f]{8}):([0-9a-f]{16})\b"
)
_TEXTURE_INFO_RE = re.compile(
    r"(?i)\b([A-Z0-9]+)\s*(?:\(([^)]*)\))?\s*(\d{1,5})\s*x\s*(\d{1,5})\b"
)
_SLOT_LABELS = ("icon", "pie_menu_icon", "instance_display_icon")


class HtmlCatalogInputError(Exception):
    """Raised when an HTML catalog file is unsafe or cannot be read."""


class HtmlCatalogFormatError(Exception):
    """Raised when an HTML file does not contain a recognizable catalog."""


@dataclass(frozen=True, slots=True)
class HtmlSourceInfo:
    size_bytes: int
    sha256: str


@dataclass(frozen=True, slots=True)
class RawIconCard:
    name: str
    pack_identifier: str | None
    pack_display_name: str | None
    resource_key_text: str | None
    image_data_url: str | None
    image_count: int
    source_texture_format: str | None
    source_mip_metadata: str | None
    source_width: int | None
    source_height: int | None
    image_slots: tuple[str, ...]
    structurally_complete: bool
    text_too_large: bool


def inspect_html_source(path: Path) -> HtmlSourceInfo:
    source = Path(path).expanduser()
    try:
        if not source.is_file():
            raise HtmlCatalogInputError(f"HTML catalog is not a file: {source}")
        size_bytes = source.stat().st_size
        if size_bytes == 0:
            raise HtmlCatalogInputError("HTML catalog is empty")
        if size_bytes > MAX_HTML_BYTES:
            raise HtmlCatalogInputError(
                f"HTML catalog exceeds the {MAX_HTML_BYTES}-byte limit"
            )
        with source.open("rb") as stream, mmap.mmap(
            stream.fileno(), 0, access=mmap.ACCESS_READ
        ) as mapped:
            _check_markup_token_sizes(mapped)
            digest = hashlib.sha256(mapped).hexdigest()
    except (OSError, ValueError) as error:
        raise HtmlCatalogInputError(
            f"Could not inspect HTML catalog '{source}': {error}"
        ) from error
    return HtmlSourceInfo(size_bytes=size_bytes, sha256=digest)


def _check_markup_token_sizes(source: mmap.mmap) -> None:
    position = 0
    source_size = len(source)
    while True:
        start = source.find(b"<", position)
        if start < 0:
            return
        if source[start : start + 4] == b"<!--":
            end = source.find(b"-->", start + 4)
            if end < 0:
                raise HtmlCatalogInputError("HTML catalog has an unterminated comment")
            if end + 3 - start > MAX_MARKUP_TOKEN_BYTES:
                raise HtmlCatalogInputError(
                    "HTML catalog contains a markup token over the size limit"
                )
            position = end + 3
            continue

        cursor = start + 1
        quote: int | None = None
        while cursor < source_size:
            if quote is not None:
                quote_end = source.find(bytes((quote,)), cursor)
                if quote_end < 0:
                    raise HtmlCatalogInputError(
                        "HTML catalog contains an unterminated attribute"
                    )
                if quote_end - start + 1 > MAX_MARKUP_TOKEN_BYTES:
                    raise HtmlCatalogInputError(
                        "HTML catalog contains a markup token over the size limit"
                    )
                cursor = quote_end + 1
                quote = None
                continue

            tag_end = source.find(b">", cursor)
            if tag_end < 0:
                raise HtmlCatalogInputError("HTML catalog contains an unterminated tag")
            double_quote = source.find(b'"', cursor, tag_end)
            single_quote = source.find(b"'", cursor, tag_end)
            quote_positions = [
                candidate
                for candidate in (double_quote, single_quote)
                if candidate >= 0
            ]
            if quote_positions:
                quote_position = min(quote_positions)
                if quote_position - start + 1 > MAX_MARKUP_TOKEN_BYTES:
                    raise HtmlCatalogInputError(
                        "HTML catalog contains a markup token over the size limit"
                    )
                quote = source[quote_position]
                cursor = quote_position + 1
                continue

            if tag_end - start + 1 > MAX_MARKUP_TOKEN_BYTES:
                raise HtmlCatalogInputError(
                    "HTML catalog contains a markup token over the size limit"
                )
            position = tag_end + 1
            break
        else:
            raise HtmlCatalogInputError("HTML catalog contains an unterminated tag")


class _IconCardParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._record: dict[str, object] | None = None
        self._record_depth = 0
        self._name_container_depth: int | None = None
        self._capture_name = False
        self._pending_text = ""
        self._completed: list[RawIconCard] = []
        self.cards_seen = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        classes = (attributes.get("class") or "").split()
        if tag == "div" and "icon-item" in classes:
            if self._record is not None:
                self._finish_card(structurally_complete=False)
            self.cards_seen += 1
            if self.cards_seen > MAX_CATALOG_CARDS:
                raise HtmlCatalogInputError(
                    f"HTML catalog exceeds the {MAX_CATALOG_CARDS}-card limit"
                )
            self._record = {
                "metadata_parts": [],
                "name_parts": [],
                "pack_identifier": None,
                "pack_display_name": None,
                "image_data_url": None,
                "image_count": 0,
                "source_texture_format": None,
                "source_mip_metadata": None,
                "source_width": None,
                "source_height": None,
                "text_chars": 0,
                "text_too_large": False,
            }
            self._record_depth = 1
            self._name_container_depth = None
            self._capture_name = False
            return

        self._flush_text()
        if self._record is None:
            return
        if tag == "div":
            self._record_depth += 1
            if "icon-name" in classes:
                self._name_container_depth = self._record_depth
            if "pack-icon" in classes:
                self._record["pack_identifier"] = next(
                    (value for value in classes if value != "pack-icon"), None
                )
                self._record["pack_display_name"] = attributes.get("title")
        elif tag == "span" and self._name_container_depth is not None:
            self._capture_name = True
        elif tag == "img":
            self._record["image_count"] = int(self._record["image_count"]) + 1
            if self._record["image_data_url"] is None:
                self._record["image_data_url"] = attributes.get("src")

    def handle_endtag(self, tag: str) -> None:
        self._flush_text()
        if self._record is None:
            return
        if tag == "span":
            self._capture_name = False
        elif tag == "div":
            if self._name_container_depth == self._record_depth:
                self._name_container_depth = None
            self._record_depth -= 1
            if self._record_depth == 0:
                self._finish_card(structurally_complete=True)

    def handle_data(self, data: str) -> None:
        if self._record is None:
            return
        text_chars = int(self._record["text_chars"]) + len(data)
        self._record["text_chars"] = text_chars
        if text_chars > MAX_CARD_TEXT_CHARS:
            self._record["text_too_large"] = True
            self._pending_text = ""
            return
        self._pending_text += data

    def take_completed(self) -> list[RawIconCard]:
        completed, self._completed = self._completed, []
        return completed

    def finish_document(self) -> None:
        self.close()
        if self._record is not None:
            self._finish_card(structurally_complete=False)

    def _flush_text(self) -> None:
        if self._record is None or not self._pending_text:
            self._pending_text = ""
            return
        text = " ".join(self._pending_text.split())
        self._pending_text = ""
        if not text:
            return
        metadata_parts = self._record["metadata_parts"]
        name_parts = self._record["name_parts"]
        assert isinstance(metadata_parts, list)
        assert isinstance(name_parts, list)
        if self._capture_name:
            name_parts.append(text)
        else:
            metadata_parts.append(text)

    def _finish_card(self, structurally_complete: bool) -> None:
        self._flush_text()
        record = self._record
        self._record = None
        self._record_depth = 0
        self._name_container_depth = None
        self._capture_name = False
        if record is None:
            return
        metadata_parts = record["metadata_parts"]
        name_parts = record["name_parts"]
        assert isinstance(metadata_parts, list)
        assert isinstance(name_parts, list)
        full_text = " ".join(metadata_parts)
        keys = _RESOURCE_KEY_RE.findall(full_text)
        texture_info = _TEXTURE_INFO_RE.search(full_text)
        slots = tuple(
            slot
            for slot in _SLOT_LABELS
            if re.search(rf"(?<![A-Za-z0-9_]){slot}(?![A-Za-z0-9_])", full_text)
        )
        self._completed.append(
            RawIconCard(
                name=" ".join(name_parts).strip(),
                pack_identifier=record["pack_identifier"]
                if isinstance(record["pack_identifier"], str)
                else None,
                pack_display_name=record["pack_display_name"]
                if isinstance(record["pack_display_name"], str)
                else None,
                resource_key_text=":".join(keys[0]) if len(keys) == 1 else None,
                image_data_url=record["image_data_url"]
                if isinstance(record["image_data_url"], str)
                else None,
                image_count=int(record["image_count"]),
                source_texture_format=texture_info.group(1)
                if texture_info is not None
                else None,
                source_mip_metadata=texture_info.group(2)
                if texture_info is not None
                else None,
                source_width=int(texture_info.group(3))
                if texture_info is not None
                else None,
                source_height=int(texture_info.group(4))
                if texture_info is not None
                else None,
                image_slots=slots,
                structurally_complete=structurally_complete,
                text_too_large=bool(record["text_too_large"]),
            )
        )


def iter_html_cards(path: Path) -> Iterator[RawIconCard]:
    parser = _IconCardParser()
    with Path(path).open("r", encoding="utf-8", errors="strict") as source:
        for chunk in iter(lambda: source.read(READ_CHUNK_CHARS), ""):
            parser.feed(chunk)
            yield from parser.take_completed()
    parser.finish_document()
    yield from parser.take_completed()
    if parser.cards_seen == 0:
        raise HtmlCatalogFormatError(
            "HTML file contains no div elements with class 'icon-item'"
        )
