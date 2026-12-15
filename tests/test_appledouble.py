"""macOS writes "._name" beside every file on NFS and SMB shares; it is metadata, not a song."""
import os
import tempfile
import unittest

from PySide6.QtWidgets import QApplication

from psytags import convert, tags

app = QApplication.instance() or QApplication([])


class AppleDoubleTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.root = self.dir.name

    def tearDown(self):
        self.dir.cleanup()

    def _file(self, *parts):
        path = os.path.join(self.root, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, "wb").close()
        return path

    def test_names(self):
        self.assertTrue(tags.is_audio_name("/a/01 Song.FLAC"))
        self.assertTrue(tags.is_audio_name(".hidden.mp3"))
        self.assertFalse(tags.is_audio_name("/a/._01 Song.flac"))
        self.assertFalse(tags.is_audio_name("cover.jpg"))

    def test_the_list_leaves_them_out(self):
        from psytags.ui import mainwindow
        self._file("Album", "01.mp3")
        self._file("Album", "._01.mp3")
        loader, got = mainwindow.Loader([self.root], True, False), []
        loader.finished.connect(lambda tracks, add: got.extend(tracks))
        loader.run()
        self.assertEqual([t.filename for t in got], ["01.mp3"])

    def test_an_old_album_folder_with_them_counts_as_emptied(self):
        old = self._file("Band", "Old", "01.flac")
        self._file("Band", "Old", "._01.flac")
        new = os.path.join(self.root, "Band", "New", "01.flac")
        os.makedirs(os.path.dirname(new))
        os.rename(old, new)
        self.assertEqual(convert.emptied_album_folders([(old, new)]), [os.path.join(self.root, "Band", "Old")])


if __name__ == "__main__":
    unittest.main()
