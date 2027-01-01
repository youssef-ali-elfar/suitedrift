"""Named suites must own independent evidence and private run histories."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


CLI = Path(__file__).resolve().with_name("suitedrift.py")


class SuiteIntegration(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)

    def invoke(self, action, suite, *args, expected=0):
        result = subprocess.run(
            [sys.executable, str(CLI), action, "--suite", suite, *args],
            cwd=self.root, capture_output=True, text=True, timeout=30,
        )
        if expected is None:
            self.assertNotEqual(result.returncode, 0, result)
        else:
            self.assertEqual(result.returncode, expected, result)
        return result.stdout

    def execute(self, suite, script="pass", expected=0):
        self.invoke("run", suite, sys.executable, "-c", script,
                    "private-argument", expected=expected)

    def check(self, suite, status):
        code = {"UNKNOWN": 2, "MATCH": 0, "STALE": 1}[status]
        output = self.invoke("check", suite, "--json", expected=code)
        self.assertEqual(json.loads(output)["status"], status)
        self.assertNotIn("private-argument", output)

    def history(self, suite):
        output = self.invoke("history", suite, "--json")
        self.assertNotIn("private-argument", output)
        self.assertNotIn("private-output", output)
        data = json.loads(output)
        self.assertEqual(data["suite"], suite)
        for entry in data["history"]:
            self.assertEqual(entry["command"], Path(sys.executable).name)
            self.assertTrue(entry["recorded_at"])
            self.assertIsInstance(entry["exit_code"], int)
        return [entry["status"] for entry in data["history"]]

    def test_failure_only_invalidates_its_own_suite(self):
        script = ("from pathlib import Path; print('private-output'); "
                  "raise SystemExit(7 if Path('.git/fail-unit').exists() else 0)")
        self.execute("unit", script)
        self.check("lint", "UNKNOWN")
        self.execute("lint")
        (self.root / ".git" / "fail-unit").touch()
        self.execute("unit", script, expected=7)
        self.check("unit", "UNKNOWN")
        self.check("lint", "MATCH")
        self.assertEqual(self.history("unit"), ["FAIL", "PASS"])
        self.assertEqual(self.history("lint"), ["PASS"])

    def test_changed_during_run(self):
        self.execute("lint")
        self.execute("unit", "open('changed.txt', 'w').close()", expected=1)
        self.check("unit", "UNKNOWN")
        self.check("lint", "STALE")
        self.assertEqual(self.history("unit"), ["CHANGED"])

    def test_invalid_suite_never_executes_command(self):
        self.execute("../outside", "open('ran', 'w').close()", expected=None)
        self.assertFalse((self.root / "ran").exists())
        for action in ("check", "history"):
            self.invoke(action, "../outside", "--json", expected=None)

    def test_suite_name_length_boundary(self):
        suite = "a" * 48
        self.execute(suite)
        self.check(suite, "MATCH")

        marker = self.root / "too-long-suite-ran"
        self.execute("a" * 49, "open('too-long-suite-ran', 'w').close()", expected=None)
        self.assertFalse(marker.exists())

    def test_history_retention_and_case(self):
        self.execute("unit")
        path = next((self.root / ".git").glob("suitedrift*.history.json"))
        entry = json.loads(path.read_text())[0]
        previous = [dict(entry, status="FAIL", exit_code=i) for i in range(1, 21)]
        path.write_text(json.dumps(previous))
        self.execute("unit")
        rows = json.loads(self.invoke("history", "unit", "--json"))["history"]
        self.assertEqual([item["exit_code"] for item in rows], list(range(20)))
        self.assertEqual(self.history("Unit"), [])
        self.check("Unit", "UNKNOWN")
