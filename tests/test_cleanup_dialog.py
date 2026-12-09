"""Bibliothek aufräumen from the folder to the result, with real files on disk."""
import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from psytags import config
from psytags.websources import albumauto

from fake_library import write_mp3


class _Base(unittest.TestCase):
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
        self.lib = os.path.join(d.name, "lib")
        song = dict(ALBUM="Album", YEAR="1999")
        write_mp3(self._p("Band", "Album", "01 One.mp3"), ARTIST="Band", TITLE="One", TRACK="1", **song)
        write_mp3(self._p("Band", "Album", "02 Two.mp3"), ARTIST="Band", TITLE="Two", TRACK="2", **song)
        write_mp3(self._p("Band feat. Guest", "Album", "03 Three.mp3"), ARTIST="Band feat. Guest", TITLE="Three",
                  TRACK="3", **song)
        open(self._p("Band feat. Guest", "Album", "cover.jpg"), "wb").close()
        write_mp3(self._p("Band", "Other", "01 A.mp3"), ARTIST="Band", ALBUM="Other", TITLE="A", TRACK="1",
                  YEAR="2001")
        write_mp3(self._p("Somewhere", "Other (Deluxe)", "02 B.mp3"), ARTIST="Band", ALBUM="Other (Deluxe)",
                  TITLE="B", TRACK="2", YEAR="2005")

    def _p(self, *parts):
        return os.path.join(self.lib, *parts)


class ScanTests(_Base):
    def test_the_scan_reads_the_tags_and_sorts_matching_before_similar(self):
        from psytags.ui.dialogs.cleanup import scan
        albums, splits = scan(self.lib)
        self.assertEqual(albums, 4)
        self.assertEqual([(s.title, s.same) for s in splits], [("Band - Album", True), ("Band - Other", False)])


class WindowTests(_Base):
    def setUp(self):
        super().setUp()
        from psytags.ui.mainwindow import MainWindow
        self.w = MainWindow()
        self.w._autosave.stop()
        self.addCleanup(self.w.deleteLater)
        from psytags.ui.dialogs.cleanup import CleanupDialog, scan
        self.d = CleanupDialog(self.w, self.lib, self.w)
        self.addCleanup(self.d.deleteLater)
        albums, splits = scan(self.lib)
        self.d.albums = albums
        self.d.show_results(splits)

    def test_the_matching_album_is_ticked_and_the_similar_one_is_not(self):
        self.assertEqual([s.title for s in self.d.checked(self.d.same_tree)], ["Band - Album"])
        self.assertEqual(self.d.checked(self.d.similar_tree), [])
        self.assertEqual(self.d.next_button.text(), "1 Alben zusammenführen")
        self.assertFalse(self.d.load_button.isEnabled())
        self.assertEqual(self.d.load_button.text(), "In die Liste laden")       # no "0 albums"
        self.assertEqual(self.d.same_tree.accessibleName(), "Tags gleich, nur verteilt")

    def test_bringing_together_moves_the_song_and_trashes_the_old_folder(self):
        with mock.patch("PySide6.QtCore.QFile.moveToTrash", side_effect=lambda f: __import__("shutil").rmtree(f) or True):
            self.d.next()
        self.assertTrue(os.path.isfile(self._p("Band", "Album", "03 Three.mp3")))
        self.assertFalse(os.path.exists(self._p("Band feat. Guest")))       # its empty artist folder too
        self.assertEqual(self.d.stack.currentIndex(), 2)
        self.assertTrue(self.w.undo.can_undo())
        self.w.do_undo()
        self.assertTrue(os.path.isfile(self._p("Band feat. Guest", "Album", "03 Three.mp3")))

    def test_the_album_brought_together_is_shown_selected_in_the_list_for_a_check(self):
        self.w.model.set_tracks([])
        with mock.patch("PySide6.QtCore.QFile.moveToTrash", return_value=True):
            self.d.next()
        names = [os.path.basename(t.path) for t in self.w.model.rows]
        self.assertEqual(names, ["01 One.mp3", "02 Two.mp3", "03 Three.mp3"])
        self.assertEqual({t.folder for t in self.w.model.rows}, {self._p("Band", "Album")})
        self.assertEqual(len(self.w.view.selected_tracks()), 3)

    def test_similar_albums_go_into_the_list_as_one_album(self):
        item = self.d.similar_tree.topLevelItem(0)
        item.setCheckState(0, Qt.CheckState.Checked)
        self.d.load_similar()
        groups = albumauto.group_albums(list(self.w.model.rows))
        self.assertEqual(len(groups), 1)
        self.assertEqual(len(groups[0]), 2)
        self.assertFalse(item.flags() & Qt.ItemFlag.ItemIsEnabled)

    def test_the_menu_of_the_app_offers_it(self):
        self.assertIn(self.w.act_cleanup, self.w.app_menu.actions())


if __name__ == "__main__":
    unittest.main()
