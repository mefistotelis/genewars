import json
import unittest

from atlas import similarity
from test_cli import cli

TABLE = similarity.load()


class SimilarityTests(unittest.TestCase):
    def test_lead_one_merge(self):
        # v1.0 0x66240, 0x66300, 0x66360 -> v1.1 0x51710 (plan "two leads", first row).
        found = similarity.candidates(TABLE, "v11", 0x51710)
        self.assertEqual(found["candidates"], ["0x66240", "0x66300", "0x66360"])
        self.assertEqual(found["shape"], "one-to-many")
        self.assertTrue(found["consistent"])
        self.assertEqual(found["label"], similarity.LABEL)
        self.assertEqual(found["threshold"], 0.90)

    def test_lead_two_split(self):
        found = similarity.candidates(TABLE, "v10", 0x3FF40)
        self.assertEqual(found["candidates"], ["0x2d220", "0x2d460"])
        self.assertTrue(found["consistent"])

    def test_failed_alternative_second_piece_is_not_one_to_one(self):
        # Reading v1.1 0x2d460 as a standalone 1:1 match of 0x3ff40 fails: it shares the group.
        found = similarity.candidates(TABLE, "v11", 0x2D460)
        self.assertEqual(found["shape"], "many-to-one")
        self.assertEqual(found["group_here"], ["0x2d220", "0x2d460"])

    def test_boundary_shift_control(self):
        found = similarity.candidates(TABLE, "v10", 0x3FF50)
        self.assertEqual(found["candidates"], [])

    def test_dropping_supporting_link_stops_name(self):
        names = {("v10", 0x3FF40): "test_name"}
        self.assertEqual(similarity.carry(TABLE, names, "v10", 0x3FF40)["name"], "test_name")
        for drop in (("v10", 0x3FF40), ("v11", 0x2D460)):
            self.assertIsNone(similarity.carry(TABLE, names, "v10", 0x3FF40, drop=[drop])["name"])

    def test_cli(self):
        run = cli("similar", "--build", "v10", "--va", "0x3ff40")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("not an identity", json.loads(run.stdout)["label"])


if __name__ == "__main__":
    unittest.main()
