"""Albums that the second source tagged stand out in the summary and can go to the first again."""
import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from psytags.i18n import set_language
from psytags.ui.dialogs import tagsources as ts
from psytags.ui.mainwindow import MainWindow
from psytags.websources.albumauto import BatchEntry


class _MusicBrainzFirst(unittest.TestCase):
    """The order of the sources comes from the test, not from the settings of this computer."""

    def setUp(self):
        patcher = mock.patch("psytags.websources.tagorder.ready", return_value=["MusicBrainz", "Discogs"])
        patcher.start()
        self.addCleanup(patcher.stop)


def _entry(source, ok=True):
    return BatchEntry(f"A {source}", [], ok, "Album (2020)", [], "", "", source=source)


class ActionTests(_MusicBrainzFirst):
    def test_only_a_finished_album_from_another_source_counts(self):
        self.assertTrue(ts.from_second_source(_entry("Discogs")))
        self.assertFalse(ts.from_second_source(_entry("MusicBrainz")))
        self.assertFalse(ts.from_second_source(_entry("Discogs", ok=False)))

    def test_the_details_column_of_a_discogs_album_goes_to_musicbrainz(self):
        self.assertEqual(ts.summary_action(_entry("Discogs"), 4), "first")
        self.assertEqual(ts.summary_action(_entry("MusicBrainz"), 4), "")

    def test_everything_with_work_left_comes_first(self):
        done = _entry("MusicBrainz")
        no_cover = _entry("MusicBrainz")
        no_cover.cover = "Kein Cover gefunden"
        no_genres = _entry("MusicBrainz")
        no_genres.genres = "Last.fm: keine Genres"
        left_over = _entry("MusicBrainz")
        left_over.leftovers = ["file"]
        rows = [done, no_cover, _entry("Discogs"), no_genres, left_over, _entry("MusicBrainz", ok=False)]
        order = sorted(rows, key=ts.summary_rank)
        self.assertFalse(order[0].ok)
        self.assertIs(order[1], left_over)
        self.assertEqual(order[2].source, "Discogs")
        self.assertEqual(set(map(id, order[3:5])), {id(no_cover), id(no_genres)})
        self.assertIs(order[5], done)


class DialogTests(_MusicBrainzFirst):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        set_language("de")

    def test_a_discogs_album_says_so_and_offers_musicbrainz(self):
        d = ts.BatchSummaryDialog([_entry("MusicBrainz"), _entry("Discogs")], lambda t: t)
        self.addCleanup(d.deleteLater)
        first = d.table.topLevelItem(0)                 # done from Discogs comes before done from MusicBrainz
        self.assertEqual(first.text(1), "Erledigt · Discogs")
        button = d.table.itemWidget(first, 4)
        self.assertEqual(button.text(), "MusicBrainz erneut versuchen")
        button.click()
        self.assertEqual((d.chosen.source, d.action), ("Discogs", "first"))
        self.assertIsNone(d.table.itemWidget(d.table.topLevelItem(1), 4))

    def test_the_button_opens_the_search_of_the_first_source(self):
        e = _entry("Discogs")
        dlg = mock.MagicMock(chosen=e, action="first")
        dlg.exec.return_value = 1
        win = mock.MagicMock(_last_batch=[e])
        first = mock.MagicMock()
        with mock.patch.object(ts, "BatchSummaryDialog", return_value=dlg),                 mock.patch("psytags.websources.tagorder.sources", return_value=(first, [])):
            MainWindow.show_batch_summary(win)
        win.run_source.assert_called_once_with(quick=True, note="Bisher von Discogs", src=first)

    def test_with_discogs_first_a_discogs_album_is_simply_done(self):
        # Discogs asked first and found it: nothing to try again, no highlight
        with mock.patch("psytags.websources.tagorder.ready", return_value=["Discogs", "MusicBrainz"]):
            d = ts.BatchSummaryDialog([_entry("Discogs"), _entry("MusicBrainz")], lambda t: t)
            self.addCleanup(d.deleteLater)
            rows = {d.table.topLevelItem(i).text(0): d.table.topLevelItem(i) for i in range(2)}
            self.assertEqual(rows["A Discogs"].text(1), "Erledigt")
            self.assertIsNone(d.table.itemWidget(rows["A Discogs"], 4))
            self.assertEqual(rows["A MusicBrainz"].text(1), "Erledigt · MusicBrainz")
            self.assertEqual(d.table.itemWidget(rows["A MusicBrainz"], 4).text(), "Discogs erneut versuchen")


if __name__ == "__main__":
    unittest.main()
