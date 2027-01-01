from contextlib import chdir
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from suitedrift_config import read_config


class ConfigTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.enterContext(chdir(directory))
        self.config = Path("suitedrift.toml")

    def test_defaults(self):
        self.assertEqual(read_config(), [])
        for value in ("# no rules", "full_suite_on = []"):
            self.config.write_text(value, encoding="utf-8")
            self.assertEqual(read_config(), [])

    def test_preserves_patterns(self):
        self.config.write_text(
            'full_suite_on = ["Config/*", "src/**/settings?.py"]', encoding="utf-8"
        )
        self.assertEqual(read_config(), ["Config/*", "src/**/settings?.py"])

    def test_legacy_only_when_new_file_is_absent(self):
        legacy = Path("relaycheck.toml")
        legacy.write_text('full_suite_on = ["legacy/*"]', encoding="utf-8")
        self.assertEqual(read_config(), ["legacy/*"])
        self.config.write_text('full_suite_on = ["new/*"]', encoding="utf-8")
        self.assertEqual(read_config(), ["new/*"])
        self.config.write_text("", encoding="utf-8")
        self.assertEqual(read_config(), [])
        self.config.write_text("[", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "suitedrift.toml"):
            read_config()

    def test_invalid_utf8_current_file_identified(self):
        Path("relaycheck.toml").write_text(
            'full_suite_on = ["legacy/*"]', encoding="utf-8"
        )
        self.config.write_bytes(b"\xff")
        with self.assertRaisesRegex(ValueError, "suitedrift.toml"):
            read_config()

    def test_invalid_legacy_file_identified(self):
        Path("relaycheck.toml").write_text("[", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "relaycheck.toml"):
            read_config()

    def test_rejects_unsupported_keys_and_commands(self):
        for value in ('command = "echo hello"', '[run]\nargs = []', 'full_suite_on = []\nother = 1'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.config.write_text(value, encoding="utf-8")
                read_config()

    def test_rejects_invalid_data(self):
        for raw in (b'\xff', b'[', b'"*"', b'["ok", 1]', b'[""]', b'["  "]', b'[{}]'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                self.config.write_bytes(b'full_suite_on = ' + raw)
                read_config()

    def test_unreadable_config(self):
        self.config.mkdir()
        with self.assertRaises(ValueError):
            read_config()
