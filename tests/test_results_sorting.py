"""The search results are sorted by a click on a heading, with accessibility paused on macOS."""
import unittest
from unittest import mock

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])


class SortTest(unittest.TestCase):
    def _dialog(self):
        from psytags.ui.dialogs.tagsources import ResultsDialog
        source = mock.MagicMock()
        source.name = "MusicBrainz"
        source.index_columns = ["Album", "Year"]
        rows = [{"Album": "B", "Year": "2001"}, {"Album": "A", "Year": "1999"}, {"Album": "C", "Year": "2010"}]
        d = ResultsDialog(source, rows)
        self.addCleanup(d.deleteLater)
        return d

    def _albums(self, d):
        return [d.tree.topLevelItem(i).text(0) for i in range(d.tree.topLevelItemCount())]

    def test_the_search_order_stays_until_a_click(self):
        d = self._dialog()
        self.assertEqual(self._albums(d), ["B", "A", "C"])
        self.assertFalse(d.tree.isSortingEnabled())         # Qt does not sort by itself

    def test_a_click_on_a_heading_sorts_and_keeps_the_choice(self):
        d = self._dialog()
        d.tree.setCurrentItem(d.tree.topLevelItem(0))       # "B"
        d.tree.header().setSortIndicator(0, Qt.SortOrder.AscendingOrder)
        self.assertEqual(self._albums(d), ["A", "B", "C"])
        self.assertEqual(d.selected()["Album"], "B")
        d.tree.header().setSortIndicator(0, Qt.SortOrder.DescendingOrder)
        self.assertEqual(self._albums(d), ["C", "B", "A"])

    def test_accessibility_is_paused_while_sorting_on_macos(self):
        from psytags.ui import a11y
        calls = []
        with mock.patch.object(a11y.sys, "platform", "darwin"), \
                mock.patch.object(a11y.QAccessible, "isActive", return_value=True), \
                mock.patch.object(a11y.QAccessible, "setActive", side_effect=calls.append):
            d = self._dialog()
            d.tree.header().setSortIndicator(1, Qt.SortOrder.AscendingOrder)
        self.assertEqual(calls, [False, True])
        self.assertEqual(self._albums(d), ["A", "B", "C"])


if __name__ == "__main__":
    unittest.main()
