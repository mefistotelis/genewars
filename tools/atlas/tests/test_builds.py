"""Seven-build coverage (A8). Real-file part runs with ATLAS_BIN set to the helpers bin/ folder."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from atlas.builds import BUILDS, inspect, report

# Per build: object (base, size, flags), relocation records, first memory-only VA.
EXPECTED = {
    "gw.j": ([(0x10000, 0xEBC30, 0x2045), (0x100000, 0x12C, 0x1045),
              (0x110000, 0xB35F0, 0x2043), (0x1D0000, 0x1350, 0x2043)], 25830, 0x129000),
    "gw.demo1": ([(0x10000, 0xE6330, 0x2045), (0x100000, 0x83, 0x45),
                  (0x110000, 0xAD4F0, 0x2043), (0x1C0000, 0x1350, 0x2043)], 26739, 0x123000),
    "gw.v10": ([(0x10000, 0xDE830, 0x2045), (0xF0000, 0x83, 0x45),
                (0x100000, 0xA9CC0, 0x2043), (0x1B0000, 0x1350, 0x2043)], 26883, 0x113000),
    "gw.demo2": ([(0x10000, 0xDE530, 0x2045), (0xF0000, 0x83, 0x45),
                  (0x100000, 0xA9BE0, 0x2043), (0x1B0000, 0x1350, 0x2043)], 26775, 0x113000),
    "gw.v11": ([(0x10000, 0xDE930, 0x2045), (0xF0000, 0x96, 0x45),
                (0x100000, 0xA8C50, 0x2043), (0x1B0000, 0x1350, 0x2043)], 25204, 0x113000),
}


class Pins(unittest.TestCase):
    def test_seven_distinct_pins_two_families(self):
        self.assertEqual(len(BUILDS), 7)
        self.assertEqual(len({pin for _, _, pin in BUILDS.values()}), 7)
        self.assertEqual(sorted(f for _, f, _ in BUILDS.values()).count("S"), 2)

    def test_wrong_bytes_refused_and_missing_reported(self):
        with TemporaryDirectory(dir=".") as folder:
            fake = Path(folder) / BUILDS["gw.v10"][0]
            fake.write_bytes(b"MZ" + bytes(100))
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                inspect("gw.v10", fake)
            fake.unlink()
            self.assertEqual(report(folder)["builds"]["gw.v10"]["coverage"], "missing")


@unittest.skipUnless(os.getenv("ATLAS_BIN"), "set ATLAS_BIN to the helpers bin/ folder")
class RealBuilds(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = report(os.environ["ATLAS_BIN"])["builds"]

    def test_gw_builds_each_meet_their_own_cases(self):
        for key, (objects, records, memory) in EXPECTED.items():
            with self.subTest(build=key):
                got = self.result[key]
                self.assertEqual(got["coverage"], "loaded")
                self.assertEqual([(o["base"], o["size"], o["flags"]) for o in got["objects"]], objects)
                self.assertEqual(got["relocation_records"], records)
                self.assertEqual(got["first_memory_only"]["va"], memory)
                self.assertIsNone(got["first_memory_only"]["file"])

    def test_s_family_loads_with_one_typed_out_of_object_target(self):
        # Zero-page object 3 (W-1) and one W-2 target each. Counts and rows were
        # recomputed without Atlas code: a8/s_independent_check.py (spec recount
        # plus the accepted UNITS-1-A4 le_w2 loader).
        cases = {"s.j": (9333, 0x10000 + 0x9B4E, 0x1813D1, 0xF331),
                 "s.v11": (9575, 0x10000 + 0x9ECE, 0x181321, 0xE1F1)}
        for key, (records, site, offset, excess) in cases.items():
            with self.subTest(build=key):
                got = self.result[key]
                self.assertEqual((got["family"], got["coverage"]), ("S", "loaded"))
                self.assertEqual(got["relocation_records"], records)
                self.assertEqual(got["objects"][2]["backed"], 0)
                ooo, = got["out_of_object"]
                self.assertEqual((ooo["site"], ooo["target_object"], ooo["target_offset"], ooo["excess"]),
                                 (site, 2, offset, excess))

    def test_gw_builds_have_no_out_of_object_target(self):
        for key in EXPECTED:
            with self.subTest(build=key):
                self.assertEqual(self.result[key]["out_of_object"], [])


if __name__ == "__main__":
    unittest.main()
