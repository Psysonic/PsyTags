"""File work beside the window: it keeps answering, can be stopped and names a drive that hangs."""
import os
import threading
import time
import unittest
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtGui import QAction  # noqa: E402
from PySide6.QtWidgets import QAbstractItemView, QApplication, QLineEdit, QMainWindow, QProgressBar, QTableView  # noqa: E402,F401

from psytags.ui import busy  # noqa: E402

app = QApplication.instance() or QApplication([])


class _Window:
    def __init__(self):
        self.win = QMainWindow()
        self.act = QAction("Write", self.win)
        self.win.addAction(self.act)
        self.off = QAction("Off", self.win)
        self.off.setEnabled(False)
        self.win.addAction(self.off)
        self.panel = QLineEdit()
        self.view = QTableView()
        self.view.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked)
        self.view.setAcceptDrops(True)
        self.messages = []
        self.changes = 0
        self.busy = busy.Busy(self.win, QProgressBar(), self.messages.append, view=self.view,
                              on_change=self._changed)

    def _changed(self):
        self.changes += 1


class EachTests(unittest.TestCase):
    def test_results_come_back_in_order_with_their_errors(self):
        w = _Window()

        def fn(n):
            if n == 2:
                raise OSError("no")
            return n
        result = w.busy.each("Work", [1, 2, 3], fn, workers=3)
        self.assertEqual([item for item, _e in result], [1, 2, 3])
        self.assertIsNone(result[0][1])
        self.assertIsInstance(result[1][1], OSError)
        self.assertIsNone(result[2][1])

    def test_several_files_at_once(self):
        w = _Window()
        together = threading.Barrier(4, timeout=5)      # breaks unless four run at the same time
        result = w.busy.each("Work", range(4), lambda _n: together.wait(), workers=4)
        self.assertTrue(all(e is None for _i, e in result))

    def test_the_window_answers_while_the_files_are_worked_on(self):
        w = _Window()
        seen = []
        answered = threading.Event()

        def tick():
            seen.append(1)
            if len(seen) > 3:
                answered.set()
        timer = QTimer()
        timer.setInterval(10)
        timer.timeout.connect(tick)
        timer.start()
        w.busy.each("Work", [1], lambda _n: answered.wait(10))      # however slow the computer is
        timer.stop()
        self.assertTrue(answered.is_set())

    def test_only_the_songs_being_written_are_held(self):
        w = _Window()
        a, b = SimpleNamespace(), SimpleNamespace()
        during = {}

        def fn(_n):
            during.update(a=w.busy.holds(a), b=w.busy.holds(b), active=w.busy.active, drops=w.view.acceptDrops(),
                          act=w.act.isEnabled(), panel=w.panel.isEnabled())
        w.busy.each("Work", [1], fn, tracks=[a])
        self.assertEqual(during, dict(a=True, b=False, active=True, drops=False, act=True, panel=True))
        self.assertFalse(w.busy.holds(a))
        self.assertFalse(w.busy.active)
        self.assertTrue(w.view.acceptDrops())
        self.assertEqual(w.changes, 2)                      # held and given back: the window looks again

    def test_a_run_inside_a_run(self):
        """A second album saved by hand while the first one is written: both held, then both free."""
        w = _Window()
        a, b = SimpleNamespace(), SimpleNamespace()
        seen = []

        def inner(_n):
            seen.append((w.busy.holds(a), w.busy.holds(b), w.busy.depth))

        QTimer.singleShot(0, lambda: w.busy.each("Inner", [1], inner, tracks=[b]))
        w.busy.each("Outer", [1], lambda _n: time.sleep(0.2), tracks=[a])
        self.assertEqual(seen, [(True, True, 2)])
        self.assertFalse(w.busy.holds_any([a, b]))
        self.assertFalse(w.busy.active)

    def test_the_same_song_in_two_runs_stays_held_until_both_end(self):
        w = _Window()
        a = SimpleNamespace()
        with w.busy.region([a]):
            w.busy.each("Inner", [1], lambda _n: None, tracks=[a])
            self.assertTrue(w.busy.holds(a))
        self.assertFalse(w.busy.holds(a))

    def test_stopping_does_not_wait_for_a_hanging_drive(self):
        w = _Window()
        hang = threading.Event()
        QTimer.singleShot(200, w.busy.button.click)
        t0 = time.monotonic()
        result = w.busy.each("Work", [1, 2, 3], lambda n: hang.wait(10) if n == 1 else None, workers=1)
        self.assertLess(time.monotonic() - t0, 3)
        self.assertIsInstance(result[0][1], busy.NoAnswer)
        self.assertIsInstance(result[1][1], busy.Stopped)
        self.assertIsInstance(result[2][1], busy.Stopped)
        hang.set()

    def test_the_window_names_the_file_it_waits_for(self):
        w = _Window()
        with mock.patch.object(busy, "STALL_S", 0.1):
            w.busy.each("Work", ["/music/a.mp3"], lambda _p: time.sleep(0.5))
        self.assertTrue(any("a.mp3" in m and m != "Work" for m in w.messages if "Laufwerk" in m), w.messages)

    def test_call_hands_back_value_and_error(self):
        w = _Window()
        self.assertEqual(w.busy.call("Work", lambda: 7), 7)
        with self.assertRaises(ValueError):
            w.busy.call("Work", lambda: int("x"))

    def test_the_stop_button_shows_only_for_runs_that_may_stop(self):
        w = _Window()
        seen = []
        w.busy.each("Work", [1], lambda _n: seen.append(w.busy.button.isHidden()))
        w.busy.call("Undo", lambda: seen.append(w.busy.button.isHidden()))
        self.assertEqual(seen, [False, True])
        self.assertTrue(w.busy.button.isHidden())

    def test_nothing_to_do_holds_nothing(self):
        w = _Window()
        self.assertEqual(w.busy.each("Work", [], lambda _n: None), [])
        self.assertEqual(w.changes, 0)


class WriteTests(unittest.TestCase):
    """The main window writes through it: saves beside the window, failures reverted."""

    def _track(self, name, fail=None):
        t = SimpleNamespace(path=f"/m/{name}", filename=name, data=SimpleNamespace(fields={}, covers=[]),
                            _saved=SimpleNamespace(fields={}, covers=[]), modified=True,
                            saved=threading.Event(), reverted=False, thread=None)

        def save(*_a):
            t.thread = threading.current_thread()
            if fail:
                raise fail
            t.saved.set()
        t.save = save
        t.revert = lambda: setattr(t, "reverted", True)
        return t

    def test_tags_are_saved_off_the_window_thread_and_failures_reverted(self):
        from psytags.ui.mainwindow import MainWindow
        w = _Window()
        win = mock.MagicMock(_group_rec=None, _group_errors=[], busy=w.busy, _held=lambda _t: False)
        good, bad = self._track("a.mp3"), self._track("b.mp3", PermissionError("denied"))
        with mock.patch("psytags.ui.mainwindow.QMessageBox") as box, \
                self.assertLogs("psytags.ui.mainwindow", "ERROR"):
            written = MainWindow._write(win, "Tags", [good, bad], lambda t: None)
        self.assertEqual(written, 1)
        self.assertTrue(good.saved.is_set())
        self.assertIsNot(good.thread, threading.main_thread())
        self.assertTrue(bad.reverted)
        self.assertFalse(good.reverted)
        self.assertIn("b.mp3", box.warning.call_args.args[2])

    def test_stopped_files_are_counted_not_shown_as_errors(self):
        from psytags.ui.mainwindow import MainWindow
        w = _Window()
        win = mock.MagicMock(_group_rec=None, _group_errors=[], busy=w.busy, _held=lambda _t: False)
        first = self._track("1.mp3")
        rest = [self._track(f"{n}.mp3") for n in range(2, 6)]

        def slow(*_a):
            time.sleep(0.3)
        first.save = slow
        QTimer.singleShot(100, w.busy.button.click)
        with mock.patch("psytags.ui.mainwindow.SAVE_WORKERS", 1), \
                mock.patch("psytags.ui.mainwindow.QMessageBox") as box:
            MainWindow._write(win, "Tags", [first, *rest], lambda t: None)
        self.assertTrue(all(t.reverted for t in rest))
        self.assertFalse(any(t.saved.is_set() for t in rest))
        box.warning.assert_not_called()                         # the file being written was finished
        self.assertIn("4", win.message.call_args.args[0])

    def test_a_file_the_drive_never_answers_is_left_alone(self):
        from psytags.ui.mainwindow import MainWindow
        w = _Window()
        win = mock.MagicMock(_group_rec=None, _group_errors=[], busy=w.busy, _held=lambda _t: False)
        hang = threading.Event()
        stuck = self._track("stuck.mp3")
        stuck.save = lambda *_a: hang.wait(10)
        QTimer.singleShot(200, w.busy.button.click)
        with mock.patch("psytags.ui.mainwindow.QMessageBox") as box:
            MainWindow._write(win, "Tags", [stuck], lambda t: None)
        self.assertFalse(stuck.reverted)                    # it may still be written
        self.assertIn("stuck.mp3", box.warning.call_args.args[2])
        hang.set()


if __name__ == "__main__":
    unittest.main()
