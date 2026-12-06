"""What's new: sections, where the highlights come from, the chip after an update, the window."""
import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QThreadPool
from PySide6.QtWidgets import QApplication

from psytags import config
from psytags.config import Options
from psytags.update import release
from psytags.whatsnew import notes

WHATS_NEW = """# What's New

## [Unreleased]

## [1.3.0] - 2026-12-12

### Self-update

- PsyTags updates itself.

## [1.2.0] - 2026-12-01

- older
"""

CHANGELOG = """# Changelog

## [1.3.0] - 2026-12-12

### Added

- Self-update from GitHub releases.
"""


def bundled(name):
    return {"WHATS_NEW.md": WHATS_NEW, "CHANGELOG.md": CHANGELOG}.get(name, "")


def settle():
    for _ in range(3):
        QThreadPool.globalInstance().waitForDone(5000)
        QApplication.processEvents()


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for target, attr, value in ((config, "config_dir", lambda: folder.name),
                                    (notes, "bundled_file", bundled)):
            patcher = mock.patch.object(target, attr, value)
            patcher.start()
            self.addCleanup(patcher.stop)


class SectionTests(unittest.TestCase):
    def test_exact_version_with_date(self):
        body, date = notes.section(WHATS_NEW, "1.3.0")
        self.assertTrue(body.startswith("### Self-update"))
        self.assertNotIn("older", body)
        self.assertEqual(date, "2026-12-12")

    def test_release_candidate_finds_its_version(self):
        self.assertIn("updates itself", notes.section(WHATS_NEW, "1.3.0-rc.2")[0])

    def test_unknown_version_is_empty(self):
        self.assertEqual(notes.section(WHATS_NEW, "9.9.9"), ("", ""))

    def test_the_real_files_are_built_in(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        spec = open(os.path.join(root, "packaging", "psytags.spec"), encoding="utf-8").read()
        self.assertIn('"WHATS_NEW.md"', spec)
        self.assertIn('"CHANGELOG.md"', spec)
        self.assertIn("## [Unreleased]", notes.bundled_file("WHATS_NEW.md"))


class SourceTests(Base):
    def test_release_text_first_and_kept(self):
        fetch = mock.Mock(return_value="- from the release")
        self.assertEqual(notes.highlights("1.3.0", fetch), "- from the release")
        fetch.assert_called_once_with(notes.asset_url("1.3.0"))
        self.assertEqual(notes.highlights("1.3.0", mock.Mock(side_effect=OSError)), "- from the release")

    def test_offline_uses_the_built_in_highlights(self):
        text = notes.highlights("1.3.0", mock.Mock(side_effect=OSError("offline")))
        self.assertIn("PsyTags updates itself.", text)

    def test_without_highlights_the_changelog(self):
        with mock.patch.object(notes, "bundled_file", lambda n: CHANGELOG if n == "CHANGELOG.md" else ""):
            self.assertIn("Self-update from GitHub", notes.highlights("1.3.0", None))

    def test_asset_address(self):
        self.assertEqual(notes.asset_url("1.3.0"),
                         "https://github.com/Psysonic/PsyTags/releases/download/v1.3.0/whats-new.md")


class HintTests(Base):
    def test_after_an_update_until_seen(self):
        s = config.settings()
        notes.mark_seen(s, "1.2.0")
        self.assertTrue(notes.hint_due(s, "1.3.0"))
        notes.mark_seen(s, "1.3.0")
        self.assertFalse(notes.hint_due(s, "1.3.0"))

    def test_never_on_a_new_installation(self):
        s = config.settings()
        self.assertFalse(notes.hint_due(s, "1.3.0", first_start=True))
        self.assertFalse(notes.hint_due(s, "1.3.0"))

    def test_switched_off(self):
        self.assertFalse(notes.hint_due(config.settings(), "1.3.0", enabled=False))


class WindowTests(Base):
    def window(self):
        from psytags.ui.mainwindow import MainWindow
        w = MainWindow()
        w._autosave.stop()
        self.addCleanup(w.deleteLater)
        return w

    def test_chip_shows_after_update_and_dismiss_hides_it(self):
        notes.mark_seen(config.settings(), "0.0.1")
        w = self.window()
        self.assertFalse(w.topbar.news_chip.isHidden())
        w.dismiss_whats_new()
        self.assertTrue(w.topbar.news_chip.isHidden())
        self.assertFalse(notes.hint_due(config.settings()))

    def test_opening_marks_seen(self):
        notes.mark_seen(config.settings(), "0.0.1")
        w = self.window()
        with mock.patch("psytags.ui.dialogs.whatsnew.WhatsNewDialog.exec") as shown:
            w.show_whats_new()
        shown.assert_called_once()
        self.assertTrue(w.topbar.news_chip.isHidden())

    def test_building_the_window_keeps_the_button_labels(self):
        # the chip is set while the window is built: it must not fold the header to that first width
        from PySide6.QtWidgets import QPushButton
        notes.mark_seen(config.settings(), "0.0.1")
        w = self.window()
        self.assertIn("Übersicht", [b.text() for b in w.topbar.findChildren(QPushButton)])

    def test_menu_entry(self):
        w = self.window()
        self.assertIn(w.act_whats_new, w.app_menu.actions())


class DialogTests(Base):
    def test_tabs(self):
        from psytags.ui.dialogs.whatsnew import WhatsNewDialog
        d = WhatsNewDialog(None, "1.3.0", mock.Mock(side_effect=OSError))
        settle()
        self.assertIn("PsyTags updates itself.", d.body.toPlainText())
        d.tabs.buttons[1].click()
        self.assertIn("Self-update from GitHub releases.", d.body.toPlainText())
        self.assertIn("2026", " ".join(label.text() for label in d.findChildren(type(d.source))))

    def test_cards_with_the_lead_under_the_title(self):
        from psytags.ui.dialogs.whatsnew import WhatsNewDialog
        d = WhatsNewDialog(None, "1.3.0", mock.Mock(return_value="Short lead.\n\n### One\n\n- a\n\n### Two\n\n- b"))
        settle()
        self.assertEqual(d.lead.text(), "Short lead.")
        self.assertFalse(d.lead.isHidden())
        self.assertEqual(len(d.body.cards), 2)
        self.assertIn("2026", d.source.text())
        d.tabs.buttons[1].click()
        self.assertTrue(d.lead.isHidden())

    def test_date_in_words(self):
        from psytags.ui.dialogs.whatsnew import local_date
        self.assertIn("Dezember", local_date("2026-12-12"))
        self.assertEqual(local_date("soon"), "soon")

    def test_nothing_known(self):
        from psytags.ui.dialogs.whatsnew import WhatsNewDialog
        d = WhatsNewDialog(None, "9.9.9", None)
        settle()
        self.assertIn("noch keinen Eintrag", d.body.toPlainText())


class UpdateDialogTests(Base):
    def test_update_shows_the_highlights_of_the_release(self):
        found = release.Release("1.3.0", "### Added\n- technical", "https://x",
                                (release.Asset("whats-new.md", "https://x/whats-new.md", 10, ""),))
        found = release.with_highlights(found, lambda url: "- **Updates itself**")
        from psytags.ui.dialogs.update import UpdateDialog
        d = UpdateDialog(None, found, release.PACKAGE)
        self.assertIn("Updates itself", d.notes.toPlainText())
        self.assertNotIn("technical", d.notes.toPlainText())

    def test_without_highlights_the_changelog(self):
        found = release.Release("1.3.0", "- technical", "https://x", ())
        self.assertEqual(release.with_highlights(found, lambda url: "never"), found)
        broken = release.Release("1.3.0", "- technical", "https://x",
                                 (release.Asset("whats-new.md", "https://x/w", 1, ""),))
        self.assertEqual(release.with_highlights(broken, mock.Mock(side_effect=OSError)).highlights, "")


class OptionTests(Base):
    def test_switch_is_saved(self):
        from psytags.ui.dialogs.options import OptionsDialog
        d = OptionsDialog(Options())
        self.assertTrue(d.whatsnew_hint.isChecked())
        d.whatsnew_hint.setChecked(False)
        d.accept()
        self.assertFalse(d.opts.whatsnew_hint)


if __name__ == "__main__":
    unittest.main()
