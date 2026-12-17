"""The numbered INI files survive a crash of the system and do not stop the start when damaged."""
import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from psytags import config


class SettingsFileTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        patcher = mock.patch.object(config, "data_dir", lambda: self.folder)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.columns = os.path.join(self.folder, "columns.ini")

    def _damage(self, content: bytes, name: str = "columns.ini"):
        with open(os.path.join(self.folder, name), "wb") as fh:
            fh.write(content)

    def _names(self):
        return [c.name for c in config.load_columns()]

    def test_damaged_columns_fall_back_to_the_default(self):
        for content in (b"\0" * 2499, b"width=100\r\nname=Title\r\n", b"\xff\xfe\x80broken"):
            with self.subTest(content=content[:12]):
                self._damage(content)
                with self.assertLogs("psytags", "WARNING"):
                    names = self._names()
                self.assertEqual(names, [c.name for c in config.DEFAULT_COLUMNS])

    def test_a_damaged_file_is_kept_aside(self):
        self._damage(b"width=100\r\nname=Title\r\n")
        with self.assertLogs("psytags", "WARNING"):
            config.load_columns()
        self.assertFalse(os.path.exists(self.columns))
        with open(self.columns + ".damaged", "rb") as fh:
            self.assertEqual(fh.read(), b"width=100\r\nname=Title\r\n")

    def test_damaged_panel_and_custom_values_do_not_stop_the_start(self):
        self._damage(b"\0" * 100, "usrfields.ini")
        self._damage(b"\0" * 100, "usrfieldvalues.ini")
        with self.assertLogs("psytags", "WARNING"):
            self.assertEqual([f.value for f in config.load_panel()], [f.value for f in config.DEFAULT_PANEL])
            self.assertEqual(config.load_custom_values(), {})

    def test_saved_columns_come_back(self):
        config.save_columns([config.Column("Größe", "%a%", width=77)])
        self.assertEqual([(c.name, c.value, c.width) for c in config.load_columns()], [("Größe", "%a%", 77)])
        self.assertEqual(os.listdir(self.folder), ["columns.ini"])

    def test_the_new_file_is_on_the_disk_before_it_replaces_the_old_one(self):
        steps = []
        sync, replace = os.fsync, os.replace
        with mock.patch.object(config.os, "fsync", side_effect=lambda fd: steps.append("sync") or sync(fd)), \
                mock.patch.object(config.os, "replace", side_effect=lambda a, b: steps.append("replace") or replace(a, b)):
            config.save_columns([config.Column("A", "%a%")])
        self.assertEqual(steps, ["sync", "replace"])

    def test_a_failed_save_keeps_the_old_file(self):
        config.save_columns([config.Column("Old", "%a%")])
        with mock.patch.object(config.os, "fsync", side_effect=OSError("disk full")), self.assertRaises(OSError):
            config.save_columns([config.Column("New", "%b%")])
        self.assertEqual(self._names(), ["Old"])


if __name__ == "__main__":
    unittest.main()
