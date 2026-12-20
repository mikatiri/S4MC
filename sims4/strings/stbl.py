"""Reader and writer for uncompressed Sims 4 STBL v5 resource payloads."""

from __future__ import annotations

import struct
from collections.abc import Iterable
from dataclasses import dataclass


_HEADER = struct.Struct("<4sHBQ2sI")
_ENTRY_HEADER = struct.Struct("<IBH")
_STBL_VERSION = 5
_MAX_KEY = 0xFFFFFFFF
_MAX_ENTRY_BYTES = 0xFFFF
_MAX_STRING_BYTES = 0xFFFFFFFF
_MAX_ENTRY_COUNT = 0xFFFFFFFFFFFFFFFF


class STBLFormatError(ValueError):
    """Raised when an STBL payload is invalid or uses unsupported fields."""


@dataclass(frozen=True, slots=True)
class StringTableEntry:
    key: int
    value: str


def parse_stbl(
    payload: bytes | bytearray | memoryview,
) -> tuple[StringTableEntry, ...]:
    """Parse an uncompressed STBL v5 payload.

    DBPF-level compression and locale selection are handled by other layers.
    """
    data = memoryview(payload)
    if len(data) < _HEADER.size:
        raise STBLFormatError("STBL header is truncated.")

    magic, version, compressed, entry_count, reserved, string_length = (
        _HEADER.unpack_from(data)
    )
    if magic != b"STBL":
        raise STBLFormatError("Invalid STBL signature.")
    if version != _STBL_VERSION:
        raise STBLFormatError(f"Unsupported STBL version: {version}.")
    if compressed != 0:
        raise STBLFormatError(
            "Internally compressed STBL payloads are unsupported."
        )
    if reserved != b"\x00\x00":
        raise STBLFormatError("STBL reserved header bytes must be zero.")
    if entry_count > (len(data) - _HEADER.size) // _ENTRY_HEADER.size:
        raise STBLFormatError("STBL entry count exceeds the available payload.")

    entries: list[StringTableEntry] = []
    seen_keys: set[int] = set()
    cursor = _HEADER.size
    observed_string_length = 0

    for index in range(entry_count):
        if len(data) - cursor < _ENTRY_HEADER.size:
            raise STBLFormatError(f"STBL entry {index} header is truncated.")
        key, flags, value_length = _ENTRY_HEADER.unpack_from(data, cursor)
        cursor += _ENTRY_HEADER.size

        if flags != 0:
            raise STBLFormatError(f"STBL entry {index} has unsupported flags.")
        if key in seen_keys:
            raise STBLFormatError(f"Duplicate STBL key: 0x{key:08X}.")
        if len(data) - cursor < value_length:
            raise STBLFormatError(f"STBL entry {index} value is truncated.")

        try:
            value = bytes(data[cursor : cursor + value_length]).decode("utf-8")
        except UnicodeDecodeError as error:
            raise STBLFormatError(
                f"STBL entry {index} is not valid UTF-8."
            ) from error

        cursor += value_length
        observed_string_length += value_length + 1
        seen_keys.add(key)
        entries.append(StringTableEntry(key, value))

    if observed_string_length != string_length:
        raise STBLFormatError("STBL string length does not match the entry data.")
    if cursor != len(data):
        raise STBLFormatError("Unexpected trailing bytes after STBL entries.")

    return tuple(entries)


def serialize_stbl(
    entries: Iterable[StringTableEntry],
) -> bytes:
    """Serialize entries as an uncompressed STBL v5 payload."""
    items = tuple(entries)
    if len(items) > _MAX_ENTRY_COUNT:
        raise STBLFormatError("STBL entry count exceeds the v5 limit.")

    encoded_entries: list[tuple[int, bytes]] = []
    seen_keys: set[int] = set()
    string_length = 0

    for index, entry in enumerate(items):
        if not isinstance(entry, StringTableEntry):
            raise TypeError(f"Entry {index} must be a StringTableEntry.")
        if isinstance(entry.key, bool) or not isinstance(entry.key, int):
            raise STBLFormatError(f"Entry {index} key must be an integer.")
        if not 0 <= entry.key <= _MAX_KEY:
            raise STBLFormatError(f"Entry {index} key is outside uint32 range.")
        if entry.key in seen_keys:
            raise STBLFormatError(f"Duplicate STBL key: 0x{entry.key:08X}.")
        if not isinstance(entry.value, str):
            raise STBLFormatError(f"Entry {index} value must be text.")

        try:
            value = entry.value.encode("utf-8")
        except UnicodeEncodeError as error:
            raise STBLFormatError(
                f"Entry {index} cannot be encoded as UTF-8."
            ) from error

        if len(value) > _MAX_ENTRY_BYTES:
            raise STBLFormatError(
                f"Entry {index} exceeds the uint16 string limit."
            )
        string_length += len(value) + 1
        if string_length > _MAX_STRING_BYTES:
            raise STBLFormatError("STBL string length exceeds the uint32 limit.")

        seen_keys.add(entry.key)
        encoded_entries.append((entry.key, value))

    payload = bytearray(
        _HEADER.pack(
            b"STBL",
            _STBL_VERSION,
            0,
            len(items),
            b"\x00\x00",
            string_length,
        )
    )
    for key, value in encoded_entries:
        payload.extend(_ENTRY_HEADER.pack(key, 0, len(value)))
        payload.extend(value)

    return bytes(payload)
