"""Regression tests for replacing a full test run with a focused run."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


CLI = Path(__file__).resolve().with_name("suitedrift.py")


class SuiteScope(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        (self.root / ".gitignore").write_text("__pycache__/\n")
        self.write_test("test_a", True)
        self.write_test("test_b", True)

    def write_test(self, module, passing):
        (self.root / f"{module}.py").write_text(
            "import unittest\nclass Case(unittest.TestCase):\n"
            f"    def test_example(self): self.assertTrue({passing})\n"
        )

    def cli(self, action, suite, *args, expected=0):
        result = subprocess.run(
            [sys.executable, str(CLI), action, "--suite", suite, *args],
            cwd=self.root, text=True, capture_output=True, timeout=30,
        )
        self.assertEqual(result.returncode, expected, result)
        return result.stdout

    def run_tests(self, suite="unit", *, focused=False, expected=0):
        args = [sys.executable, "-B", "-m", "unittest"]
        if focused:
            args.append("test_a")
        self.cli("run", suite, *args, expected=expected)

    def check(self, suite, status):
        code = {"MATCH": 0, "UNKNOWN": 2}[status]
        data = self.cli("check", suite, "--json", expected=code)
        self.assertEqual(json.loads(data)["status"], status)

    def test_focused_pass_cannot_overwrite_broad_pass(self):
        self.run_tests()
        self.write_test("test_b", False)
        self.run_tests(focused=True, expected=2)
        self.check("unit", "UNKNOWN")
        history = json.loads(self.cli("history", "unit", "--json"))["history"]
        self.assertEqual(history[0]["status"], "SCOPE_CHANGED")
        self.run_tests("focused", focused=True)
        self.check("focused", "MATCH")
        self.check("unit", "UNKNOWN")
        self.write_test("test_b", True)
        self.run_tests()
        self.check("unit", "MATCH")

    def test_failed_first_run_still_binds_suite(self):
        self.write_test("test_b", False)
        self.run_tests(expected=1)
        self.run_tests(focused=True, expected=2)
        self.check("unit", "UNKNOWN")
        history = json.loads(self.cli("history", "unit", "--json"))["history"]
        self.assertEqual([r["status"] for r in history], ["SCOPE_CHANGED", "FAIL"])

    def test_private_arguments_are_not_saved(self):
        for token, code in [("private-first-arg", 0), ("private-second-arg", 2)]:
            self.cli("run", "unit", sys.executable, "-c", "pass", token, expected=code)
            files = [p for p in (self.root / ".git").rglob("*") if p.is_file()]
            for path in files:
                self.assertNotIn(token.encode(), path.read_bytes(), path.name)

    def test_mismatched_command_never_executes(self):
        self.cli("run", "unit", sys.executable, "-c", "pass")
        self.cli("run", "unit", sys.executable, "-c",
                 "from pathlib import Path; Path('unexpected').touch()", expected=2)
        self.assertFalse((self.root / "unexpected").exists())
        self.check("unit", "UNKNOWN")
