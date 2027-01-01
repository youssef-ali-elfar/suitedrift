import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import suitedrift


class CoverageTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        self.source = self.root / "score.py"
        self.source.write_text("def points():\n    return 2\n")
        self.testfile = self.root / "test_score.py"
        self.body("self.assertEqual(points(), 2)")

    def body(self, code):
        self.testfile.write_text("import unittest\nfrom score import points\n"
                                 "class Score(unittest.TestCase):\n    def test_value(self):\n        " + code + "\n")

    def run_cli(self, status, *flags):
        cmd = [sys.executable, suitedrift.__file__, "coverage", "--test", "test_score.Score.test_value",
               "--file", "score.py", "--json", *flags]
        result = subprocess.run(cmd, cwd=self.root, text=True, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, {"DRIFT": 1, "UNKNOWN": 2}.get(status, 0), result)
        data = json.loads(result.stdout)
        self.assertEqual(data["status"], status)
        return data

    def test_green_but_missing(self):
        self.run_cli("UNKNOWN")
        self.assertEqual(self.run_cli("RECORDED", "--record")["executed"], [2])
        self.body("self.assertTrue(True)")
        self.assertEqual(self.run_cli("DRIFT")["lost"], [2])
        self.source.write_text("def points():\n    return 3\n")
        self.assertEqual(self.run_cli("DRIFT")["changed_unhit"], [2])
        self.body("self.assertEqual(points(), 3)")
        self.run_cli("STABLE")

    def test_preserve_reference(self):
        self.run_cli("RECORDED", "--record")
        for code in ("self.fail()", "self.skipTest('skip')", "pass",
                     "open('created.txt', 'w').close(); points()"):
            self.body(code)
            self.run_cli("UNKNOWN", "--record")
        self.body("self.assertEqual(points(), 2)")
        self.source.write_text("# heading\n\ndef points():\n    return 2\n")
        self.assertEqual(self.run_cli("STABLE")["executed"], [4])
        self.assertFalse(list((self.root / ".git").glob("suitedrift*.json")))

    def test_same_total_different_branch(self):
        self.source.write_text("def points(flag):\n    if flag:\n        return 2\n    return 2\n")
        self.body("self.assertEqual(points(True), 2)")
        self.assertEqual(self.run_cli("RECORDED", "--record")["executed"], [2, 3])
        self.body("self.assertEqual(points(False), 2)")
        result = self.run_cli("DRIFT")
        self.assertEqual(result["executed"], [2, 4])
        self.assertEqual(result["lost"], [3])
        self.assertEqual(result["changed_unhit"], [])

    def test_lockfile_changes_require_a_new_reference(self):
        lock = self.root / "uv.lock"
        self.run_cli("RECORDED", "--record")
        lock.write_text("version = 1")
        self.run_cli("UNKNOWN")
        self.run_cli("RECORDED", "--record")
        self.run_cli("STABLE")
        lock.write_text("version = 2")
        self.run_cli("UNKNOWN")
        lock.unlink()
        self.run_cli("UNKNOWN")
