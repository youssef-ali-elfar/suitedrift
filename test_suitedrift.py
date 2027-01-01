from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

class Handoff(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        self.file = self.root / "example.txt"
        self.file.write_text("one")
        subprocess.run(["git", "add", "example.txt"], cwd=self.root, check=True)

    def cli(self, *args, expected=0):
        result = subprocess.run([sys.executable, str(Path(__file__).with_name("suitedrift.py").resolve()), *args],
                                cwd=self.root, capture_output=True, text=True)
        self.assertEqual(result.returncode, expected, result)
        return result.stdout

    def save(self):
        self.cli("run", sys.executable, "-c", "pass")

    def test_edit(self):
        self.save()
        self.cli("check")
        self.file.write_text("two")
        self.assertIn("example.txt", self.cli("check", expected=1))

    def test_failure(self):
        script = "from pathlib import Path; raise SystemExit(3 if Path('.git/fail-test').exists() else 0)"
        self.cli("run", sys.executable, "-c", script)
        (self.root / ".git" / "fail-test").touch()
        self.cli("run", sys.executable, "-c", script, expected=3)
        self.cli("check", expected=2)

    def test_during(self):
        self.cli("run", sys.executable, "-c", "open('new','w').close()", expected=1)
        self.cli("check", expected=2)

    def test_untracked(self):
        self.save()
        (self.root / "extra").touch()
        self.assertIn("extra", self.cli("check", expected=1))

    def test_deleted(self):
        self.save()
        self.file.unlink()
        self.assertIn("example.txt", self.cli("check", expected=1))
