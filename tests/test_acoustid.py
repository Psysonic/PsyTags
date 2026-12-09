"""Recognizing albums by their sound: fpcalc output, AcoustID answers, the album check."""
import json
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

from psytags import config
from psytags.websources import acoustid, http, soundmatch
from psytags.websources.acoustid import Heard, Print, Recording
from psytags.websources.base import Album


def _settings_dir(test):
    d = tempfile.mkdtemp()
    p = mock.patch.object(config, "config_dir", lambda: d)
    p.start()
    test.addCleanup(p.stop)


def _track(name, length):
    return SimpleNamespace(filename=name, path=os.path.join("/home/user/Music", name),
                           data=SimpleNamespace(info=SimpleNamespace(length=length)), get=lambda field: [])


def _answer(results, status="ok"):
    return json.dumps({"status": status, "results": results})


def _result(score, rid, title, releases, artist="Band"):
    return {"id": "fp", "score": score, "recordings": [
        {"id": rid, "title": title, "artists": [{"id": "a1", "name": artist}],
         "releases": [{"id": r} for r in releases]}]}


class FpcalcTests(unittest.TestCase):
    def test_reads_the_json_line(self):
        p = acoustid.parse_fpcalc('{"duration": 241.37, "fingerprint": "AQADtE"}\n')
        self.assertEqual(p, Print(241, "AQADtE"))

    def test_a_file_fpcalc_cannot_read_is_an_error_in_plain_words(self):
        failed = mock.Mock(return_value=SimpleNamespace(returncode=3, stdout=""))
        with mock.patch.object(acoustid, "fpcalc_path", return_value="fpcalc"):
            with self.assertRaises(acoustid.AcoustIDError) as e:
                acoustid.fingerprint("/home/user/Music/01.flac", run=failed)
        self.assertIn("01.flac", str(e.exception))
        self.assertNotIsInstance(e.exception, acoustid.NotSetUp)

    def test_without_fpcalc_nothing_can_be_heard(self):
        with mock.patch.object(acoustid, "fpcalc_path", return_value=None):
            with self.assertRaises(acoustid.NotSetUp):
                acoustid.fingerprint("/home/user/Music/01.flac")

    def test_fpcalc_is_asked_for_json_and_two_minutes(self):
        run = mock.Mock(return_value=SimpleNamespace(returncode=0, stdout='{"duration": 1, "fingerprint": "x"}'))
        with mock.patch.object(acoustid, "fpcalc_path", return_value="fpcalc"):
            acoustid.fingerprint("/home/user/Music/01.flac", run=run)
        cmd = run.call_args.args[0]
        self.assertEqual(cmd[1:4], ["-json", "-length", "120"])
        self.assertEqual(cmd[-1], "/home/user/Music/01.flac")


class LookupTests(unittest.TestCase):
    def setUp(self):
        _settings_dir(self)

    def test_the_best_result_above_the_limit_wins(self):
        heard = acoustid.parse_lookup(_answer([_result(0.5, "r-low", "Wrong", ["x"]),
                                               _result(0.93, "r1", "Song", ["rel-1", "rel-2"])]))
        self.assertEqual(heard.score, 0.93)
        self.assertEqual(heard.recordings[0].title, "Song")
        self.assertEqual(heard.recordings[0].artist, "Band")
        self.assertEqual(heard.recordings[0].releases, ["rel-1", "rel-2"])

    def test_a_weak_result_is_no_result(self):
        self.assertIsNone(acoustid.parse_lookup(_answer([_result(0.4, "r1", "Song", ["rel-1"])])))

    def test_a_result_without_recordings_is_no_result(self):
        self.assertIsNone(acoustid.parse_lookup(_answer([{"id": "fp", "score": 0.99}])))

    def test_an_error_names_what_acoustid_said(self):
        text = json.dumps({"status": "error", "error": {"code": 4, "message": "invalid API key"}})
        with self.assertRaises(acoustid.AcoustIDError) as e:
            acoustid.parse_lookup(text)
        self.assertIn("invalid API key", str(e.exception))

    def test_the_request_carries_both_keys_and_asks_for_the_releases(self):
        sent = {}

        def post(url, fields):
            sent.update(fields, url=url)
            return _answer([])
        acoustid.set_user_key("user-key")
        with mock.patch.object(acoustid, "app_key", return_value="app-key"), \
                mock.patch.object(acoustid, "_INTERVAL", 0):
            acoustid.lookup(Print(200, "AQAD"), post=post)
        self.assertEqual(sent["url"], acoustid.LOOKUP_URL)
        self.assertEqual((sent["client"], sent["user"]), ("app-key", "user-key"))
        self.assertEqual((sent["duration"], sent["fingerprint"]), ("200", "AQAD"))
        self.assertIn("releaseids", sent["meta"])

    def test_without_an_app_key_nothing_is_asked(self):
        with mock.patch.object(acoustid, "app_key", return_value=""):
            with self.assertRaises(acoustid.NotSetUp):
                acoustid.lookup(Print(200, "AQAD"), post=mock.Mock())

    def test_a_file_that_cannot_be_heard_stays_open_and_the_rest_goes_on(self):
        tracks = [_track("01.flac", 200), _track("02.flac", 180)]

        def listen(t):
            if t.filename == "01.flac":
                raise acoustid.AcoustIDError("unreadable")
            return Print(180, "x")
        heard = acoustid.hear(tracks, listen=listen, ask=lambda p: Heard(0.9, [Recording("r2", "Two")]))
        self.assertIsNone(heard[0])
        self.assertEqual(heard[1].recordings[0].id, "r2")

    def test_missing_setup_ends_the_album(self):
        def listen(t):
            raise acoustid.NotSetUp("no fpcalc")
        with self.assertRaises(acoustid.NotSetUp):
            acoustid.hear([_track("01.flac", 200)], listen=listen)

    def test_releases_with_most_of_the_files_come_first(self):
        heard = [Heard(0.9, [Recording("r1", releases=["single", "album"])]),
                 Heard(0.9, [Recording("r2", releases=["album", "best-of"])]),
                 None,
                 Heard(0.9, [Recording("r3", releases=["album"])])]
        self.assertEqual(acoustid.releases(heard)[0], "album")
        self.assertEqual(acoustid.known(heard), 3)


class LinkTests(unittest.TestCase):
    def setUp(self):
        _settings_dir(self)

    def test_the_link_gives_key_and_address(self):
        answer = json.dumps({"status": "ok", "user": {"apikey": "Uz0", "link": {
            "code": "WT14-9E3S", "url": "https://acoustid.org/link?code=WT14-9E3S", "expires": "later"}}})
        with mock.patch.object(acoustid, "app_key", return_value="app"):
            link = acoustid.request_link("pc", post=lambda url, fields: answer)
        self.assertEqual((link.key, link.code), ("Uz0", "WT14-9E3S"))
        self.assertTrue(link.url.startswith("https://acoustid.org/"))

    def test_the_state_of_a_key(self):
        answer = json.dumps({"status": "ok", "key": {"state": "approved"}})
        self.assertEqual(acoustid.link_state("Uz0", post=lambda url, fields: answer), "approved")
        self.assertEqual(acoustid.link_state("Uz0", post=lambda url, fields: "{}"), "unknown")

    def test_the_user_key_and_the_switch_are_kept(self):
        self.assertTrue(acoustid.enabled())
        acoustid.set_enabled(False)
        acoustid.set_user_key("Uz0")
        self.assertFalse(acoustid.enabled())
        self.assertEqual(acoustid.user_key(), "Uz0")


def _release(rid, titles, lengths):
    album = Album(tracks=len(titles), lengths=[str(s * 1000) for s in lengths])
    album.fields = {"MUSICBRAINZ_ALBUMID": [rid], "ALBUM": ["Album"], "TITLE": list(titles),
                    "MUSICBRAINZ_TRACKID": [f"{rid}-{i}" for i in range(len(titles))]}
    album.per_track = {"TITLE", "MUSICBRAINZ_TRACKID"}
    return album


class SoundMatchTests(unittest.TestCase):
    def setUp(self):
        self.tracks = [_track(f"Track0{i}.flac", s) for i, s in enumerate((200, 180, 240), 1)]
        self.heard = [Heard(0.95, [Recording(f"r{i}", t, "Band", ["album", "single"])])
                      for i, t in enumerate(("One", "Two", "Three"), 1)]
        releases = {"album": _release("album", ["One", "Two", "Three"], [200, 180, 240]),
                    "single": _release("single", ["One"], [200])}
        self.src = SimpleNamespace(album=lambda row: releases[row["_url"]])

    def test_files_without_tags_find_their_album(self):
        result = soundmatch.find_by_sound(self.src, self.tracks, self.heard)
        self.assertIsNotNone(result.match)
        self.assertEqual(result.album.value("MUSICBRAINZ_ALBUMID", 0), "album")
        self.assertEqual(sorted(result.match.mapping.items()), [(0, 0), (1, 1), (2, 2)])

    def test_shuffled_files_get_the_right_tracks(self):
        tracks, heard = self.tracks[::-1], self.heard[::-1]
        result = soundmatch.find_by_sound(self.src, tracks, heard)
        self.assertEqual(sorted(result.match.mapping.items()), [(0, 2), (1, 1), (2, 0)])

    def test_nothing_heard_says_so(self):
        result = soundmatch.find_by_sound(self.src, self.tracks, [None, None, None])
        self.assertIsNone(result.match)
        self.assertTrue(result.reason)

    def test_a_release_gone_at_musicbrainz_is_skipped(self):
        def album(row):
            if row["_url"] == "single":
                raise http.NotFound("gone")
            return _release("album", ["One", "Two", "Three"], [200, 180, 240])
        result = soundmatch.find_by_sound(SimpleNamespace(album=album), self.tracks, self.heard)
        self.assertIsNotNone(result.match)

    def test_a_mix_tape_gets_its_songs_one_by_one(self):
        heard = [Heard(0.9, [Recording("r1", "One")]), None, Heard(0.9, [Recording("r3", "Three")])]
        plan = soundmatch.single_plan(self.tracks, heard, lambda rid: {"TITLE": rid.upper()})
        self.assertEqual([(t.filename, v["TITLE"]) for t, v in plan],
                         [("Track01.flac", "R1"), ("Track03.flac", "R3")])


class RecordingValuesTests(unittest.TestCase):
    def test_a_song_alone_gets_title_artist_year_and_ids(self):
        from psytags.websources import musicbrainz
        data = {"id": "r1", "title": "Song", "first-release-date": "1998-05-01", "isrcs": ["XX1"],
                "artist-credit": [{"name": "Band", "joinphrase": " feat. ", "artist": {"id": "a1", "sort-name": "Band"}},
                                  {"name": "Guest", "artist": {"id": "a2", "sort-name": "Guest"}}]}
        with mock.patch.object(musicbrainz, "_get", return_value=data) as get:
            values = musicbrainz.recording_values("r1")
        self.assertIn("/recording/r1?", get.call_args.args[0])
        self.assertEqual(values["TITLE"], "Song")
        self.assertEqual(values["ARTIST"], "Band feat. Guest")
        self.assertEqual(values["YEAR"], "1998")
        self.assertEqual(values["MUSICBRAINZ_TRACKID"], "r1")
        self.assertNotIn("ALBUM", values)


if __name__ == "__main__":
    unittest.main()
