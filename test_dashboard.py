"""Exercise dashboard aggregation across independent suites."""
from contextlib import chdir, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import suitedrift


class DashboardIntegration(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)

    def cli(self, *args, expected=0):
        result = subprocess.run(
            [sys.executable, suitedrift.__file__, *args],
            cwd=self.root, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, expected, result)
        return result.stdout

    def test_empty_worktree(self):
        rows = json.loads(self.cli("dashboard", "--json"))["suites"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["suite"], "default")
        self.assertEqual(rows[0]["status"], "UNKNOWN")
        self.assertIsNone(rows[0]["last_result"])
        self.assertEqual(rows[0]["changed"], [])

    def test_mixed_suites_share_one_snapshot(self):
        def run_suite(name, script="pass", code=0):
            self.cli("run", "--suite", name, sys.executable, "-c", script, expected=code)

        run_suite("unit")
        run_suite("build", "open('new.txt', 'w').close()", 1)
        run_suite("lint")
        run_suite("docs", "raise SystemExit(7)", 7)

        output = StringIO()
        with chdir(self.root), redirect_stdout(output):
            with patch.object(suitedrift, "snapshot", wraps=suitedrift.snapshot) as scan:
                self.assertEqual(suitedrift.main(["dashboard", "--json"]), 0)
                scan.assert_called_once()
        rows = json.loads(output.getvalue())["suites"]
        self.assertEqual(
            [(r["suite"], r["status"], r["last_result"]) for r in rows],
            [
                ("build", "UNKNOWN", "CHANGED"),
                ("default", "UNKNOWN", None),
                ("docs", "UNKNOWN", "FAIL"),
                ("lint", "MATCH", "PASS"),
                ("unit", "STALE", "PASS"),
            ],
        )
        for row in rows:
            self.assertIn("command", row)
            self.assertIn("recorded_at", row)
            self.assertEqual(row["changed"], ["new.txt"] if row["suite"] == "unit" else [])
        plain = self.cli("dashboard")
        self.assertNotIn("\x1b", plain)
        for row in rows:
            self.assertIn(row["suite"], plain)
            self.assertIn(row["status"], plain)

    def test_spaced_changed_path_stays_intact_in_dashboard_json(self):
        source = self.root / "src" / "my module.py"
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_text("VALUE = 1\n", encoding="utf-8")
        subprocess.run(["git", "add", "src/my module.py"], cwd=self.root, check=True)
        subprocess.run(
            ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
             "commit", "-qm", "initial"],
            cwd=self.root, check=True,
        )

        self.cli("run", "--suite", "unit", sys.executable, "-c", "pass")
        source.write_text("VALUE = 2\n", encoding="utf-8")

        rows = json.loads(self.cli("dashboard", "--json"))["suites"]
        unit = next(row for row in rows if row["suite"] == "unit")
        self.assertEqual(unit["status"], "STALE")
        self.assertEqual(unit["changed"], ["src/my module.py"])
