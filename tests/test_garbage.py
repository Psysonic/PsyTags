"""Closed windows are cleaned up on the window's thread, never on one that writes files."""
import gc
import os
import threading
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QMainWindow, QProgressBar  # noqa: E402

from psytags.ui import busy  # noqa: E402

app = QApplication.instance() or QApplication([])


class _Left:
    """Garbage only the cyclic collection finds; notes the thread it goes away on."""

    def __init__(self, threads):
        self.me = self
        self.threads = threads

    def __del__(self):
        self.threads.append(threading.current_thread())


class GarbageTests(unittest.TestCase):
    def setUp(self):
        self.win = QMainWindow()
        self.busy = busy.Busy(self.win, QProgressBar(), lambda _text: None)

    def test_a_thread_that_works_on_files_never_collects(self):
        threads = []

        def work(_n):
            for _ in range(3000):
                _Left(threads)
        self.busy.each("Work", range(4), work, workers=4)
        self.assertEqual({t for t in threads if t is not threading.main_thread()}, set())

    def test_the_window_still_collects(self):
        threads = []
        for _ in range(3000):
            _Left(threads)
        end = time.monotonic() + 5
        while not threads and time.monotonic() < end:
            app.processEvents()
            time.sleep(0.01)
        self.assertEqual(set(threads), {threading.main_thread()})
        self.assertFalse(gc.isenabled())


if __name__ == "__main__":
    unittest.main()
