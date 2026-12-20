import struct
import unittest

from sims4.strings.stbl import (
    STBLFormatError,
    StringTableEntry,
    parse_stbl,
    serialize_stbl,
)


class STBLTests(unittest.TestCase):
    def test_round_trip_utf8_and_empty_values(self) -> None:
        entries = (
            StringTableEntry(0x12345678, "Label"),
            StringTableEntry(0x90ABCDEF, "Пример"),
            StringTableEntry(0x00000001, ""),
        )
        total_string_length = sum(
            len(entry.value.encode("utf-8")) + 1 for entry in entries
        )

        expected = bytearray(
            struct.pack(
                "<4sHBQ2sI",
                b"STBL",
                5,
                0,
                3,
                b"\x00\x00",
                total_string_length,
            )
        )
        for entry in entries:
            value = entry.value.encode("utf-8")
            expected.extend(struct.pack("<IBH", entry.key, 0, len(value)))
            expected.extend(value)

        payload = serialize_stbl(entries)
        self.assertEqual(payload, bytes(expected))
        self.assertEqual(parse_stbl(payload), entries)

    def test_round_trip_maximum_utf8_entry_length(self) -> None:
        ascii_entry = StringTableEntry(0, "x" * 0xFFFF)
        unicode_entry = StringTableEntry(0xFFFFFFFF, "я" * 0x7FFF + "a")

        payload = serialize_stbl((ascii_entry, unicode_entry))

        self.assertEqual(len(ascii_entry.value.encode("utf-8")), 0xFFFF)
        self.assertEqual(len(unicode_entry.value.encode("utf-8")), 0xFFFF)
        self.assertEqual(parse_stbl(payload), (ascii_entry, unicode_entry))
        rewritten = serialize_stbl(parse_stbl(payload))
        self.assertEqual(parse_stbl(rewritten), (ascii_entry, unicode_entry))
        self.assertEqual(rewritten, payload)

    def test_round_trip_format_tokens_without_interpreting_them(self) -> None:
        entry = StringTableEntry(
            0x12345678,
            "Hi {0}, %s, %%1$s, {name}, <b>text</b>!",
        )

        payload = serialize_stbl((entry,))

        self.assertEqual(parse_stbl(payload), (entry,))
        rewritten = serialize_stbl(parse_stbl(payload))
        self.assertEqual(parse_stbl(rewritten), (entry,))
        self.assertEqual(rewritten, payload)

    def test_rejects_unsupported_header_and_entry_flags(self) -> None:
        payload = bytearray(serialize_stbl((StringTableEntry(1, "value"),)))

        invalid_version = bytearray(payload)
        struct.pack_into("<H", invalid_version, 4, 4)
        with self.assertRaisesRegex(STBLFormatError, "Unsupported STBL version"):
            parse_stbl(invalid_version)

        invalid_flags = bytearray(payload)
        invalid_flags[21 + 4] = 1
        with self.assertRaisesRegex(STBLFormatError, "unsupported flags"):
            parse_stbl(invalid_flags)

    def test_rejects_truncated_file_header(self) -> None:
        payload = serialize_stbl((StringTableEntry(1, "value"),))

        with self.assertRaisesRegex(STBLFormatError, "header is truncated"):
            parse_stbl(payload[:20])

    def test_rejects_nonzero_reserved_header_bytes(self) -> None:
        payload = bytearray(serialize_stbl(()))
        payload[15] = 1

        with self.assertRaisesRegex(STBLFormatError, "reserved header bytes"):
            parse_stbl(payload)

    def test_rejects_internal_compression_flag(self) -> None:
        payload = bytearray(serialize_stbl(()))
        payload[6] = 1

        with self.assertRaisesRegex(STBLFormatError, "Internally compressed"):
            parse_stbl(payload)

    def test_rejects_mismatched_string_length(self) -> None:
        payload = bytearray(serialize_stbl((StringTableEntry(1, "value"),)))
        struct.pack_into("<I", payload, 17, 1)

        with self.assertRaisesRegex(STBLFormatError, "string length does not match"):
            parse_stbl(payload)

    def test_rejects_entry_count_mismatch(self) -> None:
        payload = bytearray(serialize_stbl((StringTableEntry(1, "value"),)))
        struct.pack_into("<Q", payload, 7, 2)

        with self.assertRaisesRegex(STBLFormatError, "entry count exceeds"):
            parse_stbl(payload)

    def test_rejects_malformed_entry_headers(self) -> None:
        truncated_entry_header = bytearray(
            struct.pack("<4sHBQ2sI", b"STBL", 5, 0, 2, b"\x00\x00", 8)
        )
        truncated_entry_header.extend(struct.pack("<IBH", 1, 0, 7))
        truncated_entry_header.extend(b"1234567")

        with self.assertRaisesRegex(STBLFormatError, "entry 1 header is truncated"):
            parse_stbl(truncated_entry_header)

        payload = serialize_stbl((StringTableEntry(1, "value"),))
        invalid_value_length = bytearray(payload)
        struct.pack_into("<H", invalid_value_length, 26, 0xFFFF)
        with self.assertRaisesRegex(STBLFormatError, "value is truncated"):
            parse_stbl(invalid_value_length)

    def test_rejects_invalid_entries_and_trailing_data(self) -> None:
        payload = serialize_stbl((StringTableEntry(1, "value"),))
        with self.assertRaisesRegex(STBLFormatError, "Unexpected trailing bytes"):
            parse_stbl(payload + b"\x00")

        invalid_utf8 = bytearray(
            struct.pack("<4sHBQ2sI", b"STBL", 5, 0, 1, b"\x00\x00", 2)
        )
        invalid_utf8.extend(struct.pack("<IBH", 1, 0, 1))
        invalid_utf8.extend(b"\xff")
        with self.assertRaisesRegex(STBLFormatError, "not valid UTF-8"):
            parse_stbl(invalid_utf8)

        with self.assertRaisesRegex(STBLFormatError, "Duplicate STBL key"):
            serialize_stbl((StringTableEntry(1, "same"), StringTableEntry(1, "key")))
        with self.assertRaisesRegex(STBLFormatError, "exceeds the uint16 string limit"):
            serialize_stbl((StringTableEntry(1, "x" * 0x10000),))


if __name__ == "__main__":
    unittest.main()
