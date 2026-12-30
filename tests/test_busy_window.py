"""The real main window while files are written: other songs stay usable."""
import os
import tempfile
import threading
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import fake_library  # noqa: E402

app = QApplication.instance() or QApplication([])


class WindowWhileWritingTests(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(os.environ, {"HOME": self.home.name, "XDG_CONFIG_HOME": self.home.name})
        self.env.start()
        from psytags.ui.mainwindow import MainWindow
        self.dir = os.path.join(self.home.name, "music")
        for album in ("A", "B"):
            for n in (1, 2):
                fake_library.write_mp3(os.path.join(self.dir, album, f"{n}.mp3"), TITLE=f"{album}{n}", ALBUM=album)
        self.win = MainWindow([])
        self.win.load_paths([self.dir], False)
        end = time.time() + 20
        while len(self.win.model.rows) < 4 and time.time() < end:
            app.processEvents()
            time.sleep(0.01)
        self.a = [t for t in self.win.model.rows if t.get("ALBUM") == ["A"]]
        self.b = [t for t in self.win.model.rows if t.get("ALBUM") == ["B"]]

    def tearDown(self):
        self.win.busy.depth = 0
        self.win.close()
        self.win.deleteLater()
        self.env.stop()
        self.home.cleanup()

    def _select(self, tracks):
        self.win.view.select_tracks(tracks)
        app.processEvents()

    def test_other_songs_stay_usable_the_held_ones_wait(self):
        w = self.win
        with w.busy.region(self.a):
            self._select(self.b)
            self.assertTrue(w.panel.isEnabled())
            self.assertTrue(w.act_save.isEnabled())
            self.assertTrue(w.act_ttf.isEnabled())
            self._select(self.a)
            self.assertFalse(w.panel.isEnabled())
            self.assertFalse(w.act_save.isEnabled())
            self.assertFalse(w.act_ttf.isEnabled())
            for a in (w.act_dir, w.act_refresh, w.act_undo, w.act_auto_all, w.act_moods_all):
                self.assertFalse(a.isEnabled(), a.text())
            row_a = w.model.index(w.model.rows.index(self.a[0]), 1)
            row_b = w.model.index(w.model.rows.index(self.b[0]), 1)
            self.assertFalse(w.model.flags(row_a) & Qt.ItemFlag.ItemIsEditable)
            self.assertEqual(bool(w.model.flags(row_b) & Qt.ItemFlag.ItemIsEditable),
                             bool(w.model.columns[0].field.strip()))
            self.assertEqual(w._write("x", self.a, lambda t: t.set("GENRE", "Funk")), 0)   # refused
        self._select(self.a)
        self.assertTrue(w.panel.isEnabled())
        self.assertTrue(w.act_dir.isEnabled())

    def test_an_album_saved_while_another_is_written(self):
        from psytags.track import Track
        w = self.win
        go = threading.Event()
        real = Track.save

        def slow(track, *a, **k):
            if track in self.a:
                go.wait(5)
            return real(track, *a, **k)
        done = {}

        def meanwhile():
            done["held"] = w.busy.holds_any(self.a)
            done["b"] = w._write("B", self.b, lambda t: t.set("GENRE", "Rock"))
            done["a_still"] = w.busy.holds_any(self.a)
            go.set()
        QTimer.singleShot(50, meanwhile)
        with mock.patch.object(Track, "save", slow):
            n = w._write("A", self.a, lambda t: t.set("GENRE", "Funk"))
        self.assertEqual((n, done), (2, dict(held=True, b=2, a_still=True)))
        self.assertEqual([Track(t.path).load().get("GENRE") for t in self.a + self.b],
                         [["Funk"], ["Funk"], ["Rock"], ["Rock"]])
        self.assertEqual(len(w.undo.undo_ops), 2)            # one step each
        self.assertFalse(w.busy.active)


if __name__ == "__main__":
    unittest.main()
