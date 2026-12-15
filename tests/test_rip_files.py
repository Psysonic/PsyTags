"""Cue sheets and logs go along into the new album folder when renaming."""
import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from psytags import config, convert, namescheme


class CarryTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = d.name

    def _file(self, *parts):
        p = os.path.join(self.root, *parts)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "wb").close()
        return p

    def _move(self, old_parts, new_parts):
        old, new = os.path.join(self.root, *old_parts), self._file(*new_parts)
        return old, new

    def test_cue_and_log_follow_the_files_and_images_stay(self):
        for name in ("album.cue", "rip.LOG", "cover.jpg"):
            self._file("Old", name)
        moves = [self._move(("Old", "01.flac"), ("New", "01 Song.flac"))]
        done = convert.carry_rip_files(moves)
        self.assertEqual(sorted(os.listdir(os.path.join(self.root, "New"))), ["01 Song.flac", "album.cue", "rip.LOG"])
        self.assertEqual(os.listdir(os.path.join(self.root, "Old")), ["cover.jpg"])
        self.assertEqual(len(done), 2)

    def test_two_discs_with_the_same_cue_name_keep_both(self):
        self._file("CD1", "album.cue")
        self._file("CD2", "album.cue")
        moves = [self._move(("CD1", "01.flac"), ("New", "0101.flac")),
                 self._move(("CD2", "01.flac"), ("New", "0201.flac"))]
        convert.carry_rip_files(moves)
        names = sorted(n for n in os.listdir(os.path.join(self.root, "New")) if n.endswith(".cue"))
        self.assertEqual(names, ["album (2).cue", "album.cue"])

    def test_files_renamed_in_their_folder_leave_the_cue_where_it_is(self):
        cue = self._file("Album", "album.cue")
        moves = [self._move(("Album", "01.flac"), ("Album", "01 Song.flac"))]
        self.assertEqual(convert.carry_rip_files(moves), [])
        self.assertTrue(os.path.exists(cue))

    def test_the_folder_most_files_went_to_gets_them(self):
        self._file("Old", "album.log")
        moves = [self._move(("Old", "01.flac"), ("Album", "01.flac")),
                 self._move(("Old", "02.flac"), ("Album", "02.flac")),
                 self._move(("Old", "03.flac"), ("Other", "03.flac"))]
        convert.carry_rip_files(moves)
        self.assertTrue(os.path.exists(os.path.join(self.root, "Album", "album.log")))


class SettingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        patcher = mock.patch.object(config, "config_dir", lambda: d.name)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_on_for_a_new_installation_and_remembered(self):
        self.assertTrue(namescheme.rip_files_enabled())
        namescheme.set_rip_files(False)
        self.assertFalse(namescheme.rip_files_enabled())

    def test_the_rename_dialog_has_the_box(self):
        from psytags.track import Track
        from psytags.ui.dialogs.rename import RenameDialog
        t = Track(os.path.join(tempfile.gettempdir(), "Album", "01.flac"))
        d = RenameDialog([t])
        self.addCleanup(d.deleteLater)
        self.assertTrue(d.rip_files())
        d.scheme.rip_box.setChecked(False)
        d.scheme.save()
        self.assertFalse(namescheme.rip_files_enabled())

    def test_new_cue_sheets_only_on_request(self):
        from psytags.track import Track
        from psytags.ui.dialogs.rename import RenameDialog
        self.assertFalse(namescheme.new_cue_enabled())
        d = RenameDialog([Track(os.path.join(tempfile.gettempdir(), "Album", "01.flac"))])
        self.addCleanup(d.deleteLater)
        self.assertFalse(d.new_cue())
        d.scheme.cue_box.setChecked(True)
        d.scheme.save()
        self.assertTrue(namescheme.new_cue_enabled())


class RenameRunTests(unittest.TestCase):
    """The whole renaming: the cue sheet arrives in the new folder before the old one goes."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = os.path.join(d.name, "a", "b")
        os.makedirs(os.path.join(d.name, "cfg", "data"))
        patcher = mock.patch.object(config, "config_dir", lambda: os.path.join(d.name, "cfg"))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_cue_moves_and_the_old_folder_goes(self):
        import shutil
        from PySide6.QtCore import QFile
        from psytags.track import Track
        from psytags.ui.mainwindow import MainWindow
        old = os.path.join(self.root, "Old")
        os.makedirs(old)
        for name in ("01.flac", "album.cue", "cover.jpg"):
            open(os.path.join(old, name), "wb").close()
        w = MainWindow()
        w._autosave.stop()
        self.addCleanup(w.deleteLater)
        t = Track(os.path.join(old, "01.flac"))
        new = os.path.join(self.root, "New", "01 Song.flac")
        gone = lambda p: (shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)) or True  # noqa: E731
        with mock.patch.object(QFile, "moveToTrash", side_effect=gone):
            w._rename([(t, new)], "rename", remove_old_albums=True, rip_files=True)
        self.assertEqual(sorted(os.listdir(os.path.dirname(new))), ["01 Song.flac", "album.cue"])
        self.assertFalse(os.path.exists(old))

    def test_disc_folders_named_1_and_2_go_with_their_album(self):
        import shutil
        from PySide6.QtCore import QFile
        from psytags.track import Track
        from psytags.ui.mainwindow import MainWindow
        tracks = []
        for disc in ("1", "2"):
            folder = os.path.join(self.root, "Old", disc)
            os.makedirs(folder)
            for name in ("01.flac", "cover.jpg"):
                open(os.path.join(folder, name), "wb").close()
            t = Track(os.path.join(folder, "01.flac"))
            for k, v in (("ALBUM", "New"), ("DISCNUMBER", disc), ("TRACK", "1")):
                t.set(k, v)
            tracks.append(t)
        w = MainWindow()
        w._autosave.stop()
        self.addCleanup(w.deleteLater)
        pairs = namescheme.plan(tracks, ["album", namescheme.FOLDER, "disc", "track"], None)
        gone = lambda p: (shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)) or True  # noqa: E731
        with mock.patch.object(QFile, "moveToTrash", side_effect=gone):
            w._rename(pairs, "rename", remove_old_albums=True)
        self.assertEqual(os.listdir(self.root), ["New"])
        self.assertEqual(len(os.listdir(os.path.join(self.root, "New"))), 2)

    def test_empty_old_folders_go_without_a_recycle_bin(self):
        from PySide6.QtCore import QFile
        from psytags.track import Track
        from psytags.ui.mainwindow import MainWindow
        old = os.path.join(self.root, "Band", "Album")
        os.makedirs(old)
        open(os.path.join(old, "01.flac"), "wb").close()
        w = MainWindow()
        w._autosave.stop()
        self.addCleanup(w.deleteLater)
        w.current_dir = self.root
        t = Track(os.path.join(old, "01.flac"))
        new = os.path.join(self.root, "Sorted", "Album", "01 Song.flac")
        with mock.patch.object(QFile, "moveToTrash", return_value=False) as trash, \
                mock.patch("psytags.ui.mainwindow.QMessageBox.warning") as warning:
            w._rename([(t, new)], "rename", remove_old_albums=True)
        self.assertTrue(os.path.isfile(new))
        self.assertFalse(os.path.exists(os.path.join(self.root, "Band")))
        trash.assert_not_called()
        warning.assert_not_called()


if __name__ == "__main__":
    unittest.main()
