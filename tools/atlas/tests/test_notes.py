import json
import unittest

from atlas import notes
from test_cli import cli


class NotesTests(unittest.TestCase):
    def test_withdrawn_claim_returned_as_withdrawn(self):
        hits = notes.search(notes.build(), "LbSpriteDraw_ 0xD582C placement")["hits"]
        top = hits[0]
        self.assertEqual(top["path"], "ai/worked-example.md")
        self.assertEqual(top["status"], "withdrawn")
        for hit in hits:
            self.assertTrue(hit["path"] and hit["sha256"] and "revision" in hit)

    def test_only_public_sources(self):
        paths = {d["path"] for d in notes.build()}
        self.assertTrue(paths)
        self.assertTrue(all(not p.startswith(("tests/", "atlas/")) for p in paths))

    def test_vectors_documented_unavailable(self):
        run = cli("notes", "--query", "relocation")
        self.assertEqual(run.returncode, 0, run.stderr)
        result = json.loads(run.stdout)
        self.assertFalse(result["vectors"]["available"])
        self.assertTrue(result["vectors"]["reason"])

    def test_empty_query_refused(self):
        self.assertEqual(cli("notes", "--query", "!!").returncode, 2)


if __name__ == "__main__":
    unittest.main()
