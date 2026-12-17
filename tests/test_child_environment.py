"""Programs started from PsyTags must not look for their Qt in the PsyTags folder."""
import os
import sys
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QProcess
from PySide6.QtWidgets import QApplication

from psytags import app

QT_KEYS = ("QT_PLUGIN_PATH", "QML2_IMPORT_PATH")


class ChildEnvironmentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.bundle = os.path.abspath(os.path.join(os.sep, "apps", "PsyTags", "_internal"))
        self.inside = os.path.join(self.bundle, "PySide6", "plugins")
        self.outside = os.path.abspath(os.path.join(os.sep, "usr", "lib", "qt6", "plugins"))
        patcher = mock.patch.dict(os.environ)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _child_sees(self, key: str) -> str:
        p = QProcess()
        p.start(sys.executable, ["-c", f"import os; print(os.environ.get({key!r}, 'none'))"])
        self.assertTrue(p.waitForFinished(20000))
        return bytes(p.readAllStandardOutput()).decode().strip()

    def test_a_started_program_does_not_get_the_paths_of_the_package(self):
        for key in QT_KEYS:
            os.environ[key] = self.inside
        with mock.patch.object(sys, "_MEIPASS", self.bundle, create=True):
            app.keep_qt_paths_private()
        for key in QT_KEYS:
            self.assertEqual(self._child_sees(key), "none")

    def test_paths_of_the_system_stay(self):
        os.environ["QT_PLUGIN_PATH"] = self.outside
        with mock.patch.object(sys, "_MEIPASS", self.bundle, create=True):
            app.keep_qt_paths_private()
        self.assertEqual(os.environ["QT_PLUGIN_PATH"], self.outside)

    def test_a_run_from_the_source_changes_nothing(self):
        os.environ["QT_PLUGIN_PATH"] = self.inside
        app.keep_qt_paths_private()
        self.assertEqual(os.environ["QT_PLUGIN_PATH"], self.inside)

    def test_the_start_calls_it_once_qt_is_up(self):
        calls = []
        with mock.patch.object(app, "QApplication", side_effect=lambda argv: calls.append("qt") or mock.MagicMock()), \
                mock.patch.object(app, "keep_qt_paths_private", side_effect=lambda: calls.append("private") or 1 / 0):
            with self.assertRaises(ZeroDivisionError):
                app.main(["psytags"])
        self.assertEqual(calls, ["qt", "private"])


if __name__ == "__main__":
    unittest.main()
