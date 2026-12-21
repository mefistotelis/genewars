"""Optional end-to-end checks. Run with ATLAS_BETA and ATLAS_V11 set."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


@unittest.skipUnless(os.getenv("ATLAS_BETA") and os.getenv("ATLAS_V11"),
                     "set ATLAS_BETA and ATLAS_V11 to run real-file tests")
class LocalFiles(unittest.TestCase):
    def run_cli(self, *args, code=0):
        result = subprocess.run([sys.executable, "-B", "-m", "atlas", *args],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, code, result.stderr)
        if code:
            self.assertEqual(result.stdout, "")
            return result.stderr
        return json.loads(result.stdout)

    def test_rebuild_and_refuse_stale_map(self):
        with TemporaryDirectory(dir=".") as folder:
            root = Path(folder)
            index = root / "index"
            fixture = root / "synthetic.map"
            fixture.write_bytes(b"Address Publics by Value\n 0001:00010004 Invented\n")
            args = ["build", "--beta", os.environ["ATLAS_BETA"],
                    "--v11", os.environ["ATLAS_V11"]]
            first = self.run_cli(*args, "--map", fixture, "--out", index)
            with TemporaryDirectory(dir=".") as other:
                copied = Path(other) / "another.map"
                copied.write_bytes(fixture.read_bytes())
                second = self.run_cli(*args, "--map", copied, "--out", Path(other) / "again")
            self.assertEqual(first, second)
            self.assertEqual(first["builds"]["gw.j"]["rows"], 4406)
            self.assertEqual(first["builds"]["gw.v11"]["rows"], 1)
            self.assertEqual(first, self.run_cli("info", "--index", index))
            self.assertEqual(self.run_cli("audit", "--index", index)["unresolved"], [])
            at = ["at", "--index", index, "--build", "gw.v11"]
            code = self.run_cli(*at, "--va", "0xA3C00")
            self.assertEqual(code["address"]["offset"], 0x93C00)
            memory = self.run_cli(*at, "--va", "0x19CA6C")
            self.assertIsNone(memory["address"]["file"])
            self.assertEqual(len(memory["relocations"]), 19)
            record = self.run_cli(*at, "--va", "0x1094D")["relocations"]
            self.assertEqual([(r["record"], r["target_va"]) for r in record], [(38945, 1143922)])
            self.assertEqual(self.run_cli(*at, "--va", "0x1094E")["relocations"], [])
            self.assertIn("outside", self.run_cli(*at, "--va", "0xA3C00", "--segment", "3", code=2))
            fixture.write_bytes(fixture.read_bytes().replace(b"Invented", b"Renamed1"))
            self.assertIn("stale", self.run_cli("info", "--index", index, code=2))

    def test_without_map(self):
        with TemporaryDirectory(dir=".") as folder:
            index = Path(folder) / "no-map"
            info = self.run_cli("build", "--beta", os.environ["ATLAS_BETA"],
                                "--v11", os.environ["ATLAS_V11"], "--out", index)
            self.assertEqual(info["builds"]["gw.v11"]["rows"], 0)
            self.assertIn("no MAP", self.run_cli("audit", "--index", index, code=2))
            result = self.run_cli("find", "--index", index, "--name", "ser_start_")
            self.assertTrue(result["observations"]["gw.j"]["matches"])
            self.assertFalse(result["observations"]["gw.v11"]["source_available"])
