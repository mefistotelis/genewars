import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


def cli(*args):
    return subprocess.run([sys.executable, "-B", "-m", "atlas", *args],
                          capture_output=True, text=True)


class CommandTests(unittest.TestCase):
    def test_no_inputs_needed(self):
        self.assertEqual(cli("--help").returncode, 0)
        run = cli("demo")
        self.assertEqual(run.returncode, 0, run.stderr)
        result = json.loads(run.stdout)
        self.assertEqual(result["expected_rejection"][0]["line"], 5)
        self.assertTrue(result["same_address"]["multiple_names"])
        self.assertEqual(result["other_build_at_same_number"][0]["name"], "Different")
        comparison = result["same_spelling"]["observations"]
        self.assertTrue(comparison["sample"]["multiple"])
        self.assertEqual(comparison["other"]["matches"][0]["va"], 0x1008)

    def test_missing_inputs(self):
        run = cli("find", "--index", "no-such-file.json", "--name", "Foo")
        self.assertEqual(run.returncode, 2)
        self.assertEqual(run.stdout, "")
        self.assertNotIn("Traceback", run.stderr)

    def test_missing_executable(self):
        with TemporaryDirectory(dir=".") as folder:
            output = Path(folder) / "result"
            absent = Path(folder) / "absent.exe"
            run = cli("build", "--beta", absent, "--v11", absent, "--out", output)
            self.assertEqual(run.returncode, 2)
            self.assertEqual(run.stdout, "")
            self.assertNotIn("Traceback", run.stderr)
            self.assertIn("input not found: absent.exe", run.stderr)
            self.assertNotIn(str(Path(folder).resolve()), run.stderr)
            self.assertFalse(output.exists())

    def test_no_output_after_failure(self):
        with TemporaryDirectory(dir=".") as folder:
            source = Path(folder) / "wrong"
            output = Path(folder) / "result"
            source.write_text("synthetic")
            run = cli("build", "--beta", source, "--v11", source, "--out", output)
            self.assertEqual(run.returncode, 2)
            self.assertIn("mismatch", run.stderr)
            self.assertFalse(output.exists())
