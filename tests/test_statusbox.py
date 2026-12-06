"""Status messages at the left of the status bar; a click there shows the last ones in a box above it."""
import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLabel, QProgressBar

from psytags import config
from psytags.i18n import set_language
from psytags.ui import theme
from psytags.ui.statusbox import StatusBox


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        set_language("de")

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        os.makedirs(os.path.join(folder.name, "data"))
        patcher = mock.patch.object(config, "config_dir", lambda: folder.name)
        patcher.start()
        self.addCleanup(patcher.stop)


class BoxTests(Base):
    def _box(self):
        bar = QProgressBar()
        box = StatusBox(bar)
        self.addCleanup(box.deleteLater)
        self.addCleanup(bar.deleteLater)
        return box, bar

    def test_the_newest_message_is_on_top_and_the_old_ones_below(self):
        box, _bar = self._box()
        for text in ("eins", "zwei", "drei", "vier", "fünf"):
            box.show_message(text)
        self.assertEqual(box.now.text(), "fünf")
        self.assertEqual([text for _when, text in box.history], ["vier", "drei", "zwei"])

    def test_the_rows_are_reused_not_rebuilt(self):
        # deleteLater waits for the event loop, which a long job keeps busy: no widget may pile up
        box, _bar = self._box()
        before = len(box.findChildren(QLabel))
        for i in range(20):
            box.show_message(f"Meldung {i}")
        self.assertEqual(len(box.findChildren(QLabel)), before)
        shown = [line.text() for _stamp, line in box.rows if not line.isHidden()]
        self.assertEqual(shown, ["Meldung 18", "Meldung 17", "Meldung 16"])

    def test_ready_is_not_kept(self):
        box, _bar = self._box()
        box.show_message("")
        box.show_message("eins")
        box.show_message("")
        self.assertEqual(box.now.text(), "Bereit")
        self.assertEqual([text for _when, text in box.history], ["eins"])

    def test_it_follows_the_progress_of_the_window(self):
        box, bar = self._box()
        bar.setRange(0, 24)
        bar.setValue(7)
        bar.show()
        box.follow()
        self.assertEqual((box.bar.maximum(), box.bar.value()), (24, 7))
        self.assertFalse(box.bar.isHidden())
        bar.hide()
        box.follow()
        self.assertTrue(box.bar.isHidden())


class WindowTests(Base):
    def _window(self):
        from psytags.ui.mainwindow import MainWindow
        w = MainWindow()
        w._autosave.stop()       # the test's config folder goes away before 20 s
        self.addCleanup(w.deleteLater)
        return w

    def test_messages_and_progress_stand_in_the_status_bar_not_in_the_panel(self):
        w = self._window()
        w.message("Suche bei MusicBrainz")
        self.assertEqual(w.status_msg.text(), "Suche bei MusicBrainz")
        self.assertEqual(w.status_box.now.text(), "Suche bei MusicBrainz")
        self.assertEqual(w.status_button.accessibleName(), "Aktivität: Suche bei MusicBrainz")
        self.assertIs(w.progress.parent(), w.status_button)       # the bar next to the message
        self.assertFalse(w.panel_dock.widget().isAncestorOf(w.status_box))
        self.assertTrue(w.statusBar().isAncestorOf(w.status_button))

    def test_a_click_opens_the_last_messages_and_closing_them_unchecks(self):
        w = self._window()
        w.show()
        self.addCleanup(w.close)
        for text in ("eins", "zwei"):
            w.message(text)
        btn = w.status_button
        self.assertFalse(btn.popup.isVisible())
        btn.click()
        self.assertTrue(btn.popup.isVisible())
        self.assertTrue(btn.isChecked())
        self.assertEqual([text for _when, text in w.status_box.history], ["eins"])
        btn.popup.hide()                                    # Escape or a click outside
        self.assertFalse(btn.isChecked())
        btn.click()                                         # the click that closed it does not reopen
        self.assertFalse(btn.popup.isVisible())
        btn.popup.closed_at = 0
        btn.click()
        self.assertTrue(btn.popup.isVisible())
        btn.popup.hide()

    def test_the_popup_sits_above_the_status_bar(self):
        w = self._window()
        w.resize(1200, 800)
        w.show()
        self.addCleanup(w.close)
        btn = w.status_button
        btn.click()
        self.addCleanup(btn.popup.hide)
        top = btn.mapToGlobal(btn.rect().topLeft()).y()
        self.assertLessEqual(btn.popup.geometry().bottom(), top)

    def test_a_change_of_language_or_theme_keeps_the_messages(self):
        w = self._window()
        w.message("eins")
        w.message("zwei")
        new = w.apply_appearance("en", "latte")
        self.addCleanup(new.deleteLater)
        self.addCleanup(set_language, "de")         # the next tests read German texts
        self.addCleanup(theme.apply_theme, self.app, "mocha")
        self.assertIsNot(new, w)
        self.assertEqual(new.status_box.now.text(), "zwei")
        self.assertEqual([text for _when, text in new.status_box.history], ["eins"])

    def test_an_older_timeout_does_not_clear_a_newer_message(self):
        w = self._window()
        w.message("Moods: 9 Dateien", 10000)
        w.message("Statistik")                     # meant to stay
        self.assertFalse(w._message_timer.isActive())
        w.message("kurz", 5000)
        self.assertTrue(w._message_timer.isActive())
        w._message_timer.timeout.emit()
        self.assertEqual(w.status_box.now.text(), "Bereit")

    def test_the_description_of_a_button_goes_by_itself(self):
        from PySide6.QtCore import QCoreApplication
        from PySide6.QtGui import QStatusTipEvent
        w = self._window()
        QCoreApplication.sendEvent(w, QStatusTipEvent("Schreibt Track- und Discnummern."))
        self.assertEqual(w.statusBar().currentMessage(), "Schreibt Track- und Discnummern.")
        with mock.patch.object(w.statusBar(), "showMessage") as show:
            QCoreApplication.sendEvent(w, QStatusTipEvent("Neu"))
        show.assert_called_once_with("Neu", w.STATUS_TIP_MS)          # with a timeout, not for good
        QCoreApplication.sendEvent(w, QStatusTipEvent(""))
        self.assertEqual(w.statusBar().currentMessage(), "")

    def test_the_panel_dialog_has_no_switch_for_it_any_more(self):
        from psytags.ui.dialogs.options import PanelDialog
        d = PanelDialog(config.load_panel())
        self.addCleanup(d.deleteLater)
        self.assertFalse(hasattr(d, "status_box"))


if __name__ == "__main__":
    unittest.main()
