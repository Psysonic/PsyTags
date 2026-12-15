"""Long album names in the progress window: one line, cut with an ellipsis, whole in the tooltip."""
import unittest
from unittest import mock

from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtGui import QHelpEvent
from PySide6.QtWidgets import QApplication

from psytags.ui import controls
from psytags.ui.mainwindow import _StayingProgress

app = QApplication.instance() or QApplication([])
LONG = "Band with a Rather Long Name - A TITLE THAT GOES ON… AND ON… AND DOES NOT FIT: INTO ONE LINE"


class ProgressTitleTest(unittest.TestCase):
    def setUp(self):
        self.dialog = _StayingProgress("", 16, None)
        self.addCleanup(self.dialog.deleteLater)
        app.processEvents()

    def _tooltip(self, label) -> str:
        with mock.patch.object(controls.QToolTip, "showText") as show:
            app.sendEvent(label, QHelpEvent(QEvent.Type.ToolTip, QPoint(5, 5), QPoint(5, 5)))
        return show.call_args.args[1] if show.called else ""

    def test_a_long_name_keeps_the_height_of_one_line(self):
        self.dialog.setLabelText("Band - Album")
        app.processEvents()
        before = self.dialog.height()
        self.dialog.setLabelText(LONG)
        app.processEvents()
        label = self.dialog.title_label
        self.assertEqual(self.dialog.height(), before)
        self.assertLessEqual(label.sizeHint().height(), label.height())
        self.assertFalse(label.wordWrap())
        self.assertTrue(label.shown_text().endswith("…"))
        self.assertLessEqual(label.fontMetrics().horizontalAdvance(label.shown_text()), label.width())
        self.assertLessEqual(label.geometry().right(), self.dialog.count_label.geometry().left())

    def test_the_whole_name_stays_within_reach(self):
        self.dialog.setLabelText(LONG)
        app.processEvents()
        self.assertEqual(self.dialog.title_label.text(), LONG)
        self.assertEqual(self._tooltip(self.dialog.title_label), LONG)

    def test_a_short_name_is_untouched(self):
        self.dialog.setLabelText("Band & Friends - Album")
        app.processEvents()
        self.assertEqual(self.dialog.title_label.shown_text(), "Band & Friends - Album")
        self.assertEqual(self._tooltip(self.dialog.title_label), "")
        self.assertEqual(self.dialog.title_label.textFormat(), Qt.TextFormat.PlainText)

    def test_a_long_line_of_requests_is_cut_the_same_way(self):
        self.dialog.follow_activity()
        self.dialog.activity_label.setText("MusicBrainz: Album · " * 12)
        app.processEvents()
        self.assertTrue(self.dialog.activity_label.shown_text().endswith("…"))
        self.assertEqual(self.dialog.width(), 560)


if __name__ == "__main__":
    unittest.main()
