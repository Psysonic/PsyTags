"""More songs at once when the model runs on the graphics card."""
import sys
import threading
import unittest
from unittest import mock

from psytags import moodanalysis as ma


class SongThreadsTest(unittest.TestCase):
    def test_the_processor_keeps_its_limit(self):
        self.assertEqual(ma.song_threads(16), 4)
        self.assertEqual(ma.song_threads(16, on_gpu=False, memory_gb=64), 4)

    def test_on_the_graphics_card_up_to_eight(self):
        self.assertEqual(ma.song_threads(16, on_gpu=True, memory_gb=64), 8)
        self.assertEqual(ma.song_threads(6, on_gpu=True, memory_gb=64), 5)       # one core stays free
        self.assertEqual(ma.song_threads(2, on_gpu=True, memory_gb=64), 2)
        self.assertEqual(ma.song_threads(1, on_gpu=True, memory_gb=64), 1)

    def test_little_memory_keeps_the_number_low(self):
        # the processor must be able to take over all of them: 8 GB is half for the songs, 0.6 GB each
        self.assertEqual(ma.song_threads(16, on_gpu=True, memory_gb=8), 6)
        self.assertEqual(ma.song_threads(16, on_gpu=True, memory_gb=2), 2)

    def test_without_knowing_the_memory_only_the_cores_count(self):
        with mock.patch.object(ma, "_memory_gb", return_value=None):
            self.assertEqual(ma.song_threads(16, on_gpu=True), 8)

    def test_the_memory_is_read_from_the_system(self):
        memory = ma._memory_gb()
        self.assertTrue(memory is None or memory > 0.1)

    @unittest.skipUnless(sys.platform == "win32", "asks Windows")
    def test_windows_tells_its_memory_too(self):
        self.assertGreater(ma._memory_gb() or 0, 0.1)


class WindowTest(unittest.TestCase):
    def test_the_window_asks_for_the_number_that_fits_the_model(self):
        from types import SimpleNamespace as NS

        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication([])
        from psytags.config import Options
        from psytags.ui import mainwindow as mw
        for on_gpu in (True, False):
            win = mock.MagicMock(opts=Options(), _mood_done={})
            win._background.side_effect = lambda _label, call: call()
            seen = {}

            def analyze_files(paths, moods_of, seen=seen, **kw):
                seen.update(kw)
                return ma.AnalysisResult()
            with mock.patch.object(ma, "ensure_models"), mock.patch.object(ma, "Analyzer") as analyzer, \
                    mock.patch.object(ma, "analyze_files", analyze_files), \
                    mock.patch.object(mw, "_StayingProgress") as dialog:
                analyzer.return_value.on_gpu = on_gpu
                dialog.return_value.stop.is_set.return_value = False
                mw.MainWindow.analyze_moods(win, [NS(path="a.mp3")])
            self.assertEqual(seen["workers"], ma.song_threads(on_gpu=on_gpu), on_gpu)


class RunTest(unittest.TestCase):
    def test_that_many_songs_run_at_once(self):
        together = threading.Barrier(6, timeout=5)      # breaks unless six run at once

        def moods_of(path):
            together.wait()
            return ["calm"]
        result = ma.analyze_files([str(i) for i in range(6)], moods_of, workers=6)
        self.assertEqual(len(result.found), 6)

    def test_the_run_is_logged(self):
        with self.assertLogs("psytags.moodanalysis", "INFO") as logs:
            ma.analyze_files(["a", "b"], lambda p: ["calm"], workers=2)
        self.assertIn("Moods: 2 songs in", logs.output[0])
        self.assertIn("2 at once", logs.output[0])


if __name__ == "__main__":
    unittest.main()
