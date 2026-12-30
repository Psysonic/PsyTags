import os
import shutil
import tempfile
import unittest
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton

from psytags import config


class SummaryButtonTests(unittest.TestCase):
    """What can still be done in the result window is a button, one click away."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.dir = tempfile.mkdtemp()                 # dialogs remember their geometry
        cls.orig_config_dir = config.config_dir
        config.config_dir = lambda: cls.dir

    @classmethod
    def tearDownClass(cls):
        config.config_dir = cls.orig_config_dir
        shutil.rmtree(cls.dir, ignore_errors=True)

    @staticmethod
    def _entry(ok=True, cover="", genres="", leftovers=()):
        from psytags.websources import albumauto
        return albumauto.BatchEntry("A", [], ok, "A (2001)", list(leftovers), cover, genres)

    @staticmethod
    def _files(*names):
        return [SimpleNamespace(filename=n) for n in names]

    def test_an_album_with_files_left_over_is_not_done(self):
        from PySide6.QtWidgets import QLabel
        d = self._dialog(self._entry(), self._entry(leftovers=self._files("01 a.flac", "02 b.flac")))
        album = d.table.topLevelItem(0)
        self.assertEqual(album.text(1), "Prüfen · 2 übrig")
        self.assertEqual([album.child(i).text(0) for i in range(3)], ["Alle anhaken", "01 a.flac", "02 b.flac"])
        self.assertTrue(all(album.child(i).checkState(0) == Qt.CheckState.Checked for i in range(3)))
        self.assertTrue(album.isExpanded())
        self.assertEqual(d.table.topLevelItem(1).text(1), "Erledigt")
        self.assertIn("1 erledigt, 1 zu prüfen, 0 offen", [l.text() for l in d.findChildren(QLabel)])
        self.assertEqual(d.trash_btn.text(), "In den Papierkorb (2)")

    def test_tick_all_ticks_every_file_of_the_album(self):
        d = self._dialog(self._entry(leftovers=self._files("01 a.flac", "02 b.flac")))
        album = d.table.topLevelItem(0)
        every, first = album.child(0), album.child(1)
        every.setCheckState(0, Qt.CheckState.Unchecked)
        self.assertEqual(first.checkState(0), Qt.CheckState.Unchecked)
        self.assertFalse(d.trash_btn.isEnabled())
        first.setCheckState(0, Qt.CheckState.Checked)
        self.assertEqual(every.checkState(0), Qt.CheckState.PartiallyChecked)
        self.assertEqual(d.trash_btn.text(), "In den Papierkorb (1)")
        every.setCheckState(0, Qt.CheckState.Checked)
        self.assertEqual(album.child(2).checkState(0), Qt.CheckState.Checked)

    def test_an_album_is_done_once_its_files_are_in_the_recycle_bin(self):
        from PySide6.QtWidgets import QLabel
        from psytags.ui.dialogs.tagsources import BatchSummaryDialog
        e = self._entry(leftovers=self._files("01 a.flac", "02 b.flac"))
        d = BatchSummaryDialog([e], lambda tracks: [])        # nothing stays on disk
        self.addCleanup(d.deleteLater)
        d.trash_btn.click()
        album = d.table.topLevelItem(0)
        self.assertEqual(e.leftovers, [])
        self.assertEqual(album.childCount(), 0)
        self.assertEqual(album.text(1), "Erledigt")
        self.assertIsNone(album.data(1, Qt.ItemDataRole.BackgroundRole))
        self.assertIn("1 erledigt, 0 offen", [l.text() for l in d.findChildren(QLabel)])
        self.assertFalse(d.trash_btn.isEnabled())

    def test_a_file_that_stays_keeps_the_album_to_check(self):
        from psytags.ui.dialogs.tagsources import BatchSummaryDialog
        files = self._files("01 a.flac", "02 b.flac")
        e = self._entry(leftovers=files)
        d = BatchSummaryDialog([e], lambda tracks: [files[1]])  # the second one could not be moved
        self.addCleanup(d.deleteLater)
        d.trash_btn.click()
        album = d.table.topLevelItem(0)
        self.assertEqual(album.text(1), "Prüfen · 1 übrig")
        self.assertEqual([album.child(i).text(0) for i in range(album.childCount())], ["Alle anhaken", "02 b.flac"])

    def test_the_run_statistics_count_albums_to_check(self):
        from psytags.ui.mainwindow import run_statistics
        text = run_statistics([self._entry(), self._entry(leftovers=self._files("x.flac")),
                               self._entry(ok=False)], 5)
        self.assertIn("1 erledigt, 1 zu prüfen, 1 offen", text)
        self.assertIn("1 erledigt, 0 offen", run_statistics([self._entry()], 5))

    def _dialog(self, *entries):
        from psytags.ui.dialogs.tagsources import BatchSummaryDialog
        d = BatchSummaryDialog(list(entries), lambda tracks: tracks)
        self.addCleanup(d.deleteLater)
        d.show()
        QApplication.processEvents()
        return d

    @staticmethod
    def _button(d, column, row=0):
        return d.table.itemWidget(d.table.topLevelItem(row), column)

    def test_a_failed_cover_can_be_fetched_with_one_click(self):
        e = self._entry(cover="zu klein")
        d = self._dialog(e)
        button = self._button(d, 2)
        self.assertEqual(button.text(), "Nachholen")
        self.assertEqual(button.toolTip(), "zu klein")
        self.assertEqual(d.table.topLevelItem(0).text(2), "")
        button.click()
        self.assertIs(d.chosen, e)
        self.assertEqual(d.action, "cover")
        self.assertEqual(d.result(), 1)

    def test_failed_genres_too(self):
        e = self._entry(genres="HTTP 502")
        d = self._dialog(e)
        self._button(d, 3).click()
        self.assertEqual(d.action, "genres")

    def test_an_open_album_can_be_edited_with_one_click(self):
        e = self._entry(ok=False, cover=None, genres=None)
        d = self._dialog(e)
        button = self._button(d, 1)
        self.assertEqual(button.text(), "Bearbeiten")
        self.assertEqual(d.table.topLevelItem(0).text(1), "")
        button.click()
        self.assertIs(d.chosen, e)
        self.assertEqual(d.action, "manual")

    def test_finished_steps_have_no_button(self):
        d = self._dialog(self._entry(cover="", genres=None))
        for column in (1, 2, 3):
            self.assertIsNone(self._button(d, column))
        self.assertEqual(d.table.topLevelItem(0).text(2), "\u2612")

    def test_enter_does_not_press_a_row_button(self):
        d = self._dialog(self._entry(cover="zu klein"))
        self.assertFalse(self._button(d, 2).autoDefault())
        self.assertEqual(self._button(d, 2).objectName(), "RowAction")

    def test_rows_stay_even_and_buttons_fit(self):
        d = self._dialog(self._entry(), self._entry(cover="zu klein"), self._entry(ok=False, cover=None, genres=None))
        d.table.doItemsLayout()
        rows = [d.table.topLevelItem(i) for i in range(3)]
        self.assertEqual(len({d.table.visualItemRect(r).height() for r in rows}), 1)
        for column in (1, 2):
            button = next(d.table.itemWidget(r, column) for r in rows if d.table.itemWidget(r, column))
            self.assertGreaterEqual(d.table.columnWidth(column), button.sizeHint().width())

    def test_the_text_of_a_button_always_fits(self):
        from psytags.ui import theme
        d = self._dialog(self._entry(cover="zu klein"))
        d.setStyleSheet(theme.style_sheet())    # the style sheet decides the real size of the button
        d.show()
        self.addCleanup(d.close)
        QApplication.processEvents()
        button = self._button(d, 2)
        needed = button.fontMetrics().horizontalAdvance(button.text()) + 26     # padding, border, margin
        self.assertGreaterEqual(button.width(), needed)

    def test_the_close_button_speaks_the_language_of_the_app(self):
        from PySide6.QtWidgets import QDialogButtonBox
        d = self._dialog(self._entry(cover="zu klein"))
        close = d.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Close)
        self.assertEqual(close.text(), "Schließen")

    def test_a_click_on_the_album_leads_to_it(self):
        from psytags.ui.dialogs.tagsources import summary_action
        e = self._entry(cover="zu klein")
        e.tracks = self._files("01 a.flac")
        d = self._dialog(e)
        d.table.itemClicked.emit(d.table.topLevelItem(0), 0)
        self.assertEqual((d.chosen, d.action, d.result()), (e, "show", 1))
        self.assertEqual((d.show_tracks, d.show_current), (e.tracks, None))
        self.assertEqual(summary_action(self._entry(ok=False), 0), "show")

    def test_a_click_on_a_file_left_over_leads_to_that_file(self):
        files = self._files("01 a.flac", "02 b.flac")
        e = self._entry(leftovers=files)
        d = self._dialog(e)
        d.table.itemClicked.emit(d.table.topLevelItem(0).child(2), 0)
        self.assertEqual((d.chosen, d.action), (e, "show"))
        self.assertEqual((d.show_tracks, d.show_current), ([files[1]], files[1]))

    def test_tick_all_leads_to_the_album(self):
        e = self._entry(leftovers=self._files("01 a.flac"))
        d = self._dialog(e)
        d.table.itemClicked.emit(d.table.topLevelItem(0).child(0), 0)
        self.assertEqual(d.show_tracks, e.tracks)

    def test_ticking_a_box_stays_in_the_summary(self):
        e = self._entry(leftovers=self._files("01 a.flac"))
        d = self._dialog(e)
        row = d.table.topLevelItem(0).child(1)
        row.setCheckState(0, Qt.CheckState.Unchecked)       # a click on the box ticks first, then "clicked"
        d.table.itemClicked.emit(row, 0)
        self.assertIsNone(d.chosen)
        self.assertTrue(d.isVisible())

    def test_other_columns_do_not_jump(self):
        d = self._dialog(self._entry())
        d.table.itemClicked.emit(d.table.topLevelItem(0), 4)
        self.assertIsNone(d.chosen)

    def test_double_click_is_no_longer_explained(self):
        from PySide6.QtWidgets import QLabel
        d = self._dialog(self._entry(cover="zu klein"))
        self.assertFalse([l.text() for l in d.findChildren(QLabel) if "Doppelklick" in l.text()])
        self.assertFalse([b.text() for b in d.findChildren(QPushButton) if b.text() == "Manuell bearbeiten"])


class ResultOrderTests(unittest.TestCase):
    """The list keeps the order of the search: the best edition is on top and preselected."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.dir = tempfile.mkdtemp()
        cls.orig_config_dir = config.config_dir
        config.config_dir = lambda: cls.dir

    @classmethod
    def tearDownClass(cls):
        config.config_dir = cls.orig_config_dir
        shutil.rmtree(cls.dir, ignore_errors=True)

    ROWS = [{"Score": "100", "Album": "Richtig", "_preview": ""}, {"Score": "83", "Album": "Pt. II", "_preview": ""},
            {"Score": "33", "Album": "Anderes", "_preview": ""}, {"Score": "69", "Album": "Live", "_preview": ""}]

    def _dialog(self):
        from psytags.ui.dialogs.tagsources import ResultsDialog
        d = ResultsDialog(SimpleNamespace(name="Reihenfolge", index_columns=["Score", "Album"]), list(self.ROWS))
        self.addCleanup(d.deleteLater)
        d.show()
        QApplication.processEvents()
        return d

    @staticmethod
    def _albums(d):
        return [d.tree.topLevelItem(i).text(1) for i in range(d.tree.topLevelItemCount())]

    def test_a_lower_score_never_moves_above_100(self):
        d = self._dialog()
        self.assertEqual(self._albums(d), ["Richtig", "Pt. II", "Anderes", "Live"])
        self.assertIs(d.selected(), self.ROWS[0])

    def test_columns_can_still_be_sorted_by_hand(self):
        d = self._dialog()
        # sorted by the dialog itself on a click on a heading, not by Qt (macOS crash, see a11y.paused)
        self.assertTrue(d.tree.header().sectionsClickable())
        self.assertTrue(d.tree.header().isSortIndicatorShown())
        d.tree.header().setSortIndicator(1, Qt.SortOrder.AscendingOrder)
        self.assertEqual(self._albums(d)[0], "Anderes")

    def test_a_sorting_from_last_time_does_not_change_the_order(self):
        first = self._dialog()
        first.tree.sortByColumn(1, Qt.SortOrder.AscendingOrder)
        first.accept()
        QApplication.processEvents()
        second = self._dialog()
        self.assertEqual(self._albums(second), ["Richtig", "Pt. II", "Anderes", "Live"])
        self.assertIs(second.selected(), self.ROWS[0])


class TagSourceButtonTests(unittest.TestCase):
    """Wizard buttons of the tag source dialogs: [< Back] [Next >] [Cancel], Enter = Next."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.dir = tempfile.mkdtemp()                 # dialogs remember their geometry
        cls.orig_config_dir = config.config_dir
        config.config_dir = lambda: cls.dir

    @classmethod
    def tearDownClass(cls):
        config.config_dir = cls.orig_config_dir
        shutil.rmtree(cls.dir, ignore_errors=True)

    def _dialog(self):
        from psytags.ui.dialogs.tagsources import ResultsDialog
        d = ResultsDialog(SimpleNamespace(name="Test", index_columns=["Album"]),
                          [{"Album": "Make Me Real", "_preview": "https://example.invalid"}])
        d.show()
        QApplication.processEvents()
        return d

    @staticmethod
    def _button(d, text):
        return next(b for b in d.findChildren(QPushButton) if text in b.text().replace("&", ""))

    def test_next_is_default_and_enter_continues(self):
        d = self._dialog()
        self.assertTrue(self._button(d, "Weiter").isDefault())
        self.assertFalse(self._button(d, "Vorschau").isDefault())
        QTest.keyClick(d.tree, Qt.Key.Key_Return)
        self.assertEqual(d.result(), 1)

    def test_heading_names_source_and_hits(self):
        d = self._dialog()
        self.assertEqual(d.title_label.text(), "Suchergebnisse")
        self.assertEqual(d.subtitle_label.text(), "Test · 1 Treffer")

    def test_note_joins_the_heading(self):
        d = self._dialog()
        d.add_note("Nicht sicher erkannt")
        self.assertEqual(d.subtitle_label.text(), "Test · 1 Treffer · Nicht sicher erkannt")

    def test_own_heading_replaces_title_and_lead(self):
        d = self._dialog()
        d.set_heading("Cover von MusicBrainz", "Bitte das passende Album wählen")
        self.assertEqual(d.title_label.text(), "Cover von MusicBrainz")
        self.assertEqual(d.windowTitle(), "Cover von MusicBrainz")
        self.assertEqual(d.subtitle_label.text(), "Bitte das passende Album wählen · 1 Treffer")

    def test_next_is_the_highlighted_button(self):
        d = self._dialog()
        self.assertEqual(self._button(d, "Weiter").objectName(), "DialogPrimary")
        self.assertNotIn("&", self._button(d, "Weiter").text())

    def test_back_sits_directly_left_of_next(self):
        d = self._dialog()
        back, nxt = self._button(d, "Zurück"), self._button(d, "Weiter")
        self.assertEqual(back.parent(), nxt.parent())
        self.assertLess(back.x(), nxt.x())
        self.assertLessEqual(nxt.x() - back.geometry().right(), 12)
        back.click()
        self.assertEqual(d.result(), 2)


if __name__ == "__main__":
    unittest.main()


class BlockMoveTests(unittest.TestCase):
    """Several marked files move together in the adjust dialog and stay marked."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.dir = tempfile.mkdtemp()
        cls.orig_config_dir = config.config_dir
        config.config_dir = lambda: cls.dir

    @classmethod
    def tearDownClass(cls):
        config.config_dir = cls.orig_config_dir
        shutil.rmtree(cls.dir, ignore_errors=True)

    def _dialog(self, n=6):
        from psytags.track import Track
        from psytags.ui.dialogs.tagsources import AdjustDialog
        from psytags.websources.base import Album
        folder = os.path.join(tempfile.gettempdir(), "album")
        self.files = [Track(os.path.join(folder, f"file{i}.mp3")) for i in range(n)]
        album = Album(fields={"TITLE": [f"Song {i}" for i in range(n)]}, per_track={"TITLE"}, tracks=n)
        d = AdjustDialog(album, list(self.files))
        self.addCleanup(d.deleteLater)
        return d

    def test_a_hint_when_the_tags_name_another_edition(self):
        d = self._dialog()
        self.assertNotIn("Tags", d.hint.text())
        for i, f in enumerate(self.files):
            f.set("TRACK", f"{i + 4}/18")
        from psytags.ui.dialogs.tagsources import AdjustDialog
        d = AdjustDialog(d.album, list(self.files))
        self.addCleanup(d.deleteLater)
        self.assertIn("18", d.hint.text())

    def test_the_title_and_length_of_the_source_can_be_resized(self):
        from PySide6.QtWidgets import QHeaderView
        d = self._dialog(2)
        header = d.source_table.header()
        for column in range(header.count() - 1):
            self.assertEqual(header.sectionResizeMode(column), QHeaderView.ResizeMode.Interactive)

    def test_a_state_saved_by_an_older_version_does_not_lock_the_columns(self):
        from PySide6.QtWidgets import QHeaderView
        from psytags.ui import persist
        d = self._dialog(2)
        d.source_table.header().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        persist._save(d, "ts_adjust")                  # what an older version left behind
        header = self._dialog(2).source_table.header()
        self.assertEqual(header.sectionResizeMode(1), QHeaderView.ResizeMode.Interactive)

    def test_a_long_source_title_fits_its_column_at_first(self):
        from psytags.track import Track
        from psytags.ui.dialogs.tagsources import AdjustDialog
        from psytags.websources.base import Album
        long = "A Very Long Song Title (Extended Live Version Recorded Somewhere Far Away)"
        folder = os.path.join(tempfile.gettempdir(), "album")
        files = [Track(os.path.join(folder, "file0.mp3"))]
        d = AdjustDialog(Album(fields={"TITLE": [long]}, per_track={"TITLE"}, tracks=1), files)
        self.addCleanup(d.deleteLater)
        needed = d.source_table.fontMetrics().horizontalAdvance(long)
        self.assertGreaterEqual(d.source_table.columnWidth(1), needed)

    def _mark(self, d, *rows):
        d.table.clearSelection()
        for r in rows:
            d.table.topLevelItem(r).setSelected(True)

    def _order(self, d):
        return [self.files.index(f) for f in d.files]

    def test_a_block_moves_up_and_stays_marked(self):
        d = self._dialog()
        self._mark(d, 2, 3, 4)
        d._move(-1)
        self.assertEqual(self._order(d), [0, 2, 3, 4, 1, 5])
        self.assertEqual(d.table.selected_rows(), [1, 2, 3])
        d._move(-1)
        self.assertEqual(self._order(d), [2, 3, 4, 0, 1, 5])

    def test_a_block_at_the_edge_stays_together(self):
        d = self._dialog()
        self._mark(d, 0, 1)
        d._move(-1)
        self.assertEqual(self._order(d), [0, 1, 2, 3, 4, 5])
        self._mark(d, 4, 5)
        d._move(1)
        self.assertEqual(self._order(d), [0, 1, 2, 3, 4, 5])
        self.assertEqual(d.table.selected_rows(), [4, 5])

    def test_a_block_moves_down(self):
        d = self._dialog()
        self._mark(d, 0, 1)
        d._move(1)
        self.assertEqual(self._order(d), [2, 0, 1, 3, 4, 5])
        self.assertEqual(d.table.selected_rows(), [1, 2])

    def test_dropped_files_land_together_in_front_of_the_target(self):
        d = self._dialog()
        d.table.dropped.emit([1, 4], 3)                    # two files that were apart
        self.assertEqual(self._order(d), [0, 2, 1, 4, 3, 5])
        self.assertEqual(d.table.selected_rows(), [2, 3])
        d.table.dropped.emit([2, 3], 6)                    # behind the last row
        self.assertEqual(self._order(d), [0, 2, 3, 5, 1, 4])
        d.table.dropped.emit([4, 5], 0)
        self.assertEqual(self._order(d), [1, 4, 0, 2, 3, 5])

    def test_one_file_still_moves_by_the_current_row(self):
        d = self._dialog()
        d.table.clearSelection()
        d.table.setCurrentItem(d.table.topLevelItem(3))
        d._move(-1)
        self.assertEqual(self._order(d), [0, 1, 3, 2, 4, 5])


class SetAsideTests(unittest.TestCase):
    """Files without a fitting title stand below the tracks and get no tags."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.dir = tempfile.mkdtemp()
        cls.orig_config_dir = config.config_dir
        config.config_dir = lambda: cls.dir

    @classmethod
    def tearDownClass(cls):
        config.config_dir = cls.orig_config_dir
        shutil.rmtree(cls.dir, ignore_errors=True)

    def setUp(self):
        from psytags.i18n import language, set_language
        self.addCleanup(set_language, language())
        set_language("de")

    def _dialog(self, titles, songs=("One", "Two", "Three", "Four"), lengths=(), secs=()):
        from psytags.track import Track
        from psytags.ui.dialogs.tagsources import AdjustDialog
        from psytags.websources.base import Album
        files = []
        for i, title in enumerate(titles):
            t = Track(os.path.join(tempfile.gettempdir(), "album", f"{title}.mp3"))
            t.set("TITLE", title)
            if secs:
                t.data.info.length = secs[i]
            files.append(t)
        d = AdjustDialog(Album(fields={"TITLE": list(songs)}, per_track={"TITLE"}, tracks=len(songs),
                               lengths=list(lengths)), files)
        self.addCleanup(d.deleteLater)
        return d

    @staticmethod
    def _names(d):
        return [t.filename[:-4] if t is not None else None for t in d.files]

    @staticmethod
    def _rows(d):
        return [d.table.topLevelItem(r).text(1) or d.table.topLevelItem(r).text(0)
                for r in range(d.table.topLevelItemCount())]

    def test_they_stand_under_a_heading_and_are_not_written(self):
        d = self._dialog(["Two", "Xyz", "Four", "Qrs"])
        self.assertEqual(self._names(d), [None, "Two", None, "Four", "Xyz", "Qrs"])
        self.assertEqual(self._rows(d), ["(ohne Datei)", "Two.mp3", "(ohne Datei)", "Four.mp3",
                                         "Ohne passenden Titel, bleiben unverändert", "Xyz.mp3", "Qrs.mp3"])
        self.assertEqual(d.source_table.topLevelItemCount(), d.table.topLevelItemCount())
        self.assertEqual([t.filename for t, _v in d.plan()], ["Two.mp3", "Four.mp3"])
        self.assertEqual(d.leftovers(), [])

    def test_no_heading_when_every_file_has_a_track(self):
        self.assertEqual(self._rows(self._dialog(["One", "Two", "Three", "Four"])),
                         ["One.mp3", "Two.mp3", "Three.mp3", "Four.mp3"])

    def test_dropped_on_an_empty_track_a_file_fills_it_and_the_others_stay(self):
        d = self._dialog(["Two", "Xyz", "Four", "Qrs"])
        d.table.dropped.emit([6], 2)                       # "Qrs", below the heading
        self.assertEqual(self._names(d), [None, "Two", "Qrs", "Four", "Xyz"])
        self.assertEqual(d.table.selected_rows(), [2])

    def test_dropped_between_two_files_the_next_empty_track_makes_room(self):
        d = self._dialog(["One", "Two", "Four", "Xyz"])
        d.table.dropped.emit([5], 1)
        self.assertEqual(self._names(d), ["One", "Xyz", "Two", "Four"])

    def test_dropped_below_the_tracks_a_file_leaves_its_track_empty(self):
        d = self._dialog(["One", "Two", "Four", "Xyz"])
        d.table.dropped.emit([1], d.table.topLevelItemCount())
        self.assertEqual(self._names(d), ["One", None, None, "Four", "Xyz", "Two"])

    def test_up_takes_a_file_to_the_nearest_empty_track(self):
        d = self._dialog(["One", "Two", "Four", "Xyz"])
        d.table.setCurrentItem(d.table.topLevelItem(5))
        d._move(-1)
        self.assertEqual(self._names(d), ["One", "Two", "Xyz", "Four"])
        self.assertEqual(d.table.selected_rows(), [2])

    def test_up_takes_several_files_to_the_empty_tracks(self):
        d = self._dialog(["Two", "Xyz", "Four", "Qrs"])
        for r in (5, 6):
            d.table.topLevelItem(r).setSelected(True)
        d._move(-1)
        self.assertEqual(self._names(d), ["Xyz", "Two", "Qrs", "Four"])

    def test_an_empty_track_moved_below_the_tracks_leaves_no_empty_row_there(self):
        d = self._dialog(["One", "Two", "Three", "Xyz"])
        d.table.setCurrentItem(d.table.topLevelItem(3))
        d._move(1)
        self.assertEqual(self._names(d), ["One", "Two", "Three", "Xyz"])

    def test_the_heading_cannot_be_marked_or_moved(self):
        d = self._dialog(["One", "Two", "Four", "Xyz"])
        before = self._names(d)
        d.table.dropped.emit([4], 0)
        self.assertEqual(self._names(d), before)
        self.assertFalse(d.table.topLevelItem(4).flags() & Qt.ItemFlag.ItemIsSelectable)

    def test_the_button_says_how_many_fit_and_whether_anything_changed(self):
        d = self._dialog(["Two", "Xyz", "Four", "Qrs"])
        self.assertEqual(d.result.text(), "")
        d._realign(False)
        self.assertEqual(d.result.text(), "Nach Titel: 2 von 4 Dateien passen, Reihenfolge unverändert")
        d.table.dropped.emit([6], 2)
        self.assertEqual(d.result.text(), "")              # no longer true after moving a file
        d._realign(False)
        self.assertEqual(d.result.text(), "Nach Titel: 2 von 4 Dateien passen")

    def test_by_length_counts_the_files_whose_length_fits(self):
        d = self._dialog(["One", "Two", "Xyz"], lengths=["3:00", "4:00", "5:00", "6:00"], secs=[181.0, 260.0, 100.0])
        d._realign(True)
        self.assertEqual(d.result.text(), "Nach Länge: 1 von 3 Dateien passen, Reihenfolge unverändert")


class DvdTracksBoxTests(unittest.TestCase):
    """The adjust dialog offers the tracks of a DVD only when files are left for them."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.dir = tempfile.mkdtemp()
        cls.orig_config_dir = config.config_dir
        config.config_dir = lambda: cls.dir

    @classmethod
    def tearDownClass(cls):
        config.config_dir = cls.orig_config_dir
        shutil.rmtree(cls.dir, ignore_errors=True)

    def _dialog(self, titles):
        from psytags.track import Track
        from psytags.ui.dialogs.tagsources import AdjustDialog
        from psytags.websources.base import Album
        folder = os.path.join(tempfile.gettempdir(), "album")
        files = []
        for title in titles:
            t = Track(os.path.join(folder, f"{title}.mp3"))
            t.set("TITLE", title)
            files.append(t)
        whole = Album(fields={"TITLE": ["One", "Two", "Film", "Live Song"]}, per_track={"TITLE"},
                      tracks=4, video_tracks=[2, 3])
        whole.audio_only = Album(fields={"TITLE": ["One", "Two"]}, per_track={"TITLE"}, tracks=2)
        d = AdjustDialog(whole.audio_only, files, whole=whole)
        self.addCleanup(d.deleteLater)
        return d

    def test_files_of_the_cds_alone_get_no_box(self):
        d = self._dialog(["One", "Two"])
        self.assertTrue(d.dvd_box.isHidden())

    def test_a_file_left_over_gets_the_box_unticked(self):
        d = self._dialog(["One", "Two", "Other"])
        self.assertFalse(d.dvd_box.isHidden())
        self.assertFalse(d.dvd_box.isChecked())
        self.assertEqual(d.album.tracks, 2)
        d.dvd_box.setChecked(True)
        self.assertEqual(d.album.tracks, 4)
        shown = [d.source_table.topLevelItem(r).text(1) for r in range(d.source_table.topLevelItemCount())]
        self.assertEqual([title for title in shown if title], ["One", "Two", "Film", "Live Song"])

    def test_a_file_with_a_dvd_title_ticks_it_and_lands_there(self):
        d = self._dialog(["One", "Two", "Live Song"])
        self.assertTrue(d.dvd_box.isChecked())
        self.assertEqual(d.files[3].filename, "Live Song.mp3")
        self.assertEqual([t.filename for t, _v in d.plan()], ["One.mp3", "Two.mp3", "Live Song.mp3"])
        d.dvd_box.setChecked(False)
        self.assertEqual([t.filename for t in d.leftovers()], ["Live Song.mp3"])


class DropScrollTests(unittest.TestCase):
    """After a drop the list stays where it is, wherever Qt thinks the pointer is."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.dir = tempfile.mkdtemp()
        cls.orig_config_dir = config.config_dir
        config.config_dir = lambda: cls.dir

    @classmethod
    def tearDownClass(cls):
        config.config_dir = cls.orig_config_dir
        shutil.rmtree(cls.dir, ignore_errors=True)

    def test_the_scrolling_at_the_edge_ends_with_the_drop(self):
        import time
        from PySide6.QtCore import QPointF
        from PySide6.QtGui import QCursor
        from PySide6.QtWidgets import QAbstractItemView
        from psytags.track import Track
        from psytags.ui.dialogs.tagsources import AdjustDialog
        from psytags.websources.base import Album
        n = 60
        files = [Track(os.path.join(tempfile.gettempdir(), "album", f"file{i}.mp3")) for i in range(n)]
        album = Album(fields={"TITLE": [f"Song {i}" for i in range(n)]}, per_track={"TITLE"}, tracks=n)
        d = AdjustDialog(album, files)
        self.addCleanup(d.deleteLater)
        d.resize(1180, 660)
        d.show()
        self.app.processEvents()
        table, bar = d.table, d.table.verticalScrollBar()
        bar.setValue(bar.maximum())
        table.setCurrentItem(table.topLevelItem(50))
        table.setState(QAbstractItemView.State.DraggingState)
        table.startAutoScroll()                          # as while dragging near the edge

        class Drop:
            def source(self):
                return table

            def position(self):
                return QPointF(table.visualItemRect(table.topLevelItem(45)).center())

            def setDropAction(self, _action):
                pass

            def accept(self):
                pass
        table.dropEvent(Drop())
        kept = bar.value()
        QCursor.setPos(-500, -500)                       # a pointer Qt places above the list
        end = time.monotonic() + 0.8
        while time.monotonic() < end:
            self.app.processEvents()
        self.assertGreater(kept, 0)
        self.assertEqual(bar.value(), kept)
