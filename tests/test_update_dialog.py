"""Update dialog, the check at start or by hand, the menu entry and the card in the options."""
import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QThreadPool
from PySide6.QtWidgets import QApplication, QWidget

from psytags import config
from psytags.config import Options
from psytags.ui.dialogs import update as dlg
from psytags.ui.dialogs.options import OptionsDialog, update_state_text
from psytags.update import download, release, schedule

HEX = "cd" * 32


def found(version="9.0.0", names=("PsyTags-Setup-9.0.0.exe",)):
    return release.Release(version, "- **Neu:** etwas", "https://example.invalid/r",
                           tuple(release.Asset(n, "https://example.invalid/" + n, 3_000_000, HEX) for n in names))


def settle():
    for _ in range(3):
        QThreadPool.globalInstance().waitForDone(5000)
        QApplication.processEvents()


class _Window(QWidget):
    def __init__(self, closes=True):
        super().__init__()
        self.closes, self.asked = closes, 0

    def close(self):
        self.asked += 1
        return self.closes


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patcher = mock.patch.object(config, "config_dir", lambda: folder.name)
        patcher.start()
        self.addCleanup(patcher.stop)


class OfferTests(Base):
    def test_windows_offers_the_update_with_notes(self):
        d = dlg.UpdateDialog(None, found(), release.WINDOWS)
        self.assertEqual(d.go_button.text(), "Jetzt aktualisieren")
        self.assertIn("Neu:", d.notes.toPlainText())
        from PySide6.QtWidgets import QLabel
        texts = [label.text() for label in d.findChildren(QLabel)]
        self.assertTrue(any("PsyTags 9.0.0" in t for t in texts), texts)

    def test_package_only_opens_the_release(self):
        d = dlg.UpdateDialog(None, found(), release.PACKAGE)
        self.assertEqual(d.go_button.text(), "Release öffnen")
        with mock.patch.object(dlg.QDesktopServices, "openUrl") as opened:
            d.go_button.click()
        self.assertEqual(opened.call_args[0][0].toString(), "https://example.invalid/r")

    def test_missing_file_for_this_system_opens_the_release(self):
        d = dlg.UpdateDialog(None, found(names=()), release.WINDOWS)
        self.assertEqual(d.go_button.text(), "Release öffnen")

    def test_skip_remembers_the_version(self):
        d = dlg.UpdateDialog(None, found(), release.WINDOWS)
        d.skip_button.click()
        self.assertEqual(schedule.skipped(), "9.0.0")

    def test_notes_fold_away(self):
        d = dlg.UpdateDialog(None, found(), release.WINDOWS)
        d.show()
        d.notes_toggle.click()
        self.assertFalse(d.notes.isVisible())
        d.close()


class FlowTests(Base):
    def run_to_restart(self, d):
        with mock.patch.object(download, "download", side_effect=lambda url, target, *a, **k: target), \
                mock.patch.object(download, "verify", return_value=None):
            d.begin()
            settle()
        d.timer.stop()

    def test_three_steps_then_restart_installs(self):
        window = _Window()
        d = dlg.UpdateDialog(window, found(), release.WINDOWS)
        self.run_to_restart(d)
        self.assertEqual(d.step.text(), "Schritt 3 von 3")
        self.assertFalse(d.restart_button.isHidden())
        with mock.patch.object(dlg.install, "install") as installed, mock.patch.object(self.app, "quit") as quit_:
            d.restart()
        self.assertEqual(window.asked, 1)
        installed.assert_called_once_with(release.WINDOWS, d.path)
        quit_.assert_called_once()

    def test_windows_waits_when_tags_are_not_saved(self):
        window = _Window(closes=False)
        d = dlg.UpdateDialog(window, found(), release.WINDOWS)
        self.run_to_restart(d)
        with mock.patch.object(dlg.install, "install") as installed, mock.patch.object(self.app, "quit") as quit_:
            d.restart()
        installed.assert_not_called()
        quit_.assert_not_called()

    def test_wrong_checksum_says_so_and_installs_nothing(self):
        d = dlg.UpdateDialog(None, found(), release.WINDOWS)
        with mock.patch.object(download, "download", side_effect=lambda url, target, *a, **k: target), \
                mock.patch.object(download, "verify", side_effect=download.ChecksumMismatch("passt nicht")):
            d.begin()
            settle()
        self.assertEqual(d.title.text(), "Update nicht möglich")
        self.assertEqual(d.detail.text(), "passt nicht")
        self.assertTrue(d.restart_button.isHidden())

    def test_network_error_in_words(self):
        d = dlg.UpdateDialog(None, found(), release.WINDOWS)
        with mock.patch.object(download, "download", side_effect=OSError("errno 11001 getaddrinfo")):
            d.begin()
            settle()
        self.assertNotIn("errno", d.detail.text())

    def test_countdown_restarts_by_itself(self):
        window = _Window()
        d = dlg.UpdateDialog(window, found(), release.WINDOWS)
        self.run_to_restart(d)
        with mock.patch.object(d, "restart") as restart:
            for _ in range(dlg.RESTART_SECONDS):
                d._tick()
        restart.assert_called_once()


class CheckTests(Base):
    def check(self, by_hand, result=None, error=None):
        def fetch():
            if error:
                raise error
            return result
        with mock.patch.object(dlg, "_offer") as offered, mock.patch.object(dlg, "_message") as said:
            dlg.check(None, by_hand, fetch)
            settle()
        return offered, said

    def test_newer_version_is_offered(self):
        offered, said = self.check(False, found())
        offered.assert_called_once()
        said.assert_not_called()

    def test_at_start_quiet_when_current_or_offline(self):
        for kw in ({"result": found("0.0.1")}, {"error": OSError("offline")}, {"result": None}):
            offered, said = self.check(False, **kw)
            offered.assert_not_called()
            said.assert_not_called()

    def test_by_hand_always_answers(self):
        _, said = self.check(True, found("0.0.1"))
        self.assertIn("ist aktuell", said.call_args[0][2])
        _, said = self.check(True, error=OSError("offline"))
        self.assertIn("nicht erreichbar", said.call_args[0][2])

    def test_check_is_remembered(self):
        self.check(False, found("0.0.1"))
        self.assertTrue(schedule.last_check() > 0)

    def test_never_over_a_running_dialog(self):
        with mock.patch.object(dlg.QApplication, "activeModalWidget", return_value=object()), \
                mock.patch.object(dlg.QTimer, "singleShot") as later, \
                mock.patch.object(dlg, "UpdateDialog") as shown:
            dlg._offer(None, found())
        shown.assert_not_called()
        later.assert_called_once()


class OptionsTests(Base):
    def test_switch_is_saved(self):
        d = OptionsDialog(Options())
        self.assertTrue(d.update_check.isChecked())
        d.update_check.setChecked(False)
        d.accept()
        self.assertFalse(d.opts.update_check)

    def test_state_line(self):
        self.assertIn("Noch nie gesucht", update_state_text())
        schedule.mark_checked(1_000_000)
        self.assertIn("heute", update_state_text(1_000_100))
        self.assertNotIn("heute", update_state_text(1_000_000 + 3 * schedule.DAY))


class StartTests(Base):
    def test_only_an_installed_psytags_asks_at_start(self):
        from psytags import app
        self.assertFalse(app._update_due())                  # run from the source
        with mock.patch.object(app.sys, "frozen", True, create=True):
            self.assertTrue(app._update_due())
            schedule.mark_checked()
            self.assertTrue(app._update_due())                # every start, not once a day

    def test_switched_off_never_asks(self):
        from psytags import app
        o = Options()
        o.update_check = False
        o.save()
        with mock.patch.object(app.sys, "frozen", True, create=True):
            self.assertFalse(app._update_due())


if __name__ == "__main__":
    unittest.main()
