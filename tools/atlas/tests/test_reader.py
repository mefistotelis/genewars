"""Small invented structures exercise the same readers as the local file path."""
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from atlas.addresses import layout, locate
from atlas.index import digest, load, revision, save
from atlas.inputs import read_input
from atlas.map_reader import audit_map, read_map
from atlas.publics import read_publics
from atlas.query import at, find
from atlas.references import references, relocations


def sample():
    # One executable object with 16 stored bytes and 16 virtual bytes.
    data = bytearray(528)
    data[:2] = b"MZ"
    struct.pack_into("<I", data, 60, 64)
    data[64:66] = b"LE"
    for field, value in {0x14: 1, 0x28: 4096, 0x2c: 16, 0x40: 196, 0x44: 1,
                         0x48: 220, 0x68: 224, 0x6c: 232, 0x70: 239, 0x80: 512}.items():
        struct.pack_into("<I", data, 64 + field, value)
    struct.pack_into("<6I", data, 260, 32, 4096, 4, 1, 1, 0)
    data[284:288] = bytes.fromhex("00000100")
    struct.pack_into("<IIBBhBH", data, 288, 0, 7, 7, 0, 4, 1, 12)
    entries = b"".join(struct.pack("<IHHBB", offset, 1, 3, kind, 1) + name
                       for offset, kind, name in [(2, 4, b"A"), (2, 4, b"B"),
                                                  (20, 2, b"Z"), (32, 3, b"E")])
    size = 18 + len(entries)
    data += struct.pack("<4IH", 18, 18, size, size, 1) + entries
    data += struct.pack("<H4BHHI", 0x8386, 1, 0, 1, 0, 0, 0, size + 14)
    return data


def with_zero_page_object(flags=0x2043, start=2):
    # sample() plus a second object of 0x100 bytes that owns no LE page.
    data = sample()
    for field in (0x48, 0x68, 0x6c, 0x70, 0x80):
        struct.pack_into("<I", data, 64 + field, struct.unpack_from("<I", data, 64 + field)[0] + 24)
    struct.pack_into("<I", data, 64 + 0x44, 2)
    return data[:284] + struct.pack("<6I", 0x100, 0x2000, flags, start, 0, 0) + data[284:]


class ZeroPageObjectTests(unittest.TestCase):
    def test_accepted_form_is_all_virtual(self):
        objects = layout(with_zero_page_object())["objects"]
        self.assertEqual(objects[1]["backed"], 0)
        self.assertIsNone(locate(objects, va=0x2000)["file"])

    def test_executable_zero_page_object_is_refused(self):
        with self.assertRaisesRegex(ValueError, "zero-page"):
            layout(with_zero_page_object(flags=0x2045))

    def test_other_start_is_refused(self):
        with self.assertRaisesRegex(ValueError, "zero-page"):
            layout(with_zero_page_object(start=1))


def with_fixups(records, flags=0x2043):
    # with_zero_page_object() whose page-1 fixups are the given (kind, delta, object, offset) records.
    data = with_zero_page_object(flags=flags)
    image = layout(bytes(data))
    start, end = image["records"], image["records_end"]
    body = b"".join(struct.pack("<BBhBH", k, 0, d, o, off) for k, d, o, off in records)
    grow = len(body) - (end - start)
    assert grow >= 0 and not any(data[end:end + grow])
    data[start:end + grow] = body
    struct.pack_into("<I", data, image["fixups"] + 4, len(body))
    struct.pack_into("<I", data, 64 + 0x70, struct.unpack_from("<I", data, 64 + 0x70)[0] + grow)
    return bytes(data)


class OutOfObjectTargetTests(unittest.TestCase):
    """W-2: one typed out-of-object target per image, never read through."""

    def test_one_target_is_kept_typed(self):
        data = with_fixups([(7, 4, 2, 0x180)])
        image = layout(data)
        image["fixups"] = relocations(data, image)
        self.assertEqual(image["fixups"], [[4100, 2, 0x180, 4, 320]])
        hit, = references(image, 4100)
        self.assertEqual((hit["target_kind"], hit["target_va"], hit["excess"]), ("OUT_OF_OBJECT", None, 0x80))
        self.assertEqual(references(image, 0x2000 + 0x180), [])

    def test_second_site_is_refused(self):
        data = with_fixups([(7, 4, 2, 0x180), (7, 8, 2, 0x190)])
        with self.assertRaisesRegex(ValueError, "W-2 cap"):
            relocations(data, layout(data))

    def test_executable_or_16_bit_target_is_refused(self):
        for records, flags in (([(7, 4, 1, 0x40)], 0x2043), ([(5, 4, 2, 0x180)], 0x2043)):
            data = with_fixups(records, flags)
            with self.subTest(records=records), self.assertRaisesRegex(ValueError, "invalid relocation target"):
                relocations(data, layout(data))


class ReaderTests(unittest.TestCase):
    def setUp(self):
        self.data = sample()
        self.image = layout(self.data)
        self.objects = self.image["objects"]

    def test_roundtrip_and_physical_boundary(self):
        for pos in (0, 15):
            result = locate(self.objects, segment=1, offset=pos)
            self.assertEqual(result, locate(self.objects, file=512+pos))
            self.assertEqual(result, locate(self.objects, va=4096+pos))
        for pos in (16, 31):
            self.assertIsNone(locate(self.objects, va=4096+pos)["file"])

    def test_invalid_coordinates(self):
        for case in (dict(va=4128), dict(va=8193), dict(file=528), dict(file=511),
                     dict(va=4096, segment=2), dict(offset=2), dict(va=4097, file=513)):
            with self.subTest(case=case), self.assertRaises(ValueError):
                locate(self.objects, **case)

    def test_truncated_input(self):
        for length in (0, 16, 64, 260, 527):
            with self.assertRaises(ValueError):
                layout(self.data[:length])

    def test_wrong_page_order(self):
        self.data[286] = 3
        with self.assertRaisesRegex(ValueError, "page order"):
            layout(self.data)

    def test_relocations_do_not_claim_neighbour(self):
        self.image["fixups"] = relocations(self.data, self.image)
        self.assertEqual(self.image["fixups"], [[4100, 1, 12, 4, 296]])
        self.assertEqual(references(self.image, 4100), references(self.image, 4108))
        self.assertEqual(references(self.image, 4101), [])

    def test_refuse_unknown_fixups(self):
        self.data[297] = 0xff
        with self.assertRaisesRegex(ValueError, "unsupported relocation"):
            relocations(self.data, self.image)

    def test_publics_keep_aliases_markers_and_unknown_kinds(self):
        rows = read_publics(self.data, self.image)
        self.assertEqual([r["name"] for r in rows], list("ABZE"))
        self.assertEqual(rows[0]["va"], rows[1]["va"])
        self.assertEqual(rows[2]["status"], "unsupported kind")
        self.assertTrue(rows[3]["end_marker"])
        self.assertIsNone(rows[3]["va"])

    def test_refuse_partial_public_stream(self):
        self.data[528+18+9] = 250
        with self.assertRaisesRegex(ValueError, "record boundary"):
            read_publics(self.data, self.image)

    def test_map_keeps_bad_rows_and_aliases(self):
        data = b""" Address   Publics by Value
 0001:00001001 A
 0001:00001001 B
 0001:00001004 A
 malformed
 0001:00000004 C
Program entry point at 0001:00001001
"""
        rows, errors = read_map(data, self.objects)
        report = audit_map(rows, errors)
        self.assertEqual(report["shared_addresses"], {"0x1001": [2, 3]})
        self.assertEqual(report["repeated_names"], {"A": [2, 4]})
        self.assertEqual([e["line"] for e in errors], [5, 6])
        self.assertIsNone(rows[-1]["va"])
        with self.assertRaises(ValueError):
            read_map(b"0001:00001001 Fake", self.objects)

    def test_builds_stay_separate(self):
        left = dict(objects=self.objects, names=read_publics(self.data, self.image), fixups=[])
        right = dict(objects=self.objects, names=[], fixups=[])
        index = dict(images={"gw.j": left, "gw.v11": right}, files={})
        self.assertTrue(at(index, "gw.j", va=4098)["multiple_names"])
        self.assertFalse(at(index, "gw.v11", va=4098)["names_available"])
        result = find(index, "A")
        self.assertEqual(result["observations"]["gw.j"]["other_names_at_address"][0]["name"], "B")
        self.assertTrue(result["observations"]["gw.j"]["multiple"])
        self.assertEqual(result["observations"]["gw.v11"]["matches"], [])
        self.assertEqual(result["cross_build_identity"], "unresolved")
        self.assertFalse(find(index, "missing", "gw.j")["observations"]["gw.j"]["matches"])


class CacheTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=".")
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.path = self.folder / "index"
        self.index = dict(schema=1, reader=revision(), files={}, images={})

    def test_wrong_executable_and_alias(self):
        self.path.write_bytes(sample())
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            read_input("gw.j", self.path)
        self.index["files"]["map"] = read_input("map", self.path)[1]
        with self.assertRaisesRegex(ValueError, "aliases"):
            save(self.index, self.path)
        self.assertEqual(self.path.read_bytes(), sample())

    def test_interrupted_index_never_visible(self):
        with patch("atlas.index.publish", side_effect=OSError("interrupted")):
            with self.assertRaises(OSError):
                save(self.index, self.path)
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_refuse_corrupt_and_existing_index(self):
        save(self.index, self.path)
        with self.assertRaisesRegex(ValueError, "already exists"):
            save(self.index, self.path)
        self.path.write_text(json.dumps(dict(digest=digest({}), index=self.index)))
        with self.assertRaisesRegex(ValueError, "checksum"):
            load(self.path)

    def test_stale_reader(self):
        self.index["reader"] = "previous"
        save(self.index, self.path)
        with self.assertRaisesRegex(ValueError, "version"):
            load(self.path)
