"""The automatic run with AcoustID: when it listens, what it writes, what the summary shows."""
import os
import unittest
from contextlib import nullcontext
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from psytags.config import Options
from psytags.ui.mainwindow import MainWindow
from psytags.websources import acoustid, albumauto, musicbrainz, soundmatch
from psytags.websources.acoustid import Heard, Recording
from psytags.websources.albumauto import AutoResult


def _window():
    win = mock.MagicMock()
    win.opts = Options()
    win._group_errors = []
    win._auto_done = {}
    win._background.side_effect = lambda label, call: call()
    win._undo_group.return_value = nullcontext()
    win._sound_one.side_effect = lambda *a: MainWindow._sound_one(win, *a)
    win._write_single_songs.side_effect = lambda *a: MainWindow._write_single_songs(win, *a)
    return win


def _tracks(n=2):
    tracks = []
    for i in range(n):
        store = {}
        t = SimpleNamespace(filename=f"Track0{i + 1}.flac", path=f"/home/user/Music/Track0{i + 1}.flac",
                            folder="/home/user/Music/New folder",
                            get=lambda name, s=store: s.get(name, []), store=store,
                            data=SimpleNamespace(info=SimpleNamespace(length=200)))
        t.set = lambda name, value, s=store: s.__setitem__(name, [value])
        tracks.append(t)
    return tracks


def _match(n):
    album = SimpleNamespace(value=lambda name, i: "", partial=False)
    return SimpleNamespace(release=SimpleNamespace(key=album), leftover_keys=[], mapping={i: i for i in range(n)})


class SoundFallbackTests(unittest.TestCase):
    def test_the_automatic_run_never_listens(self):
        win, tracks = _window(), _tracks()
        win._tag_fallback.return_value = []
        with mock.patch.object(albumauto, "find_with_fallback", return_value=(None, AutoResult(None, "Kein Album-Tag"))):
            entry = MainWindow._auto_one(win, SimpleNamespace(name="MusicBrainz"), tracks)
        self.assertFalse(entry.ok)
        self.assertEqual(entry.detail, "Kein Album-Tag")
        win._sound_one.assert_not_called()

    def test_tags_automatic_on_one_album_opens_the_results_instead_of_listening(self):
        win, tracks = _window(), _tracks()
        for t in tracks:
            t.set("ALBUM", "Album")
        win.view.selected_tracks.return_value = tracks
        win._fill_gaps.return_value = None
        src = SimpleNamespace(name="MusicBrainz")
        with mock.patch("psytags.ui.mainwindow.tagorder.sources", return_value=(src, [])), \
                mock.patch.object(albumauto, "group_albums", return_value=[tracks]), \
                mock.patch.object(albumauto, "find_with_fallback", return_value=(None, AutoResult(None, "Kein Treffer"))):
            MainWindow.auto_musicbrainz(win)
        win._sound_one.assert_not_called()
        win.run_source.assert_called_once()

    def test_a_heard_album_is_tagged_from_musicbrainz_and_marked(self):
        win, tracks = _window(), _tracks()
        win._import_match.return_value = ("", "")
        heard = [Heard(0.9, [Recording("r1", "One")]), Heard(0.9, [Recording("r2", "Two")])]
        with mock.patch.object(acoustid, "hear", return_value=heard), \
                mock.patch.object(soundmatch, "find_by_sound", return_value=AutoResult(_match(2))), \
                mock.patch.object(albumauto, "release_label", return_value="Album (2004)"), \
                mock.patch.object(albumauto, "match_notes", return_value=[]), \
                mock.patch("psytags.ui.mainwindow._remember_covers"):
            entry = MainWindow._sound_one(win, tracks)
        self.assertTrue(entry.ok)
        self.assertTrue(entry.by_sound)
        self.assertEqual(entry.source, "MusicBrainz")
        self.assertIn("2 von 2", entry.detail)
        win._import_match.assert_called_once()

    def test_a_mix_tape_gets_its_songs_and_stays_open(self):
        win, tracks = _window(), _tracks()
        win._write.side_effect = lambda name, files, apply: [apply(t) for t in files]
        heard = [Heard(0.9, [Recording("r1", "One")]), None]
        with mock.patch.object(acoustid, "hear", return_value=heard), \
                mock.patch.object(soundmatch, "find_by_sound", return_value=AutoResult(None, "no release")), \
                mock.patch.object(musicbrainz, "recording_values", return_value={"TITLE": "One", "ARTIST": "Band"}):
            entry = MainWindow._sound_one(win, tracks)
        self.assertFalse(entry.ok)
        self.assertTrue(entry.by_sound)
        self.assertEqual(tracks[0].store["TITLE"], ["One"])
        self.assertEqual(tracks[1].store, {})
        self.assertIn("Album offen", entry.detail)

    def test_nothing_heard_keeps_the_reason(self):
        win, tracks = _window(), _tracks()
        with mock.patch.object(acoustid, "hear", return_value=[None, None]), \
                mock.patch.object(soundmatch, "find_by_sound", return_value=AutoResult(None, "unknown")):
            entry = MainWindow._sound_one(win, tracks, "Kein Album-Tag")
        self.assertFalse(entry.ok)
        self.assertFalse(entry.by_sound)
        self.assertEqual(entry.detail, "Kein Album-Tag · unknown")

    def test_a_failure_ends_only_this_album(self):
        win, tracks = _window(), _tracks()
        with mock.patch.object(acoustid, "hear", side_effect=acoustid.NotSetUp("no fpcalc")):
            entry = MainWindow._sound_one(win, tracks)
        self.assertFalse(entry.ok)
        self.assertIn("no fpcalc", entry.detail)

    def test_the_right_click_says_what_is_missing(self):
        win = _window()
        win.view.selected_tracks.return_value = _tracks()
        win._sound_problem.return_value = "fpcalc fehlt"
        with mock.patch("psytags.ui.mainwindow.QMessageBox") as box:
            MainWindow.recognize_by_sound(win)
        box.information.assert_called_once()
        win._run_albums.assert_not_called()


class FollowUpRunTests(unittest.TestCase):
    """A second run over a few albums of the overview (by sound, say) changes only their rows."""

    def test_new_rows_replace_their_album_and_keep_the_others(self):
        a, b, c = _tracks(1), _tracks(2), _tracks(1)
        old = [albumauto.BatchEntry("A", a, True, ""), albumauto.BatchEntry("B", b, False, "open"),
               albumauto.BatchEntry("C", c, True, "")]
        again = albumauto.BatchEntry("B", b, False, "nothing heard")
        merged = albumauto.merge_batch(old, [again])
        self.assertEqual([e.title for e in merged], ["A", "B", "C"])
        self.assertIs(merged[1], again)

    def test_an_album_not_in_the_overview_is_added_at_the_end(self):
        old = [albumauto.BatchEntry("A", _tracks(1), True, "")]
        new = albumauto.BatchEntry("N", _tracks(1), True, "")
        self.assertEqual([e.title for e in albumauto.merge_batch(old, [new])], ["A", "N"])

    def test_the_right_click_run_keeps_the_overview(self):
        win = _window()
        win.view.selected_tracks.return_value = _tracks()
        win._sound_problem.return_value = ""
        MainWindow.recognize_by_sound(win)
        self.assertTrue(win._run_albums.call_args.kwargs.get("keep"))

    def test_keep_merges_and_a_full_run_starts_a_new_overview(self):
        win = _window()
        old = albumauto.BatchEntry("A", _tracks(1), True, "")
        new = albumauto.BatchEntry("B", _tracks(1), False, "")
        win._last_batch = [old]
        MainWindow._remember_batch(win, [new], keep=True)
        self.assertEqual(win._last_batch, [old, new])
        MainWindow._remember_batch(win, [new], keep=False)
        self.assertEqual(win._last_batch, [new])


class SummaryTests(unittest.TestCase):
    def test_the_summary_counts_albums_heard(self):
        entries = [albumauto.BatchEntry("A", [], True, "", by_sound=True), albumauto.BatchEntry("B", [], True, "")]
        self.assertEqual(albumauto.by_sound_count(entries), 1)

    def test_the_result_column_names_the_fingerprint(self):
        from PySide6.QtWidgets import QApplication, QTreeWidgetItem
        from psytags.ui.dialogs import tagsources
        QApplication.instance() or QApplication([])
        item = QTreeWidgetItem()
        entry = albumauto.BatchEntry("A", [], True, "", by_sound=True, source="MusicBrainz")
        with mock.patch.object(tagsources, "first_source", return_value="MusicBrainz"):
            tagsources.BatchSummaryDialog._show_result(None, item, entry)
        self.assertEqual(item.text(1), "Erledigt · Fingerabdruck")


class ManualFingerprintTests(unittest.TestCase):
    """The fingerprint runs only when asked for: right-click, or the summary after a run."""

    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    @staticmethod
    def _entries():
        return [albumauto.BatchEntry("Done", _tracks(), True, ""),
                albumauto.BatchEntry("Open", _tracks(), False, "Kein Treffer"),
                albumauto.BatchEntry("Mix", _tracks(), False, "", by_sound=True)]

    def test_only_open_albums_not_heard_yet_are_offered(self):
        entries = self._entries()
        self.assertEqual(albumauto.open_to_hear(entries), [entries[1]])

    def _dialog(self, entries, sound):
        from psytags.ui.dialogs.tagsources import BatchSummaryDialog
        with mock.patch("psytags.ui.dialogs.tagsources.first_source", return_value="MusicBrainz"):
            return BatchSummaryDialog(entries, lambda tracks: tracks, sound=sound)

    def test_the_summary_offers_the_open_albums_to_the_fingerprint(self):
        d = self._dialog(self._entries(), sound=True)
        self.assertTrue(d.sound_btn.isVisibleTo(d))
        self.assertEqual(d.sound_btn.text(), "Offene per Fingerabdruck erkennen (1)")
        d.sound_btn.click()
        self.assertEqual((d.action, d.chosen, d.result()), ("sound", None, 1))

    def test_no_button_without_acoustid_or_without_open_albums(self):
        self.assertFalse(self._dialog(self._entries(), sound=False).sound_btn.isVisibleTo(None))
        heard = [e for e in self._entries() if e.ok or e.by_sound]
        self.assertFalse(self._dialog(heard, sound=True).sound_btn.isVisibleTo(None))

    def test_the_button_runs_the_fingerprint_on_the_open_albums(self):
        win = _window()
        entries = self._entries()
        win._last_batch = entries
        win._sound_problem.return_value = ""
        fake = mock.MagicMock()
        fake.return_value.exec.return_value = 1
        fake.return_value.chosen, fake.return_value.action = None, "sound"
        with mock.patch("psytags.ui.dialogs.tagsources.BatchSummaryDialog", fake):
            MainWindow.show_batch_summary(win)
        self.assertTrue(fake.call_args.kwargs["sound"])
        groups = win._run_albums.call_args.args[0]
        self.assertEqual(groups, [entries[1].tracks])
        self.assertTrue(win._run_albums.call_args.kwargs["keep"])


if __name__ == "__main__":
    unittest.main()
