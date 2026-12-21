"""Tests for the selector example.  Run from anywhere:

    python -B -m unittest discover -s tools/atlas/examples/selector/tests

The build tests need the pinned executable and a 32-bit MinGW folder.  Set
GW_SELECTOR_TOOLCHAIN to that folder (default C:/msys64/mingw32/bin); they are
skipped when either input is missing.
"""
import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXAMPLE = HERE.parent
spec = importlib.util.spec_from_file_location("selector_reproduce", EXAMPLE / "reproduce.py")
rp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rp)

EXE = Path(os.environ.get("GW_SELECTOR_EXE", "gw-genewars-1_1-nov_1996.exe"))
TOOLCHAIN = Path(os.environ.get("GW_SELECTOR_TOOLCHAIN", "C:/msys64/mingw32/bin"))
HAVE_EXE = EXE.is_file() and rp.sha256_bytes(EXE.read_bytes()) == rp.PINNED_SHA256
HAVE_TOOLS = all((TOOLCHAIN / f"{n}.exe").is_file() for n in ("gcc", "as", "nm", "objdump"))
SCRATCH = Path(os.environ.get("GW_SELECTOR_OUT", Path(tempfile.gettempdir()) / "gw_selector"))

TARGETS = {"armA_original": 0x1000, "armB_replacement": 0x2000, "nc1_neutralized": 0x3000}
REGIONS = [(0x9000, 0x9100)]


def call(at, target):
    return (at, 0xE8, target)


class GateDecision(unittest.TestCase):
    def test_declared_arms_pass(self):
        calls = [call(10, 0x1000), call(20, 0x2000), call(30, 0x3000)]
        problems, _ = rp.analyze_arms(calls, TARGETS, REGIONS)
        self.assertEqual(problems, [])

    def test_both_sides_original_is_refused(self):
        calls = [call(10, 0x1000), call(20, 0x1000), call(30, 0x3000)]
        problems, _ = rp.analyze_arms(calls, TARGETS, REGIONS)
        self.assertTrue(any("never calls the replacement" in p for p in problems))
        self.assertTrue(any("Arm A dispatch wrong" in p for p in problems))

    def test_wrong_order_and_direct_region_call_are_refused(self):
        calls = [call(20, 0x1000), call(10, 0x2000), call(30, 0x3000)]
        self.assertTrue(rp.analyze_arms(calls, TARGETS, REGIONS)[0])
        calls = [call(10, 0x1000), call(20, 0x2000), call(30, 0x3000), call(40, 0x9010)]
        self.assertTrue(any("directly" in p for p in rp.analyze_arms(calls, TARGETS, REGIONS)[0]))

    def test_matching_outputs_do_not_rescue_a_refused_build(self):
        parsed = {"summary": {"ab_mismatch": 0}, "faults": {}, "tie_score": {"equal": 1}}
        gate = {"accepted": False, "problems": ["both sides run the original code"]}
        j = rp.judge(parsed, gate)
        self.assertEqual(j["verdict"], "REFUSED")
        self.assertTrue(j["outputs_would_match"])

    def test_surviving_fault_and_non_tie_fail(self):
        parsed = {"summary": {"ab_mismatch": 0, "pred_fail": 0, "classes": 29, "nc1_div": 29,
                              "scope_viol": 0, "pres_viol": 0},
                  "faults": {"P7": {"killed": "0"}}, "tie_score": {"equal": 0}}
        j = rp.judge(parsed, {"accepted": True, "problems": []})
        self.assertEqual(j["verdict"], "FAIL")
        self.assertEqual(len(j["reasons"]), 2)

    def test_output_parser(self):
        text = ("HARNESS arm_b=replacement\nCLASS K_TIE retA=1 retB=1 match=1\n"
                "DIFF arm=P7 class=K_TIE ret_ref=1 ret=1 ndiff=3 first_off=0x17edf\n"
                "SUMMARY classes=29 ab_mismatch=0\n")
        p = rp.parse_output(text)
        self.assertEqual(p["classes"]["K_TIE"]["match"], 1)
        self.assertEqual(p["diffs"][0]["arm"], "P7")
        self.assertEqual(p["summary"]["classes"], 29)


@unittest.skipUnless(HAVE_EXE, "pinned GW.EXE not present")
class RegenerateFromExe(unittest.TestCase):
    def test_image_and_fixups_come_from_the_exe_alone(self):
        le = rp.parse_le(EXE.read_bytes())
        self.assertEqual(le["flat_sha256"] if "flat_sha256" in le else rp.sha256_bytes(le["flat"]),
                         "093f58e28a0e6cb8ddd1490ea33163b8e1ae3a13d2ec121f4c46fd4f931afa9e")
        self.assertEqual(len(le["fixups"]), 25204)
        # object 3 starts at the flat address the example assumes
        self.assertEqual(le["objects"][2]["addr"], rp.OBJ3_FLAT)
        self.assertEqual(le["objects"][2]["size"], rp.DG_TOTAL)

    def test_wrong_exe_is_refused(self):
        with self.assertRaises(rp.Refused):
            rp.parse_le(b"MZ" + bytes(100))


class OutputFolder(unittest.TestCase):
    """--out problems must end as a clean Refused, never a traceback."""

    def test_out_inside_checkout_is_refused(self):
        with self.assertRaisesRegex(rp.Refused, "outside the checkout"):
            rp.prepare_out(EXAMPLE / "out")

    def test_out_that_is_a_file_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "a_file"
            f.write_bytes(b"")
            with self.assertRaisesRegex(rp.Refused, "not a folder"):
                rp.prepare_out(f)
            with self.assertRaisesRegex(rp.Refused, "cannot create or write"):
                rp.prepare_out(f / "below")

    @unittest.skipUnless(os.name == "nt", "Windows filename rules")
    def test_out_with_an_invalid_name_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(rp.Refused):
                rp.prepare_out(Path(d) / "bad<name")

    def test_command_line_out_inside_checkout_refuses_without_traceback(self):
        # Runs the script as a user would.  The check happens before --exe is read,
        # so no executable or toolchain is needed.
        for out in (EXAMPLE / "out", Path("out"), rp.CHECKOUT):
            with self.subTest(out=str(out)):
                r = subprocess.run([sys.executable, "-B", str(EXAMPLE / "reproduce.py"),
                                    "--exe", "missing.exe", "--toolchain", "missing",
                                    "--out", str(out)],
                                   cwd=EXAMPLE, capture_output=True, text=True)
                self.assertEqual(r.returncode, 2)
                self.assertIn("REFUSED: --out must be outside the checkout", r.stdout)
                self.assertNotIn("Traceback", r.stdout + r.stderr)
                self.assertFalse((EXAMPLE / "out").exists())

    def test_good_out_is_created(self):
        with tempfile.TemporaryDirectory() as d:
            got = rp.prepare_out(Path(d) / "new" / "selector")
            self.assertTrue(got.is_dir())
            self.assertEqual(list(got.iterdir()), [])


@unittest.skipUnless(HAVE_EXE and HAVE_TOOLS, "pinned GW.EXE or 32-bit toolchain not present")
class BuildAndReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tools = rp.Tools(TOOLCHAIN)
        cls.data = EXE.read_bytes()
        SCRATCH.mkdir(parents=True, exist_ok=True)
        cls.out = Path(tempfile.mkdtemp(prefix="test_", dir=SCRATCH))
        cls.le = rp.parse_le(cls.data)
        _, cells = rp.check_inputs(cls.le, cls.tools, cls.out)
        rp.emit(cls.le, cells, cls.out)

    def run_selector(self, name, source=None, defines=()):
        exe = rp.build(self.tools, self.out, name, list(defines), selector=source)
        gate = rp.attribution(self.tools, exe, self.le)
        _, text = rp.run_exe(self.tools, exe, self.out, name)
        parsed = rp.parse_output(text)
        return gate, parsed, rp.judge(parsed, gate)

    def test_replacement_passes_and_controls_behave(self):
        gate, parsed, j = self.run_selector("good")
        self.assertTrue(gate["accepted"], gate["problems"])
        self.assertEqual(j["verdict"], "PASS", j["reasons"])
        s = parsed["summary"]
        self.assertEqual((s["classes"], s["omitted"], s["ab_mismatch"], s["faults_killed"]),
                         (29, 0, 0, 8))
        self.assertEqual(parsed["classes"]["K_TIE"]["retA"], 1)
        self.assertEqual(parsed["tie_score"]["equal"], 1)
        p7 = [d for d in parsed["diffs"] if d["arm"] == "P7"]
        self.assertEqual([d["class"] for d in p7], ["K_TIE"])

    def test_both_original_build_is_refused_though_outputs_match(self):
        gate, parsed, j = self.run_selector("both", defines=["-DARM_B_ORIGINAL=1"])
        self.assertEqual(parsed["summary"]["ab_mismatch"], 0)
        self.assertEqual(j["verdict"], "REFUSED")
        self.assertTrue(any("never calls the replacement" in r for r in j["reasons"]))

    def test_reversed_tie_in_the_production_function_fails(self):
        text = (EXAMPLE / "selector.c").read_text(encoding="utf-8")
        old = "if (score > best_score) {          /* strictly greater"
        self.assertEqual(text.count(old), 1)
        bad = self.out / "selector_reversed_tie.c"
        bad.write_text(text.replace(old, "if (score >= best_score) {         /* strictly greater"),
                       encoding="utf-8")
        gate, parsed, j = self.run_selector("revtie", source=bad)
        self.assertTrue(gate["accepted"])
        self.assertEqual(j["verdict"], "FAIL")
        first = [d for d in parsed["diffs"] if d["arm"] == "B"]
        self.assertIn("K_TIE", [d["class"] for d in first])
        self.assertGreater(parsed["summary"]["ab_mismatch"], 0)


if __name__ == "__main__":
    unittest.main()
