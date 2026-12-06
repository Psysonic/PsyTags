"""The steps MusicBrainz, numbers, cover and genres also run on the whole list."""
import os
import unittest
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from psytags.ui import mainwindow
from psytags.ui.mainwindow import MainWindow


def _track(album, release=""):
    fields = {"ALBUM": [album], "ALBUMARTIST": ["Band"]}
    if release:
        fields["MUSICBRAINZ_ALBUMID"] = [release]
    return SimpleNamespace(folder=album, get=lambda name: fields.get(name, []))


def _window(rows):
    win = mock.MagicMock(_auto_done={}, _mood_done={})
    win.model.rows = rows
    win._fill_gaps.return_value = None
    win._run_albums.side_effect = lambda *a: MainWindow._run_albums(win, *a)
    win._auto_one.side_effect = lambda src, tracks: SimpleNamespace(ok=True, tracks=tracks, leftovers=[])
    return win


def _run(win, method):
    with mock.patch.object(mainwindow, "_StayingProgress") as progress:
        progress.return_value.stop.is_set.return_value = False
        method(win)


class MusicBrainzSelectionTests(unittest.TestCase):
    """Two selected albums are asked one after the other, never as one album."""

    def _selected(self, tracks):
        win = _window(tracks)
        win.view.selected_tracks.return_value = tracks
        _run(win, MainWindow.auto_musicbrainz)
        return win

    def test_two_albums_run_one_after_the_other(self):
        first = [_track("Album 1"), _track("Album 1")]
        second = [_track("Album 2")]
        win = self._selected(first + second)
        self.assertEqual([c.args[1] for c in win._auto_one.call_args_list], [first, second])
        win.run_source.assert_not_called()

    def test_albums_with_a_release_are_tagged_again(self):
        first, second = [_track("Album 1", "release-1")], [_track("Album 2", "release-2")]
        win = self._selected(first + second)
        self.assertEqual(len(win._auto_one.call_args_list), 2)

    def test_one_folder_with_mixed_names_opens_the_search(self):
        a, b = _track("Album 1"), _track("Album 2")
        b.folder = a.folder
        win = self._selected([a, b])
        win._auto_one.assert_not_called()
        win.run_source.assert_called_once()


class MusicBrainzAllTests(unittest.TestCase):
    """Only albums done in this session are left out; tagged ones come again if the user wants."""

    def _all(self, rows, again=False, done=()):
        win = _window(rows)
        win._auto_done = {id(t): t for t in done}
        win._ask_fetch_again.return_value = again
        _run(win, MainWindow.musicbrainz_all)
        return win

    def test_tagged_albums_come_again_when_the_user_says_so(self):
        tagged = [_track("Album 1", "release-1"), _track("Album 1", "release-1")]
        open_ = [_track("Album 2")]
        win = self._all(tagged + open_, again=True)
        win._ask_fetch_again.assert_called_once_with(1, 2)
        self.assertEqual([c.args[1] for c in win._auto_one.call_args_list], [tagged, open_])

    def test_skipping_leaves_the_tagged_albums(self):
        tagged, open_ = [_track("Album 1", "release-1")], [_track("Album 2")]
        win = self._all(tagged + open_, again=False)
        self.assertEqual([c.args[1] for c in win._auto_one.call_args_list], [open_])

    def test_cancel_runs_nothing(self):
        win = self._all([_track("Album 1", "release-1"), _track("Album 2")], again=None)
        win._run_albums.assert_not_called()

    def test_a_discogs_release_counts_as_tagged(self):
        album = [SimpleNamespace(folder="Album 1", get=lambda n: ["123"] if n == "DISCOGS_RELEASE_ID" else [])]
        win = self._all(album + [_track("Album 2")], again=False)
        win._ask_fetch_again.assert_called_once_with(1, 2)

    def test_without_tagged_albums_nobody_is_asked(self):
        win = self._all([_track("Album 1"), _track("Album 2")])
        win._ask_fetch_again.assert_not_called()
        self.assertEqual(len(win._auto_one.call_args_list), 2)

    def test_albums_of_this_session_are_left_out(self):
        done, open_ = [_track("Album 1")], [_track("Album 2")]
        win = self._all(done + open_, done=done)
        self.assertEqual([c.args[1] for c in win._auto_one.call_args_list], [open_])

    def test_when_the_session_did_them_all_nothing_runs(self):
        done = [_track("Album 1")]
        win = self._all(done, done=done)
        win._auto_one.assert_not_called()
        self.assertIn("in dieser Sitzung", win.message.call_args.args[0])

    def test_an_album_with_added_files_is_not_asked_about(self):
        album = [_track("Album 1", "release-1"), _track("Album 1")]
        win = self._all(album)
        win._ask_fetch_again.assert_not_called()
        win._fill_gaps.assert_called_once_with(album)

    def test_no_moods_are_analyzed(self):
        win = self._all([_track("Album 2")])
        win.analyze_moods.assert_not_called()


class OtherStepsTests(unittest.TestCase):
    def test_numbers_take_the_given_files(self):
        from psytags.websources import albumauto
        rows = [_track("Album 1"), _track("Album 2")]
        win = mock.MagicMock()
        win.view.selected_tracks.return_value = []
        with mock.patch.object(albumauto, "group_albums", return_value=[rows[:1], rows[1:]]) as groups:
            MainWindow.number_selected(win, rows)
        groups.assert_called_once_with(rows)
        self.assertEqual(win._renumber.call_count, 2)

    def test_numbers_without_files_use_the_selection(self):
        from psytags.websources import albumauto
        chosen = [_track("Album 1")]
        win = mock.MagicMock()
        win.view.selected_tracks.return_value = chosen
        with mock.patch.object(albumauto, "group_albums", return_value=[chosen]) as groups:
            MainWindow.number_selected(win)
        groups.assert_called_once_with(chosen)

    def test_covers_take_the_given_files(self):
        rows = [_track("Album 1")]
        win = mock.MagicMock()
        win.view.selected_tracks.return_value = []
        win.fetch_cover_chain.return_value = ""
        win._fetch_album_cover.side_effect = lambda *a: MainWindow._fetch_album_cover(win, *a)
        MainWindow.fetch_covers(win, rows)
        win.fetch_cover_chain.assert_called_once()
        self.assertEqual(win.fetch_cover_chain.call_args.args[0], rows)


class WiringTests(unittest.TestCase):
    """The buttons of the real window call the selection or the whole list."""

    def test_selection_and_all_reach_their_function(self):
        import tempfile
        from PySide6.QtWidgets import QApplication
        from psytags import config
        app = QApplication.instance() or QApplication([])  # noqa: F841
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        with mock.patch.object(config, "config_dir", lambda: folder.name):
            w = MainWindow()
        w._autosave.stop()
        self.addCleanup(w.deleteLater)
        rows = [object()]
        w.model.rows = rows
        for name, selection, everything in (("number_selected", w.act_numbers, w.act_numbers_all),
                                            ("fetch_covers", w.act_cover_fetch, w.act_cover_fetch_all)):
            spy = mock.MagicMock()
            setattr(w, name, spy)
            selection.setEnabled(True)
            selection.trigger()
            everything.setEnabled(True)
            everything.trigger()
            calls = [(c.args, c.kwargs) for c in spy.call_args_list]
            if name == "fetch_covers":           # the Cover step passes the chosen source
                self.assertEqual(calls, [((), {"source": None}), ((rows, None), {})], name)
            else:
                self.assertEqual([c.args for c in spy.call_args_list], [(), (rows,)], name)
        w.fetch_lastfm = mock.MagicMock()
        w.act_lastfm_all.setEnabled(True)
        w.act_lastfm_all.trigger()
        w.fetch_lastfm.assert_called_once_with(rows)
        w.musicbrainz_all = mock.MagicMock()
        w.act_auto_mb_all.setEnabled(True)
        w.act_auto_mb_all.trigger()
        w.musicbrainz_all.assert_called_once()



class SourceHintTests(unittest.TestCase):
    """The progress window speaks of the MusicBrainz limit only when MusicBrainz takes part."""

    def _hint(self, ready):
        win = _window([_track("Album 1")])
        with mock.patch.object(mainwindow, "_StayingProgress") as progress,                 mock.patch.object(mainwindow.tagorder, "ready", return_value=ready),                 mock.patch.object(mainwindow.tagorder, "sources", return_value=(SimpleNamespace(name=ready[0]), [])):
            progress.return_value.stop.is_set.return_value = False
            MainWindow.musicbrainz_all(win)
        return progress.return_value.set_hint.call_args_list

    def test_with_musicbrainz_in_the_order_the_limit_is_named(self):
        self.assertEqual(len(self._hint(["Discogs", "MusicBrainz"])), 1)

    def test_discogs_alone_names_no_musicbrainz_limit(self):
        self.assertEqual(self._hint(["Discogs"]), [])

if __name__ == "__main__":
    unittest.main()
