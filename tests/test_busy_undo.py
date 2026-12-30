"""Undo, stopping and grouped steps while the window stays usable beside the file work."""
import os
import tempfile
import threading
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import fake_library  # noqa: E402
from psytags import convert  # noqa: E402
from psytags.track import Track  # noqa: E402
from psytags.ui import busy  # noqa: E402

app = QApplication.instance() or QApplication([])


def spin(until, seconds=5.0):
    end = time.monotonic() + seconds
    while not until() and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)
    return until()


class BusyUndoTests(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        env = mock.patch.dict(os.environ, {"HOME": home.name, "XDG_CONFIG_HOME": home.name})
        env.start()
        self.addCleanup(env.stop)
        box = mock.patch("psytags.ui.mainwindow.QMessageBox")
        self.box = box.start()
        self.addCleanup(box.stop)
        from psytags.ui.mainwindow import MainWindow
        self.dir = os.path.join(home.name, "music")
        for album in ("A", "B"):
            for n in (1, 2):
                fake_library.write_mp3(os.path.join(self.dir, album, f"{n}.mp3"), TITLE=f"{album}{n}", ALBUM=album)
        self.win = MainWindow([])
        self.win._autosave.stop()
        self.addCleanup(self.win.deleteLater)
        self.win.load_paths([self.dir], False)
        self.assertTrue(spin(lambda: len(self.win.model.rows) == 4, 20))
        self.a = [t for t in self.win.model.rows if t.get("ALBUM") == ["A"]]
        self.b = [t for t in self.win.model.rows if t.get("ALBUM") == ["B"]]

    def _genre(self, label, tracks, value):
        return self.win._write(label, tracks, lambda t: t.set("GENRE", value))

    def _on_disk(self, tracks):
        return [Track(t.path).load().get("GENRE") for t in tracks]

    def _waiting_save(self, gate):
        """Album A is saved only once ``gate`` opens."""
        real = Track.save

        def save(track, *a, **k):
            if track in self.a:
                gate.wait(10)
            return real(track, *a, **k)
        return mock.patch.object(Track, "save", save)

    def test_a_save_during_an_undo_keeps_both_steps_apart(self):
        w, gate, seen = self.win, threading.Event(), {}
        self._genre("step A", self.a, "Funk")

        def meanwhile():
            seen["held"] = w.busy.holds_any(self.a)
            seen["again"] = self._genre("again", self.a, "Pop")      # the songs being undone wait
            self._genre("step B", self.b, "Rock")
            gate.set()
        QTimer.singleShot(50, meanwhile)
        with self._waiting_save(gate):
            w.do_undo()
        self.assertEqual(seen, {"held": True, "again": 0})
        self.assertEqual([op.label for op in w.undo.undo_ops], ["step B"])
        self.assertEqual([op.label for op in w.undo.redo_ops], ["step A"])
        w.do_undo()
        self.assertEqual(self._on_disk(self.a + self.b), [[], [], [], []])

    def test_words_typed_for_another_song_survive_an_undo(self):
        w, gate = self.win, threading.Event()
        self._genre("step A", self.a, "Funk")
        w.view.select_tracks(self.b)

        with self._waiting_save(gate), mock.patch.object(w.panel, "load") as load:
            QTimer.singleShot(50, gate.set)
            w.do_undo()
        load.assert_not_called()

    def test_stop_lets_the_files_being_written_finish(self):
        w, gate = self.win, threading.Event()
        QTimer.singleShot(50, w.busy.button.click)
        QTimer.singleShot(250, gate.set)
        with self._waiting_save(gate):
            self._genre("step A", self.a, "Funk")
        self.box.warning.assert_not_called()                # the drive did answer
        self.assertEqual(self._on_disk(self.a), [["Funk"], ["Funk"]])
        w.do_undo()
        self.assertEqual(self._on_disk(self.a), [[], []])

    def test_a_file_given_up_on_stays_held_and_can_be_undone_once_it_is_written(self):
        w, gate = self.win, threading.Event()
        QTimer.singleShot(50, w.busy.button.click)
        with self._waiting_save(gate), mock.patch.object(busy, "GRACE_S", 0.1):
            self._genre("step A", self.a, "Funk")
            self.assertFalse(w.busy.active)
            self.assertTrue(w.busy.holds_any(self.a))
            self.assertEqual(self._genre("again", self.a, "Pop"), 0)
            self.assertEqual(w.undo.undo_ops, [])
            gate.set()
            self.assertTrue(spin(lambda: not w.busy.holds_any(self.a)))
        self.assertEqual(self._on_disk(self.a), [["Funk"], ["Funk"]])
        while w.undo.can_undo():
            w.do_undo()
        self.assertEqual(self._on_disk(self.a), [[], []])

    def test_stopping_one_run_leaves_a_later_one_alone(self):
        w, gate, seen = self.win, threading.Event(), {}

        def meanwhile():
            w.busy.button.click()
            seen["b"] = self._genre("step B", self.b, "Rock")
            gate.set()
        QTimer.singleShot(50, meanwhile)
        with self._waiting_save(gate):
            self._genre("step A", self.a, "Funk")
        self.assertEqual(seen["b"], 2)
        self.assertEqual(self._on_disk(self.b), [["Rock"], ["Rock"]])

    def test_a_group_inside_a_group(self):
        w = self.win
        with w._undo_group("outer"):
            self._genre("x", self.a, "Funk")
            with w.busy.region():
                with w._undo_group("inner"):
                    self._genre("y", self.b, "Rock")
            w._write("z", self.a, lambda t: t.set("COMMENT", "Text"))
        self.assertEqual([(op.label, len(op.changes)) for op in w.undo.undo_ops], [("inner", 2), ("outer", 2)])
        w.do_undo()
        self.assertEqual([Track(t.path).load().get("COMMENT") for t in self.a], [[], []])
        self.assertEqual(self._on_disk(self.a + self.b), [[], [], ["Rock"], ["Rock"]])

    def test_the_errors_of_a_group_stay_its_own(self):
        w = self.win
        with mock.patch.object(Track, "save", side_effect=OSError("no")):
            with w._undo_group("outer"):
                self._genre("x", self.a, "Funk")
                with w.busy.region(), w._undo_group("inner"):
                    pass
                self.assertEqual(w._group_errors, [])
        self.assertEqual(len(w._group_errors), 2)

    def test_a_rename_given_up_on_leaves_the_old_folder_alone(self):
        w, gate = self.win, threading.Event()
        real = convert.rename

        def rename(track, new):
            gate.wait(10)
            return real(track, new)
        pairs = [(t, os.path.join(self.dir, "New", t.filename)) for t in self.a]
        QTimer.singleShot(50, w.busy.button.click)
        with mock.patch.object(convert, "rename", rename), mock.patch.object(busy, "GRACE_S", 0.1), \
                mock.patch.object(w, "_trash_old_albums") as trash:
            w._rename(pairs, "Rename", remove_old_albums=True)
            trash.assert_not_called()
            gate.set()
            self.assertTrue(spin(lambda: not w.busy.holds_any(self.a)))
        self.assertEqual(len(w.undo.undo_ops), 1)
        w.do_undo()
        self.assertEqual(sorted(os.listdir(os.path.join(self.dir, "A"))), ["1.mp3", "2.mp3"])

    def test_without_a_stop_button_nobody_is_told_to_stop(self):
        seen = []
        with mock.patch.object(busy, "STALL_S", 0.05), mock.patch.object(self.win.busy, "message", seen.append):
            self.win.busy.call("Undo", lambda: time.sleep(0.3))
        told = [m for m in seen if "antwortet nicht" in m]
        self.assertTrue(told)
        self.assertFalse([m for m in told if "abbrechen" in m])

    def _type(self, field, text):
        edit = self.win.panel.combos[field].lineEdit()
        edit.setText(text)
        edit.textEdited.emit(text)

    def _albums(self, tracks):
        return [Track(t.path).load().get("ALBUM") for t in tracks]

    def test_another_album_can_be_edited_while_the_first_one_is_saved(self):
        w, gate, seen = self.win, threading.Event(), {}
        w.view.select_tracks(self.a)
        self._type("ALBUM", "A new")

        def meanwhile():
            w.view.select_tracks(self.b)
            seen["selected"] = w.view.selected_tracks()
            self._type("ALBUM", "B new")
            w.save_by_user()
            self._type("GENRE", "Rock")                     # typed, not saved yet
            gate.set()
        QTimer.singleShot(50, meanwhile)
        with self._waiting_save(gate):
            w.save_by_user()
        self.box.question.assert_not_called()
        self.assertEqual(seen["selected"], self.b)
        self.assertEqual(self._albums(self.a + self.b), [["A new"]] * 2 + [["B new"]] * 2)
        self.assertEqual(w.panel.pending(), {"GENRE": "Rock"})
        self.assertEqual(w.panel.tracks, self.b)

    def test_going_on_while_the_selection_change_saves(self):
        """The click on another song saves the typed words; a further click must not save them again,
        and the panel ends up with the songs selected last."""
        w, gate, seen = self.win, threading.Event(), {}
        w.view.select_tracks(self.a)
        self._type("ALBUM", "A new")

        def meanwhile():
            seen["panel"] = w.panel.isEnabled()             # still shows album A
            w.view.select_tracks(self.b[1:])
            self._type("ALBUM", "B new")
            gate.set()
        QTimer.singleShot(50, meanwhile)
        with self._waiting_save(gate):
            w.view.select_tracks(self.b[:1])
        self.box.question.assert_not_called()
        self.assertEqual(seen, {"panel": False})
        self.assertEqual(self._albums(self.a), [["A new"]] * 2)
        self.assertEqual(w.panel.tracks, self.b[1:])
        self.assertEqual(w.panel.pending(), {"ALBUM": "B new"})

    def test_words_that_could_not_be_saved_stay_in_the_panel(self):
        w = self.win
        w.view.select_tracks(self.a)
        self._type("ALBUM", "A new")
        with mock.patch.object(Track, "save", side_effect=OSError("no")):
            w.save_by_user()
        self.assertEqual(w.panel.pending(), {"ALBUM": "A new"})

    def test_a_stopped_save_is_not_reported_as_saved(self):
        w, gate = self.win, threading.Event()
        w.view.select_tracks(self.a)
        self._type("ALBUM", "A new")
        QTimer.singleShot(50, w.busy.button.click)
        QTimer.singleShot(250, gate.set)
        with self._waiting_save(gate), mock.patch("psytags.ui.mainwindow.SAVE_WORKERS", 1), \
                mock.patch.object(w, "message", wraps=w.message) as message:
            w.save_by_user()
        self.assertEqual(self._albums(self.a), [["A new"], ["A"]])
        self.assertIn("Abgebrochen", [c.args[0] for c in message.call_args_list if c.args[0]][-1])
        self.assertEqual(w.panel.pending(), {"ALBUM": "A new"})


if __name__ == "__main__":
    unittest.main()
