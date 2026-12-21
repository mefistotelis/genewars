"""Stored GX neighbour lookups (A10 Route A1). Real shipped data unless a test says it uses a fixture."""
import gzip
import hashlib
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

from atlas import similarity_gx as gx
from test_cli import cli

BASE = 0x10000  # LE object 1 base in every covered build
SHA = {"gw.j": "824bcf84a6bff6f3b98ec8eb94e376b37ee55eb0a2fa1dbbb3d4a3b6f3249d1e",
       "gw.demo1": "6a144c70b3ab60d8234507712bc8f165066657cb3517fd8d666d83b63c8be2bf",
       "gw.demo2": "42d54a3e1ebb0d2e15664fa69ba10cc5899d3737dbdbedc8bfa389da6399d1c7",
       "s.j": "76f872bcca0b1b68b6681af8ea68935eb06a457f3f2d1a6999079dd762ba984a",
       "s.v11": "67a0e626aeaf6d56ea4f2504e3c05ccfa7259997c8efc37ed8638c15dcab9b32"}


def unit_ids(found):
    return [u["unit"]["id"] for u in found["units"]]


class AddressTests(unittest.TestCase):
    def test_mid_unit_address_in_several_builds(self):
        cases = [("gw.j", 0x17, "er2/gw.j/1/00000003", [3, 89]),
                 ("gw.v11", 0x74, "er2/gw.v11/1/00000060", [96, 141]),
                 ("gw.demo2", 0x74, "er2/gw.d2/1/00000060", [96, 141]),
                 ("s.j", 0x17, "er2/s.j/1/00000003", [3, 52]),
                 ("s.v11", 0x4D, "sr_research/s.r/1/00000039", [57, 518])]
        for build, offset, unit, span in cases:
            with self.subTest(build=build):
                found = gx.lookup(build, va=BASE + offset)
                self.assertEqual(found["outcome"], "candidates")
                self.assertEqual(unit_ids(found), [unit])
                one = found["units"][0]["unit"]
                self.assertEqual(one["spans"], [span])
                self.assertEqual(one["object_base"], "0x10000")
                self.assertEqual(len(found["units"][0]["candidates"]), 10)
                self.assertEqual(found["label"], "candidate (LEAD, authority NONE, not an identity)")

    def test_address_is_not_only_a_start_and_equals_obj_offset_and_id_forms(self):
        by_va = gx.lookup("gw.v11", va=BASE + 0x74)
        by_offset = gx.lookup("gw.v11", obj=1, offset=0x74)
        by_id = gx.lookup(unit_id="er2/gw.v11/1/00000060")
        self.assertEqual(by_va["units"], by_offset["units"])
        self.assertEqual(by_va["units"], by_id["units"])
        self.assertEqual(unit_ids(gx.lookup("gw.v11", va=BASE + 0x60)), ["er2/gw.v11/1/00000060"])

    def test_gx_key_aliases_resolve_to_the_same_build(self):
        self.assertEqual(gx.lookup("gw.d1", va=BASE + 0x74)["units"], gx.lookup("gw.demo1", va=BASE + 0x74)["units"])
        self.assertEqual(gx.lookup("s.r", va=BASE + 0x4D)["units"], gx.lookup("s.v11", va=BASE + 0x4D)["units"])

    def test_missing_addresses_are_not_indexed(self):
        gap = gx.lookup("gw.v11", va=BASE + 1)             # before the first unit (starts at 3)
        self.assertEqual(gap["outcome"], "not_indexed")
        self.assertEqual(gap["units"], [])
        self.assertIn("not inside any stored unit", gap["reason"])
        below = gx.lookup("gw.v11", va=0x5)                # out of every object
        self.assertEqual(below["outcome"], "not_indexed")
        self.assertIn("outside every LE object", below["reason"])
        self.assertEqual(gx.lookup("gw.v11", va=0xFFFFFF)["outcome"], "not_indexed")
        self.assertEqual(gx.lookup("gw.v11", obj=9, offset=0)["outcome"], "not_indexed")
        self.assertEqual(gx.lookup("gw.v11", obj=2, offset=0)["outcome"], "not_indexed")   # object not covered
        self.assertEqual(gx.lookup("gw.j", obj=1, offset=395087)["outcome"], "not_indexed")  # between spans
        self.assertEqual(gx.lookup(unit_id="er2/gw.v11/1/00000001")["outcome"], "not_indexed")

    def test_unknown_build_is_not_indexed_not_an_error(self):
        found = gx.lookup("gw.v99", va=BASE)
        self.assertEqual(found["outcome"], "not_indexed")
        self.assertEqual(len(found["covered_builds"]), 7)

    def test_overlapping_units_are_all_returned_and_none_chosen(self):
        # gw.j 0x60280 and 0x60750 both cover offset 394316..395087.
        found = gx.lookup("gw.j", va=BASE + 394500)
        self.assertEqual(unit_ids(found), ["er2/gw.j/1/00060280", "er2/gw.j/1/00060750"])
        self.assertTrue(found["ambiguous"])
        self.assertIn("none is chosen", found["ambiguity_note"])
        self.assertEqual(found["unit_outcomes"], ["candidates", "candidates"])
        # a second span of a multi-span unit still resolves to that unit, with all of its spans shown
        second = gx.lookup("gw.j", obj=1, offset=395095)
        self.assertEqual(unit_ids(second), ["er2/gw.j/1/00060750"])
        self.assertEqual(len(second["units"][0]["unit"]["spans"]), 3)

    def test_ties_are_reported_never_resolved(self):
        found = gx.lookup("gw.v11", va=BASE + 3)
        one = found["units"][0]
        self.assertEqual(one["ties"][0], {"cosine": 1.0, "ranks": [1, 2, 3]})
        top = one["candidates"][0]
        self.assertEqual(top["tied_with_ranks"], [2, 3])
        self.assertIn("none is preferred", one["tie_note"])

    def test_cross_build_candidate_keeps_pinned_identity(self):
        found = gx.lookup("gw.v11", va=BASE + 0x74)
        top = found["units"][0]["candidates"][0]
        self.assertEqual(top["id"], "er2/gw.d1/1/00000060")
        self.assertEqual(top["build"], {"atlas_key": "gw.demo1", "gx_key": "gw.d1", "family": "GW",
                                        "upstream_file": "gw-genewars-demo1-aug_1996.exe", "sha256": SHA["gw.demo1"]})
        for field in ("rank", "cosine", "size_ratio", "call_jaccard", "shared_constants", "exact_text", "label",
                      "spans", "va_spans", "object", "object_base"):
            self.assertIn(field, top)
        self.assertEqual(found["units"][0]["unit"]["build"]["sha256"],
                         "2a0a51a5a8170cb7555cc0a745c08ed371c1500503d5cec08d77190d39822a3f")
        # S: the GX s.r candidate is the S retail blob, pinned as Atlas s.v11
        s = gx.lookup("s.j", va=BASE + 0x17)["units"][0]["candidates"][0]
        self.assertEqual((s["build"]["gx_key"], s["build"]["atlas_key"], s["build"]["sha256"]),
                         ("s.r", "s.v11", SHA["s.v11"]))
        for unit in found["units"]:
            self.assertNotEqual(unit["candidates"][0]["build"]["gx_key"], "gw.v11")

    def test_hits_carry_limits_and_provenance_and_no_identity_wording(self):
        found = gx.lookup("gw.j", va=BASE + 0x17)
        text = " ".join(found["limitations"])
        for phrase in ("masked", "truncated", "three in four", "UNKNOWN", "frozen", "2026-11-10"):
            self.assertIn(phrase, text)
        prov = found["provenance"]
        self.assertEqual(prov["generator_rule_version"], "gx-neighbours-1")
        self.assertNotIn("generator_git_rev", prov)
        self.assertNotIn("exporter_git_rev", prov)
        self.assertEqual(prov["generation"]["regeneration"], "not supported externally (private exporter and inputs)")
        self.assertEqual(prov["generation"]["model"]["ollama_digest"],
                         "63bc01b981da0e235c5000ff58c8ea807d270ce57cb3aa4a536123b932cae5b2")
        self.assertEqual(prov["source_sha256"]["neighbours_gw.jsonl"],
                         "09955d37fc1e9a90360d1332a1d83a786b54a99905cb2002fd8a4ad62d1922ae")
        self.assertIn("units.jsonl.gz", prov["dataset_sha256"])
        dumped = json.dumps(found).lower()
        for banned in ('"name"', "identity confirmed", '"match"', "matches"):
            self.assertNotIn(banned, dumped)


class FixtureTests(unittest.TestCase):
    """Small fixture in the shipped format: one unit with no stored neighbours."""

    def make(self, folder):
        units = [{"id": "er2/gw.j/1/00000010", "build": "gw.j", "object": 1, "spans": [[16, 32]]},
                 {"id": "er2/gw.v11/1/00000010", "build": "gw.v11", "object": 1, "spans": [[16, 32]]}]
        files = {
            "units.jsonl.gz": gzip.compress("".join(json.dumps(u) + "\n" for u in units).encode(), mtime=0),
            "neighbours_gw.jsonl.gz": gzip.compress(
                (json.dumps([1, [[0, 0.5, 0, 1.0, None, 0]]]) + "\n" + json.dumps([0, []]) + "\n").encode(), mtime=0),
            "neighbours_sexe.jsonl.gz": gzip.compress(b"", mtime=0)}
        for name, data in files.items():
            (folder / name).write_bytes(data)
        shutil.copy(gx.DATA / "builds.json", folder / "builds.json")
        files["builds.json"] = (folder / "builds.json").read_bytes()
        manifest = json.loads((gx.DATA / "MANIFEST.json").read_text())
        manifest["files"] = {n: {"sha256": hashlib.sha256(d).hexdigest(), "bytes": len(d), "rows": 0}
                             for n, d in files.items()}
        manifest["files"]["units.jsonl.gz"]["rows"] = 2
        (folder / "MANIFEST.json").write_text(json.dumps(manifest))

    def test_indexed_no_candidates_is_distinct(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self.make(folder)
            found = gx.lookup("gw.j", va=BASE + 20, folder=folder)
            self.assertEqual(found["outcome"], "indexed_no_candidates")
            self.assertEqual(found["units"][0]["candidates"], [])
            self.assertEqual(found["units"][0]["outcome"], "indexed_no_candidates")
            self.assertEqual(gx.lookup("gw.j", va=BASE + 40, folder=folder)["outcome"], "not_indexed")
            other = gx.lookup("gw.v11", va=BASE + 20, folder=folder)
            self.assertEqual(other["outcome"], "candidates")
            self.assertEqual(other["units"][0]["candidates"][0]["id"], "er2/gw.j/1/00000010")
            self.assertEqual(other["units"][0]["candidates"][0]["call_jaccard"], None)


class IntegrityTests(unittest.TestCase):
    def test_shipped_manifest_verifies(self):
        manifest = gx.verify()
        self.assertEqual(manifest["files"]["units.jsonl.gz"]["rows"], 21790)
        self.assertEqual(manifest["files"]["neighbours_gw.jsonl.gz"]["rows"], 18500)
        self.assertEqual(manifest["files"]["neighbours_sexe.jsonl.gz"]["rows"], 3290)

    def test_tampered_file_fails_verification(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp) / "similar"
            shutil.copytree(gx.DATA, folder)
            path = folder / "neighbours_sexe.jsonl.gz"
            data = bytearray(path.read_bytes())
            data[len(data) // 2] ^= 1
            path.write_bytes(bytes(data))
            with self.assertRaises(ValueError) as caught:
                gx.lookup("s.j", va=BASE + 0x17, folder=folder)
            self.assertIn("MANIFEST", str(caught.exception))
            run = cli("similar", "--build", "s.j", "--va", "0x10017", "--data", str(folder))
            self.assertEqual(run.returncode, 2)
            self.assertIn("sha256 mismatch", run.stderr)

    def test_shipped_data_has_no_private_text_or_code(self):
        paths = (b"C:/", b"C:\\", b"Users", b"Admin", b"artifacts", b"Desktop", b"\\", b"\r")
        content = (b"listing", b"mnemonic", b"instructions", b"embedding", b"vector", b"bytes")
        for path in sorted(gx.DATA.iterdir()):
            raw = path.read_bytes()
            data = gzip.decompress(raw) if path.suffix == ".gz" else raw
            for needle in paths + (content if path.suffix == ".gz" else ()):
                self.assertNotIn(needle, data, f"{path.name} contains {needle!r}")
        unit_keys = {tuple(sorted(json.loads(line))) for line in
                     gzip.decompress((gx.DATA / "units.jsonl.gz").read_bytes()).decode().splitlines()}
        self.assertEqual(unit_keys, {("build", "id", "object", "spans")})


class CommandTests(unittest.TestCase):
    def test_cli_forms(self):
        by_va = json.loads(cli("similar", "--build", "gw.v11", "--va", "0x10074").stdout)
        by_off = json.loads(cli("similar", "--source", "gx", "--build", "gw.v11", "--obj", "1", "--offset", "0x74").stdout)
        by_id = json.loads(cli("similar", "--id", "er2/gw.v11/1/00000060").stdout)
        self.assertEqual(by_va["units"], by_off["units"])
        self.assertEqual(by_va["units"], by_id["units"])
        missing = cli("similar", "--build", "gw.v11", "--va", "0x10001")
        self.assertEqual(missing.returncode, 0, missing.stderr)
        self.assertEqual(json.loads(missing.stdout)["outcome"], "not_indexed")

    def test_split_merge_lookup_still_works_and_is_selectable(self):
        for extra in ((), ("--source", "split-merge")):
            run = cli("similar", *extra, "--build", "v10", "--va", "0x3ff40")
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(json.loads(run.stdout)["candidates"], ["0x2d220", "0x2d460"])
        bad = cli("similar", "--source", "split-merge", "--build", "gw.v11", "--va", "0x10074")
        self.assertEqual(bad.returncode, 2)


if __name__ == "__main__":
    unittest.main()
