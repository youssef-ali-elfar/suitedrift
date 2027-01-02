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

    def test_runtime_change_invalidates_every_report(self):
        self.cli("run", "unit", "--python-suite", "unittest")
        self.check("unit", "MATCH")
        path = self.root / ".git" / "suitedrift-756e6974.json"
        data = json.loads(path.read_text())
        self.assertEqual(len(data["runtime"]), 64)
        data["runtime"] = "0" * 64
        path.write_text(json.dumps(data))
        checked = json.loads(self.cli("check", "unit", "--json", expected=1))
        self.assertEqual(checked["status"], "STALE")
        self.assertEqual(checked["changed"], [])
        advice = json.loads(self.cli("suggest", "unit", "--json"))
        self.assertTrue(advice["full_suite"])
        self.assertIn("runtime", advice["reasons"][0])
        table = subprocess.check_output([sys.executable, str(CLI), "dashboard", "--json"], cwd=self.root)
        row = next(r for r in json.loads(table)["suites"] if r["suite"] == "unit")
        self.assertEqual(row["status"], "STALE")
        self.assertEqual(row["reasons"], checked["reasons"])

    def test_existing_timestamp_bytecode_does_not_mask_failure(self):
        import os
        import py_compile
        source = self.root / "cached.py"
        source.write_text("value = 1\n")
        stamp = source.stat().st_mtime_ns
        cache = py_compile.compile(str(source), doraise=True,
                                   invalidation_mode=py_compile.PycInvalidationMode.TIMESTAMP)
        source.write_text("value = 0\n")
        os.utime(source, ns=(stamp, stamp))
        self.write_test("test_cache", "__import__('cached').value")
        self.cli("run", "unit", "--python-suite", "unittest", expected=1)
        self.assertTrue(Path(cache).exists())
        self.check("unit", "UNKNOWN")

    def test_strict_commit_and_untracked_file(self):
        def commit():
            subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                            "commit", "--allow-empty", "-qm", "test"], cwd=self.root, check=True)
        args = ("--strict", sys.executable, "-c", "pass")
        self.cli("run", "unit", *args, expected=2)
        subprocess.run(["git", "add", "."], cwd=self.root, check=True)
        commit()
        self.cli("run", "unit", *args)
        self.check("unit", "MATCH")
        commit()
        self.assertEqual(json.loads(self.cli("check", "unit", "--json", expected=1))["changed"], [])
        (self.root / "new.txt").touch()
        self.cli("run", "unit", *args, expected=2)
        self.check("unit", "UNKNOWN")

    def test_lock_and_fixture_advice(self):
        self.run_tests()
        for name in ("uv.lock", "conftest.py"):
            (self.root / name).touch()
        advice = json.loads(self.cli("suggest", "unit", "--json"))
        self.assertTrue(advice["full_suite"])
        self.assertIn("Dependency lockfile changed: uv.lock", advice["reasons"])
        self.assertTrue(any("Shared setup" in r for r in advice["reasons"]))

    def test_three_test_paths_trigger_full_suite(self):
        source = self.root / "leaf.py"
        source.write_text("value = 1\n")
        for i in range(3):
            (self.root / f"test_leaf_{i}.py").write_text("import leaf\n")
        self.run_tests()
        source.write_text("value = 2\n")
        advice = json.loads(self.cli("suggest", "unit", "--json"))
        self.assertTrue(advice["full_suite"])
        self.assertIn("At least three suggested tests depend on: leaf.py", advice["reasons"])
