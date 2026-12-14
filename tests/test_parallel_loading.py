"""Reading a folder in threads on a slow drive, one by one on a fast one."""
import os
import tempfile
import time
import unittest
from unittest import mock

from PySide6.QtWidgets import QApplication

from psytags import tags
from psytags.ui import mainwindow

from fake_library import write_mp3

app = QApplication.instance() or QApplication([])


class LoaderTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        for i in range(40):
            write_mp3(os.path.join(self.dir.name, "Album", f"{i:02d}.mp3"), TITLE=f"Song {i}")

    def tearDown(self):
        self.dir.cleanup()

    def _load(self, delay=0.0, slow_file=mainwindow.SLOW_FILE):
        real = tags.read

        def read(path):
            time.sleep(delay)
            return real(path)
        loader, got = mainwindow.Loader([self.dir.name], True, False), []
        loader.finished.connect(lambda tracks, add: got.extend(tracks))
        with mock.patch.object(tags, "read", read), mock.patch.object(mainwindow, "SLOW_FILE", slow_file):
            start = time.monotonic()
            loader.run()
        return got, time.monotonic() - start

    def test_the_order_and_tags_stay_on_a_slow_drive(self):
        got, took = self._load(delay=0.05)
        self.assertEqual([t.filename for t in got], [f"{i:02d}.mp3" for i in range(40)])
        self.assertEqual([t.get("TITLE") for t in got], [[f"Song {i}"] for i in range(40)])
        self.assertLess(took, 40 * 0.05 * 0.75)         # one by one: 2 s; in threads about 1 s

    def test_a_fast_drive_is_read_one_by_one(self):
        with mock.patch.object(mainwindow, "ThreadPoolExecutor") as pool:
            got, _took = self._load(slow_file=10.0)
        pool.assert_not_called()
        self.assertEqual(len(got), 40)

    def test_aborting_stops_reading(self):
        loader, got = mainwindow.Loader([self.dir.name], True, False), []
        loader.finished.connect(lambda tracks, add: got.extend(tracks))
        loader.abort = True
        loader.run()
        self.assertEqual(got, [])


if __name__ == "__main__":
    unittest.main()
