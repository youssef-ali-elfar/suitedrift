"""Test static Python test selection against real Git worktrees."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


CLI = Path(__file__).resolve().with_name("suitedrift.py")


class SuggestIntegration(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)

    def write(self, name, source):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source, encoding="utf-8")

    def cli(self, *args):
        result = subprocess.run(
            [sys.executable, str(CLI), *args], cwd=self.root,
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result)
        return result.stdout

    def baseline(self):
        self.cli("run", sys.executable, "-c", "pass")

    def suggest(self, status, full_suite):
        result = json.loads(self.cli("suggest", "--json"))
        self.assertEqual(result["status"], status)
        self.assertIs(result["full_suite"], full_suite)
        self.assertIsInstance(result["tests"], dict)
        self.assertIsInstance(result["reasons"], list)
        self.assertTrue(all(isinstance(reason, str) for reason in result["reasons"]))
        if full_suite:
            self.assertTrue(result["reasons"])
        return result["tests"]

    def test_missing_baseline(self):
        self.suggest("UNKNOWN", True)

    def test_mixed_project_and_full_suite_rule(self):
        self.write("model.py", "x = 0")
        self.write("test_model.py", "import model")
        self.write("src/price.ts", "export const x = 0")
        self.write("price.spec.ts", "import './src/price'")
        self.baseline()
        self.write("model.py", "x = 1")
        self.write("src/price.ts", "export const x = 1")
        self.assertEqual(set(self.suggest("STALE", False)), {"test_model.py", "price.spec.ts"})
        self.write("suitedrift.toml", 'full_suite_on = ["src/*"]')
        self.baseline()
        self.write("src/price.ts", "export const x = 2")
        self.assertIn("price.spec.ts", self.suggest("STALE", True))

    def test_direct_and_transitive_without_execution(self):
        self.write("model.py", "value = 1\n")
        self.write("service.py", "from model import value\n")
        self.write("tests/test_direct.py", "import model\n")
        self.write("tests/test_api.py", "import service\n")
        self.write("tests/test_other.py", "assert True\n")
        self.baseline()
        self.assertEqual(self.suggest("MATCH", False), {})
        self.write("model.py", "open('executed', 'w').close()\nvalue = 2\n")
        selected = self.suggest("STALE", False)
        self.assertFalse((self.root / "executed").exists())
        self.assertEqual(selected, {
            "tests/test_direct.py": ["tests/test_direct.py", "model.py"],
            "tests/test_api.py": ["tests/test_api.py", "service.py", "model.py"],
        })

    def test_diamond_import_recommends_test_once(self):
        self.write("shared.py", "value = 1\n")
        self.write("left.py", "import shared\n")
        self.write("right.py", "import shared\n")
        self.write("tests/test_shared.py", "import left\nimport right\n")
        self.write("tests/test_unrelated.py", "assert True\n")
        self.baseline()
        self.assertEqual(self.suggest("MATCH", False), {})
        self.write("shared.py", "value = 2\n")
        selected = self.suggest("STALE", False)
        self.assertEqual(set(selected), {"tests/test_shared.py"})
        self.assertIn(selected["tests/test_shared.py"], [
            ["tests/test_shared.py", "left.py", "shared.py"],
            ["tests/test_shared.py", "right.py", "shared.py"],
        ])

    def test_src_layout_and_relative_import(self):
        self.write("src/cart/__init__.py", "")
        self.write("src/cart/tax.py", "rate = 1\n")
        self.write("src/cart/price.py", "from .tax import rate\n")
        self.write("tests/test_price.py", "from cart.price import rate\n")
        self.baseline()
        self.write("src/cart/tax.py", "rate = 2\n")
        selected = self.suggest("STALE", False)
        self.assertEqual(selected["tests/test_price.py"],
                         ["tests/test_price.py", "src/cart/price.py", "src/cart/tax.py"])

    def test_unmapped_change_falls_back(self):
        self.write("tests/test_app.py", "assert True\n")
        self.write("settings.json", "{}")
        self.baseline()
        self.write("settings.json", '{"debug": true}')
        self.suggest("STALE", True)

    def test_dynamic_import_parse_error_and_deletion(self):
        self.write("item.py", "x = 1")
        self.write("test_item.py", "import item")
        self.baseline()
        self.write("item.py", "x = 2")
        self.write("loader.py", "from importlib import import_module as load\nload('item')")
        self.baseline()
        self.write("item.py", "x = 3")
        self.suggest("STALE", True)
        (self.root / "loader.py").unlink()
        self.baseline()
        self.write("item.py", "x =")
        self.suggest("STALE", True)
        (self.root / "item.py").unlink()
        self.suggest("STALE", True)

    def test_cycle_and_unrelated_suite(self):
        self.write("test_a.py", "import a")
        self.write("a.py", "import b")
        self.write("b.py", "import a")
        self.baseline()
        self.write("b.py", "import a\nx = 2")
        self.assertEqual(self.suggest("STALE", False), {"test_a.py": ["test_a.py", "a.py", "b.py"]})
        self.cli("run", "--suite", "lint", sys.executable, "-c", "pass")
        self.assertEqual(json.loads(self.cli("suggest", "--suite", "lint", "--json"))["status"], "MATCH")
