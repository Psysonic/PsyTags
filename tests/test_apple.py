import json
import os
import unittest
from types import SimpleNamespace as NS
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from psytags.websources import albumauto, apple, http

HEAD = {"wrapperType": "collection", "collectionId": 9, "artistName": "Band", "collectionName": "Test Album - Single",
        "trackCount": 2, "releaseDate": "2014-08-15T07:00:00Z", "copyright": "℗ 2014 Label Records",
        "collectionViewUrl": "https://music.apple.com/ch/album/x/9"}


def song(number, title, ms, **more):
    return {"wrapperType": "track", "kind": "song", "collectionId": 9, "artistName": "Band", "trackName": title,
            "collectionName": "Test Album - Single", "trackNumber": number, "trackCount": 2, "discNumber": 1,
            "discCount": 1, "trackTimeMillis": ms, "releaseDate": "2014-08-01T07:00:00Z", **more}


SONGS = [song(1, "Morning Light", 396534), song(2, "Evening Rain", 387172)]


def track(filename, title, length, album="Test Album EP", artist="BAND"):
    fields = {"TITLE": [title], "ALBUM": [album], "ALBUMARTIST": ["BAND"], "ARTIST": [artist]}
    return NS(filename=filename, folder="/m", field=lambda n: fields.get(n, []), get=lambda n: fields.get(n, []),
              data=NS(info=NS(length=length)))


FILES = [track("01. BAND - Morning Light.flac", "Test Album", 396.5, artist="Someone Else"),
         track("02. BAND - Evening Rain.flac", "Evening Rain", 387.2)]


class Base(unittest.TestCase):
    def setUp(self):
        http._cache.clear()
        apple._calls.clear()
        self.asked = []

    def ask(self, call, albums=(), songs=(), lookup=()):
        def fetch(url, *_a, **_k):
            self.asked.append(url)
            found = lookup if "/lookup" in url else albums if "entity=album" in url else songs
            return json.dumps({"results": list(found)})
        with mock.patch.object(http, "fetch", side_effect=fetch):
            return call()


class SearchTests(Base):
    def _search(self, files=FILES, values=None, **answers):
        source = apple.Source("CH")
        form = source.prefill(files)
        return self.ask(lambda: source.search(values or form), **answers)

    def test_an_album_found_by_its_title_needs_no_song_search(self):
        rows = self._search(albums=[HEAD])
        self.assertEqual([(r["Album"], r["Artist"], r["Year"], r["Publisher"]) for r in rows],
                         [("Test Album", "Band", "2014", "Label Records")])
        self.assertEqual(len(self.asked), 1)

    def test_an_album_unknown_by_title_is_found_by_its_songs(self):
        rows = self._search(albums=[dict(HEAD, collectionId=1, collectionName="Something", artistName="Other")], songs=SONGS)
        self.assertEqual([r["_url"] for r in rows], ["9"])

    def test_a_song_of_another_length_is_another_recording(self):
        self.assertEqual(self._search(songs=[song(2, "Evening Rain", 200000)]), [])

    def test_the_file_name_counts_beside_a_wrong_tag(self):
        self.assertEqual(self._search(files=FILES[:1], songs=SONGS[:1])[0]["_url"], "9")

    def test_an_empty_store_is_followed_by_the_american_one(self):
        self._search()
        self.assertTrue(any("country=CH" in u for u in self.asked) and any("country=US" in u for u in self.asked))

    def test_an_album_page_loads_that_album_from_its_store(self):
        rows = self._search(values=["", "", "https://music.apple.com/de/album/test-album-single/9?i=3"], lookup=[HEAD])
        self.assertEqual((rows[0]["_url"], rows[0]["_store"]), ("9", "DE"))

    def test_another_address_finds_nothing_and_asks_nobody(self):
        self.assertEqual(self._search(values=["", "", "https://x.bandcamp.com/album/y"]), [])
        self.assertEqual(self.asked, [])

    def test_an_unreadable_answer_is_a_fetch_error(self):
        with mock.patch.object(http, "fetch", return_value="<html>"), self.assertRaises(http.FetchError):
            apple.Source("CH").search(["A", "B"])


class AlbumTests(Base):
    def _album(self, *results):
        return self.ask(lambda: apple.Source("CH").album({"_url": "9", "_store": "CH"}), lookup=results)

    def test_tracks_lengths_and_label(self):
        album = self._album(HEAD, *reversed(SONGS))
        self.assertEqual(album.fields["TITLE"], ["Morning Light", "Evening Rain"])
        self.assertEqual(album.fields["TRACK"], ["1/2", "2/2"])
        self.assertEqual([album.value(n, 0) for n in ("ALBUM", "YEAR", "PUBLISHER")], ["Test Album", "2014-08-15", "Label Records"])
        self.assertEqual([t.filename for t in albumauto.initial_align(list(reversed(FILES)), album)],
                         [t.filename for t in FILES])

    def test_ids_of_another_release_go_and_no_cover_comes(self):
        album = self._album(HEAD, *SONGS)
        self.assertEqual(album.fields["MUSICBRAINZ_ALBUMID"], [""])
        self.assertEqual(album.fields["DISCOGS_RELEASE_ID"], [""])
        self.assertEqual(album.cover_url, "")

    def test_the_album_is_marked_and_the_next_source_takes_the_mark_away(self):
        from psytags.websources import discogs, musicbrainz
        self.assertEqual(self._album(HEAD, *SONGS).fields["APPLE_ALBUM_ID"], ["9"])
        self.assertEqual(discogs._parse_album({"id": 1, "title": "X"}, "").fields["APPLE_ALBUM_ID"], [""])
        self.assertEqual(musicbrainz._parse_album({"id": "1", "title": "X"}).fields["APPLE_ALBUM_ID"], [""])

    def test_several_discs_and_no_videos(self):
        album = self._album(HEAD, song(1, "B", 1, discNumber=2, discCount=2), song(1, "A", 1, discCount=2),
                            dict(song(2, "Clip", 1), kind="music-video"))
        self.assertEqual(album.fields["DISCNUMBER"], ["1/2", "2/2"])
        self.assertEqual(album.fields["TITLE"], ["A", "B"])

    def test_an_album_without_songs_is_not_found(self):
        with self.assertRaises(http.NotFound):
            self._album(HEAD)


class TextTests(unittest.TestCase):
    def test_the_label_in_the_rights_line(self):
        for line, label in (("℗ 2014 Label Records", "Label Records"), ("2020 Other Music", "Other Music"),
                            ("℗ 2019 Tiny under exclusive license to Big", "Tiny"), (None, "")):
            with self.subTest(line):
                self.assertEqual(apple.label_of(line), label)

    def test_additions_around_the_label_are_left_out(self):
        for line, label in (("℗ 2019 Tiny Limited (a Division of Big Group) / Other Limited", "Tiny Limited / Other Limited"),
                            ("This Compilation ℗ 2009 Tiny Limited (a division of Big Group)", "Tiny Limited"),
                            ("An ABC release; ℗ 2020 Big Operations Limited", "ABC"),
                            ("A Tiny Records Release; ℗ 2021 Someone, under exclusive licence to Big", "Tiny Records"),
                            ("℗ 2024 Tiny Records marketed and distributed by Big", "Tiny Records"),
                            ("℗ 1981 Tiny Productions Inc. Marketed by Big Company, a Bigger Company", "Tiny Productions Inc"),
                            ('℗ 2022 Tiny Records "distributed by Big"', "Tiny Records"),
                            ("℗ 1982, 2001, 2008 Tiny Productions", "Tiny Productions"),
                            ("℗ 2006 / 2007 Tiny GmbH", "Tiny GmbH")):
            with self.subTest(line):
                self.assertEqual(apple.label_of(line), label)

    def test_what_belongs_to_the_label_stays(self):
        for line, label in (("℗ 2014 Tiny (Overseas) Ltd", "Tiny (Overseas) Ltd"), ("℗ 2023 1234567 Records", "1234567 Records"),
                            ("℗ 2020 1980 Records", "1980 Records"), ("℗ 2019 Tiny and Many Hats Distribution", "Tiny and Many Hats Distribution"),
                            ("℗ 2020 Release Records", "Release Records")):
            with self.subTest(line):
                self.assertEqual(apple.label_of(line), label)

    def test_a_series_is_held_to_the_limit(self):
        now = [0.0]
        apple._calls.clear()
        with mock.patch.object(apple.time, "monotonic", lambda: now[0]), \
                mock.patch.object(apple.time, "sleep", lambda s: now.__setitem__(0, now[0] + s)):
            for _ in range(apple._PER_MINUTE):
                apple._wait_for_turn()
            self.assertEqual(now[0], 0.0)
            apple._wait_for_turn()
        self.assertGreaterEqual(now[0], 60)
        apple._calls.clear()

    def test_the_automatic_never_asks_apple(self):
        from psytags.websources import tagorder
        self.assertNotIn(apple.NAME, tagorder.NAMES)


if __name__ == "__main__":
    unittest.main()
