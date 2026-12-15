"""Leftovers after renaming on drives without a recycle bin."""
import os
import tempfile
import unittest
from unittest import mock

from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])


class TrashTest(unittest.TestCase):
    def setUp(self):
        from psytags import trash
        self.trash = trash
        self.dir = tempfile.TemporaryDirectory()
        self.root = self.dir.name
        trash.used_fallback.clear()

    def tearDown(self):
        self.dir.cleanup()

    def _file(self, *parts):
        path = os.path.join(self.root, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, "w").close()
        return path

    def _no_bin(self):
        from PySide6.QtCore import QFile
        return mock.patch.multiple(self.trash, _mount_point=lambda p: self.root), \
            mock.patch.object(QFile, "moveToTrash", return_value=False)

    def test_a_folder_with_only_system_files_counts_as_empty(self):
        from psytags import convert
        self._file("lib", "old", ".DS_Store")
        self._file("lib", "old", "._cover.jpg")
        folder = os.path.join(self.root, "lib", "old")
        self.assertEqual(convert.remove_empty_folders([folder]), [folder])
        self.assertFalse(os.path.exists(folder))

    def test_a_folder_with_a_cover_stays(self):
        from psytags import convert
        self._file("lib", "old", ".DS_Store")
        self._file("lib", "old", "cover.jpg")
        self.assertEqual(convert.remove_empty_folders([os.path.join(self.root, "lib", "old")]), [])
        self.assertTrue(os.path.exists(os.path.join(self.root, "lib", "old", ".DS_Store")))

    def test_without_a_bin_leftovers_move_to_the_fallback_folder(self):
        cover = self._file("lib", "A", "cover.jpg")
        mounts, qfile = self._no_bin()
        with mounts, qfile:
            self.assertTrue(self.trash.discard(cover))
        self.assertFalse(os.path.exists(cover))
        moved = os.path.join(self.trash.used_fallback[0], "lib", "A", "cover.jpg")
        self.assertTrue(os.path.isfile(moved))
        self.assertTrue(moved.startswith(os.path.join(self.root, self.trash.FALLBACK)))

    def test_a_name_already_in_the_fallback_is_kept(self):
        first, second = self._file("lib", "A", "cover.jpg"), None
        mounts, qfile = self._no_bin()
        with mounts, qfile:
            self.trash.discard(first)
            second = self._file("lib", "A", "cover.jpg")
            self.trash.discard(second)
        folder = os.path.join(self.trash.used_fallback[0], "lib", "A")
        self.assertEqual(sorted(os.listdir(folder)), ["cover (2).jpg", "cover.jpg"])

    def test_system_files_are_deleted_not_kept(self):
        junk = self._file("lib", "A", ".DS_Store")
        mounts, qfile = self._no_bin()
        with mounts, qfile as bin_call:
            self.assertTrue(self.trash.discard(junk))
        bin_call.assert_not_called()
        self.assertEqual(self.trash.used_fallback, [])

    def test_a_folder_that_cannot_be_listed_goes_to_the_bin(self):
        from PySide6.QtCore import QFile
        self._file("lib", "A", ".DS_Store")
        scan = self._file("lib", "A", "Scans", "front.jpg")
        real = os.scandir

        def refused(path="."):
            if str(path).endswith("Scans"):
                raise OSError("the share does not answer")
            return real(path)
        with mock.patch.object(os, "scandir", refused), \
                mock.patch.object(QFile, "moveToTrash", return_value=True) as bin_call:
            self.assertTrue(self.trash.discard(os.path.join(self.root, "lib", "A")))
        bin_call.assert_called_once()
        self.assertTrue(os.path.exists(scan))           # never deleted for good

    def test_system_files_in_subfolders_go_with_their_folders(self):
        self._file("lib", "A", "Scans", ".DS_Store")
        self.assertTrue(self.trash.discard(os.path.join(self.root, "lib", "A")))
        self.assertFalse(os.path.exists(os.path.join(self.root, "lib", "A")))

    def test_a_folder_marked_by_windows_stays(self):
        from psytags import convert
        self._file("user", "Music", "desktop.ini")
        album = os.path.join(self.root, "user", "Music", "Album")
        os.makedirs(album)
        self.assertEqual(convert.remove_empty_folders([album], os.path.join(self.root, "user")), [album])

    def test_the_system_disk_gets_no_fallback_folder(self):
        cover = self._file("lib", "A", "cover.jpg")
        with mock.patch.object(self.trash, "_mount_point", return_value=self.trash._system_root()):
            self.assertFalse(self.trash._to_fallback(cover))
        self.assertTrue(os.path.exists(cover))

    def test_the_loader_skips_the_fallback_folder(self):
        from psytags.ui import mainwindow
        self._file("lib", "a.mp3")
        self._file(self.trash.FALLBACK, "x", "b.mp3")
        loader, got = mainwindow.Loader([self.root], True, False), []
        loader.finished.connect(lambda tracks, add: got.extend(tracks))
        loader.run()
        self.assertEqual([t.filename for t in got], ["a.mp3"])


if __name__ == "__main__":
    unittest.main()
