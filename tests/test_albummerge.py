import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from psytags import albummerge, config, undo
from psytags.numbering import NumberFormat
from psytags.track import Track
from psytags.ui.filelist import FileListModel, FileListView, album_bands, disc_lines
from psytags.websources import albumauto


def _track(folder, album, track, disc=None, **fields):
    t = Track(os.path.join(folder, f"{track:02d} Song {track}.flac"))
    t.set("ALBUM", album)
    t.set("TRACK", str(track))
    if disc:
        t.set("DISCNUMBER", disc)
    for name, value in fields.items():
        t.set(name, value)
    return t


def _apply(plan, tracks):
    for t in tracks:
        for name, values in plan.get(id(t), {}).items():
            t.set(name, values)


FMT = NumberFormat()        # 01/12 and 01/02, as the default options


class PlanTests(unittest.TestCase):
    def setUp(self):
        self.cd1 = [_track("Album CD1", "Hits", n, ALBUMARTIST="Band", YEAR="1999") for n in (1, 2)]
        self.cd2 = [_track("Album CD2", "Hits (Deluxe)", n, YEAR="2005") for n in (1, 2, 3)]

    def test_a_whole_album_becomes_the_next_disc(self):
        plan = albummerge.plan(self.cd1, self.cd2, own_disc=True, fmt=FMT)
        _apply(plan, self.cd1 + self.cd2)
        self.assertEqual([t.get("DISCNUMBER") for t in self.cd1], [["01/02"]] * 2)
        self.assertEqual([t.get("DISCNUMBER") for t in self.cd2], [["02/02"]] * 3)
        self.assertEqual([t.get("TRACK") for t in self.cd2], [["1"], ["2"], ["3"]])

    def test_moving_tracks_take_over_the_album_fields(self):
        _apply(albummerge.plan(self.cd1, self.cd2, own_disc=True, fmt=FMT), self.cd2)
        for t in self.cd2:
            self.assertEqual((t.get("ALBUM"), t.get("ALBUMARTIST"), t.get("YEAR")),
                             (["Hits"], ["Band"], ["1999"]))

    def test_an_album_of_two_discs_moves_as_discs_three_and_four(self):
        for t, d in zip(self.cd2, ("1/2", "2/2", "2/2")):
            t.set("DISCNUMBER", d)
        _apply(albummerge.plan(self.cd1, self.cd2, own_disc=True, fmt=FMT), self.cd1 + self.cd2)
        self.assertEqual([t.get("DISCNUMBER")[0] for t in self.cd2], ["02/03", "03/03", "03/03"])

    def test_single_files_are_numbered_on_on_the_last_disc(self):
        extra = [_track("Elsewhere", "Other", 7)]
        plan = albummerge.plan(self.cd1, extra, own_disc=False, fmt=FMT)
        _apply(plan, self.cd1 + extra)
        self.assertEqual(extra[0].get("TRACK"), ["03/03"])
        self.assertEqual([t.get("TRACK") for t in self.cd1], [["01/03"], ["02/03"]])
        self.assertEqual(extra[0].get("ALBUM"), ["Hits"])

    def test_no_disc_number_where_the_format_has_none_and_there_is_one_disc(self):
        fmt = NumberFormat(disc_on=False)
        plan = albummerge.plan(self.cd1, [_track("X", "Other", 1)], own_disc=False, fmt=fmt)
        self.assertTrue(all("DISCNUMBER" not in v for v in plan.values()))

    def test_whole_album_or_single_files(self):
        albums = [self.cd1, self.cd2]
        self.assertTrue(albummerge.is_whole_album(self.cd2, albums))
        self.assertFalse(albummerge.is_whole_album(self.cd2[:1], albums))


class LinkTests(unittest.TestCase):
    def test_linked_tracks_are_one_album_across_folders(self):
        a, b = _track("Album CD1", "Hits", 1), _track("Album Bonus", "Hits", 1)
        self.assertEqual(len(albumauto.group_albums([a, b])), 2)
        a.album_link = b.album_link = albummerge.new_link()
        self.assertEqual(albumauto.group_albums([a, b]), [[a, b]])

    def test_undo_takes_the_link_back(self):
        t = _track("Album", "Hits", 1)
        rec = undo.Recorder("merge")
        rec.before(t)
        t.album_link = albummerge.new_link()
        op = rec.finish()
        self.assertIsNotNone(op)
        stack = undo.UndoStack()
        stack.push(op)
        stack.undo(None)
        self.assertIsNone(t.album_link)
        stack.redo(None)
        self.assertIsNotNone(t.album_link)


class GatherTests(unittest.TestCase):
    def test_the_merged_album_comes_together_at_its_first_track(self):
        a1, a2 = _track("A", "A", 1, "1/2"), _track("A", "A", 2, "1/2")
        x = _track("X", "X", 1)
        b1 = _track("B", "A", 1, "2/2")
        m = FileListModel([config.Column(**c.__dict__) for c in config.DEFAULT_COLUMNS])
        m.set_tracks([a1, a2, x, b1])
        m.gather_album([b1, a1, a2])
        self.assertEqual(m.rows, [a1, a2, b1, x])


class DiscLineTests(unittest.TestCase):
    def test_two_discs_in_one_folder_get_a_line_each_without_a_folder(self):
        rows = [_track("Album", "A", 1, "1/2"), _track("Album", "A", 2, "1/2"), _track("Album", "A", 1, "2/2")]
        lines = disc_lines(album_bands(rows))
        self.assertEqual(sorted(lines), [0, 2])
        self.assertEqual((lines[0].label, lines[0].folder, len(lines[0].tracks)), ("CD 1", "", 2))

    def test_an_album_from_two_folders_names_the_folder_of_each_disc(self):
        a, b = _track("Album CD1", "A", 1, "1/2"), _track("Album Bonus", "A", 1, "2/2")
        a.album_link = b.album_link = albummerge.new_link()
        lines = disc_lines(album_bands([a, b]))
        self.assertEqual([lines[r].folder for r in sorted(lines)], [a.folder, b.folder])

    def test_one_disc_in_one_folder_gets_no_line(self):
        self.assertEqual(disc_lines(album_bands([_track("Album", "A", 1), _track("Album", "A", 2)])), {})


class KeyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.albums = [[_track(name, name, n) for n in (1, 2)] for name in ("A", "B", "C")]
        m = FileListModel([config.Column(**c.__dict__) for c in config.DEFAULT_COLUMNS])
        m.set_tracks([t for album in self.albums for t in album])
        self.view = FileListView(m)
        self.addCleanup(self.view.deleteLater)
        self.view._refresh_bands()

    def _key(self, key, ctrl=False):
        mods = Qt.KeyboardModifier.ControlModifier if ctrl else Qt.KeyboardModifier.NoModifier
        QTest.keyClick(self.view, key, mods)
        return self.view.selected_tracks()

    def test_down_and_up_go_from_heading_to_heading(self):
        a, b, c = self.albums
        self.view.select_tracks(a, a[0])
        self.assertEqual(self._key(Qt.Key.Key_Down), b)
        self.assertEqual(self._key(Qt.Key.Key_Down), c)
        self.assertEqual(self._key(Qt.Key.Key_Down), c)          # the last album stays
        self.assertEqual(self._key(Qt.Key.Key_Up), b)

    def test_ctrl_goes_from_a_heading_into_its_tracks_and_on_across_albums(self):
        a, b, _ = self.albums
        self.view.select_tracks(a, a[0])
        self.assertEqual(self._key(Qt.Key.Key_Down, ctrl=True), [a[0]])
        self.assertEqual(self._key(Qt.Key.Key_Down, ctrl=True), [a[1]])
        self.assertEqual(self._key(Qt.Key.Key_Down, ctrl=True), [b[0]])

    def test_ctrl_up_from_a_heading_goes_to_the_last_track_before(self):
        a, b, _ = self.albums
        self.view.select_tracks(b, b[0])
        self.assertEqual(self._key(Qt.Key.Key_Up, ctrl=True), [a[1]])

    def test_from_a_track_the_arrows_go_to_the_next_or_own_heading(self):
        a, b, _ = self.albums
        self.view.select_tracks([b[1]], b[1])
        self.assertEqual(self._key(Qt.Key.Key_Up), b)
        self.view.select_tracks([a[1]], a[1])
        self.assertEqual(self._key(Qt.Key.Key_Down), b)


    def test_the_chosen_album_moves_to_the_top_of_the_list(self):
        albums = [[_track(f"Album {i}", f"Album {i}", n) for n in range(1, 6)] for i in range(8)]
        m = FileListModel([config.Column(**c.__dict__) for c in config.DEFAULT_COLUMNS])
        m.set_tracks([t for album in albums for t in album])
        view = FileListView(m)
        self.addCleanup(view.deleteLater)
        view.resize(600, 300)
        view.show()
        view._refresh_bands()
        view.updateGeometries()
        view.select_tracks(albums[0], albums[0][0])
        for _ in range(3):
            QTest.keyClick(view, Qt.Key.Key_Down)
        self.assertEqual(view.selected_tracks(), albums[3])
        self.assertEqual(view.rowAt(1), m.rows.index(albums[3][0]))

    def test_dragging_shows_a_small_label_not_every_row(self):
        a, b, _ = self.albums
        self.assertEqual(self.view.drag_label_text(a), "2 Titel · A")
        self.assertEqual(self.view.drag_label_text(a + b), "4 Titel")
        label = self.view._drag_label(a + b)
        self.assertLess(label.height() / label.devicePixelRatio(), 60)

    def test_a_heading_drag_hands_over_the_album_files(self):
        a = self.albums[0]
        self.view.select_tracks(a, a[0])
        with mock.patch("psytags.ui.filelist.QDrag") as drag:
            self.view.startDrag(Qt.DropAction.CopyAction)
        urls = drag.return_value.setMimeData.call_args[0][0].urls()
        self.assertEqual([u.toLocalFile() for u in urls], [t.path.replace("\\", "/") for t in a])
        self.assertIsNone(self.view._drag_tracks)


class WindowMergeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        os.makedirs(os.path.join(d.name, "data"))
        patcher = mock.patch.object(config, "config_dir", lambda: d.name)
        patcher.start()
        self.addCleanup(patcher.stop)
        from psytags.ui.mainwindow import MainWindow
        self.w = MainWindow()
        self.w._autosave.stop()
        self.addCleanup(self.w.deleteLater)
        self.cd1 = [_track("Album CD1", "Hits", n) for n in (1, 2)]
        self.cd2 = [_track("Album CD2", "Hits (Deluxe)", n) for n in (1, 2)]
        self.other = [_track("Other", "Other", 1)]
        self.w.model.set_tracks(self.cd1 + self.other + self.cd2)

    def _no_files(self):
        return mock.patch.object(self.w, "_write", side_effect=lambda _label, ts, mutate: [mutate(t) for t in ts] and len(ts))

    def test_a_whole_album_dropped_on_another_becomes_its_second_disc_without_asking(self):
        with self._no_files(), mock.patch.object(self.w, "_ask_merge") as ask:
            self.w.merge_albums(self.cd1, self.cd2)
        ask.assert_not_called()
        self.assertEqual(albumauto.group_albums(list(self.w.model.rows)), [self.cd1 + self.cd2, self.other])
        self.assertEqual(self.w.model.rows, self.cd1 + self.cd2 + self.other)
        self.assertEqual([t.get("DISCNUMBER")[0] for t in self.cd2], ["02/02", "02/02"])

    def test_single_files_ask_and_cancel_changes_nothing(self):
        with self._no_files(), mock.patch.object(self.w, "_ask_merge", return_value=None) as ask:
            self.w.merge_albums(self.cd1, self.cd2[:1])
        ask.assert_called_once()
        self.assertIsNone(self.cd2[0].album_link)
        self.assertEqual(self.cd2[0].get("ALBUM"), ["Hits (Deluxe)"])

    def test_split_makes_the_albums_separate_again_and_undo_merges_them_back(self):
        with self._no_files():
            self.w.merge_albums(self.cd1, self.cd2)
        self.w.view.select_tracks(self.cd1)
        self.w.split_selected()
        self.assertEqual(len(albumauto.group_albums(self.cd1 + self.cd2)), 2)
        self.w.undo.undo(self.w.opts)
        self.assertEqual(len(albumauto.group_albums(self.cd1 + self.cd2)), 1)

    def test_the_menu_entry_merges_the_selected_albums(self):
        self.w.view.select_tracks(self.cd1 + self.cd2)
        self.assertTrue(self.w.act_merge.isEnabled())
        with self._no_files():
            self.w.act_merge.trigger()
        self.assertIsNotNone(self.cd2[0].album_link)
        self.assertEqual(self.cd2[0].get("ALBUM"), ["Hits"])


if __name__ == "__main__":
    unittest.main()
