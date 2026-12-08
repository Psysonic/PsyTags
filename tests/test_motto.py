"""The suite motto stands under the wordmark, in every language the same."""
import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLabel

from psytags import config
from psytags.brand import MOTTO
from psytags.config import Options
from psytags.i18n import language, set_language


class MottoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patcher = mock.patch.object(config, "config_dir", lambda: folder.name)
        patcher.start()
        self.addCleanup(patcher.stop)
        before = language()
        self.addCleanup(lambda: set_language(before))

    def _motto(self, dialog):
        self.addCleanup(dialog.deleteLater)
        labels = [w for w in dialog.findChildren(QLabel) if w.objectName() == "Motto"]
        self.assertEqual(len(labels), 1)
        return labels[0]

    def test_the_motto_is_written_as_the_suite_writes_it(self):
        self.assertEqual(MOTTO, "Unleash Your Music")

    def test_the_about_dialog_shows_it_under_the_wordmark_in_german_too(self):
        from psytags.ui.dialogs.about import AboutDialog
        set_language("de")
        motto = self._motto(AboutDialog())
        self.assertEqual(motto.text(), MOTTO)
        logo = motto.parentWidget().findChild(QLabel, "BrandWordmark")
        self.assertIsNotNone(logo)
        layout = motto.parentWidget().layout()
        self.assertLess(layout.indexOf(logo), layout.indexOf(motto))

    def test_the_welcome_page_of_the_setup_shows_it(self):
        from psytags.ui.dialogs.setup import SetupDialog
        set_language("en")
        self.assertEqual(self._motto(SetupDialog(Options())).text(), MOTTO)

    def test_the_readme_has_it_under_the_logo(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "README.md"), encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn('</h1>\n<p align="center"><em>Unleash Your Music</em></p>', text)


if __name__ == "__main__":
    unittest.main()
