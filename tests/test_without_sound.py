"""Files without sound: recognized, shown and never written to."""
import os
import tempfile
import unittest
from types import SimpleNamespace as NS
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from mutagen import id3
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from psytags import tags
from psytags.track import Track

app = QApplication.instance() or QApplication([])
FRAME = b"\xff\xfb\x90\x00" + bytes(413)            # one MPEG frame, 128 kbit/s, 44.1 kHz


class WithoutSoundTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name

    def _file(self, name, content=b"", tagged=False, v1=0):
        path = os.path.join(self.folder, name)
        with open(path, "wb") as fh:
            fh.write(content)
        if tagged:
            t = id3.ID3()
            t.add(id3.TIT2(encoding=3, text="Title"))
            t.save(path, v1=v1)
        return path

    def test_empty_and_tags_only(self):
        for path in (self._file("a.mp3"), self._file("a.flac"), self._file("b.mp3", tagged=True),
                     self._file("c.mp3", tagged=True, v1=2)):
            self.assertTrue(tags.without_sound(path), path)

    def test_songs_have_sound(self):
        for path in (self._file("a.mp3", FRAME * 4), self._file("b.mp3", FRAME * 4, tagged=True),
                     self._file("c.mp3", FRAME * 4, tagged=True, v1=2), self._file("d.flac", b"fLaC" + bytes(50))):
            self.assertFalse(tags.without_sound(path), path)

    def test_nothing_is_written(self):
        for path in (self._file("a.mp3"), self._file("b.mp3", tagged=True)):
            with open(path, "rb") as fh:
                before = fh.read()
            t = Track(path).load()
            self.assertEqual(t.error, tags.no_sound_text())
            t.set("TITLE", "New")
            with self.assertRaisesRegex(ValueError, tags.no_sound_text()):
                t.save()
            with open(path, "rb") as fh:
                self.assertEqual(fh.read(), before)

    def test_a_song_is_still_written(self):
        t = Track(self._file("a.mp3", FRAME * 40)).load()
        self.assertEqual(t.error, "")
        t.set("TITLE", "New")
        t.save()
        self.assertEqual(Track(t.path).load().get("TITLE"), ["New"])

    def test_the_list_and_the_status_bar_say_so(self):
        from psytags.ui.mainwindow import MainWindow
        w = MainWindow()
        w._autosave.stop()
        self.addCleanup(w.deleteLater)
        tracks = [Track(self._file("a.mp3")).load(), Track(self._file("b.mp3", FRAME * 40)).load()]
        w._loader = NS(paths=[self.folder])
        with mock.patch.object(w, "message") as message:
            w._load_finished(tracks, False)
        self.assertIn("1", message.call_args_list[0].args[0])
        row = next(i for i, t in enumerate(w.model.rows) if t.error)
        self.assertEqual(w.model.data(w.model.index(row, 1), Qt.ItemDataRole.ToolTipRole), tags.no_sound_text())


if __name__ == "__main__":
    unittest.main()
