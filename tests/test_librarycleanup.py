"""Albums spread over several folders are found from the tags and can be brought together."""
import os
import tempfile
import unittest

from psytags import librarycleanup as lc
from psytags.track import Track


def _track(path, **fields):
    t = Track(path)
    for name, value in fields.items():
        t.set(name, value)
    return t


ROOT = os.path.abspath(os.path.join(os.sep, "lib"))


def _song(folder, n, title, artist="Band", album="Album", **extra):
    fields = dict(ALBUM=album, ARTIST=artist, TITLE=title, TRACK=str(n), YEAR="1999")
    fields.update(extra)
    return _track(os.path.join(ROOT, *folder.split("/"), f"{n:02d} {title}.flac"), **fields)


class KeyTests(unittest.TestCase):
    def test_guests_do_not_count_for_the_artist(self):
        for name in ("Band", "Band feat. Guest", "Band ft Guest", "Band featuring A & B", "Band with Guest"):
            self.assertEqual(lc.artist_key(name), "band")
        self.assertEqual(lc.artist_key("Simon & Garfunkel"), "simon & garfunkel")

    def test_an_edition_in_brackets_is_left_out_for_the_comparison(self):
        self.assertEqual(lc.album_key("Album (Deluxe Edition) [Remaster]"), "album")
        self.assertEqual(lc.album_key("Album"), "album")


class FindTests(unittest.TestCase):
    def test_an_album_spread_over_guest_folders_is_one_split_with_matching_tags(self):
        tracks = [_song("Band/Album", 1, "One"), _song("Band/Album", 2, "Two"), _song("Band/Album", 4, "Four"),
                  _song("Band feat. Guest/Album", 3, "Three", artist="Band feat. Guest"),
                  _song("Band with Other/Album", 5, "Five", artist="Band with Other")]
        [split] = lc.find(tracks)
        self.assertTrue(split.same)
        self.assertEqual(split.target, os.path.join(ROOT, "Band", "Album"))
        self.assertEqual(len(split.parts), 3)
        self.assertEqual(len(split.moving()), 2)

    def test_an_album_in_one_folder_and_its_disc_folders_is_no_split(self):
        tracks = [_song("Band/Album", 1, "One"), _song("Band/Album/CD2", 1, "Two", DISCNUMBER="2")]
        self.assertEqual(lc.find(tracks), [])

    def test_a_different_year_makes_it_similar_only(self):
        tracks = [_song("Band/Album", 1, "One"), _song("Other/Album (Deluxe)", 2, "Two", album="Album (Deluxe)",
                                                       YEAR="2004")]
        [split] = lc.find(tracks)
        self.assertFalse(split.same)
        self.assertIn("YEAR", split.differences)
        self.assertIn("ALBUM", split.differences)

    def test_each_part_shows_its_own_values_of_the_differing_fields(self):
        tracks = [_song("Band/Album", 1, "One"), _song("Other/Album (Deluxe)", 2, "Two", album="Album (Deluxe)",
                                                       YEAR="2004")]
        [split] = lc.find(tracks)
        self.assertEqual([lc.part_values(p, split.differences) for p in split.parts],
                         ["Album, 1999", "Album (Deluxe), 2004"])

    def test_two_copies_of_the_same_album_are_not_merged_on_their_own(self):
        tracks = [_song("Band/Album", 1, "One"), _song("Band/Album", 2, "Two"),
                  _song("Copies/Album", 1, "One"), _song("Copies/Album", 2, "Two")]
        [split] = lc.find(tracks)
        self.assertEqual(split.differences, ["TRACK"])

    def test_albums_of_other_artists_with_the_same_name_stay_apart(self):
        tracks = [_song("Band/Greatest Hits", 1, "A", album="Greatest Hits"),
                  _song("Other/Greatest Hits", 1, "B", artist="Other", album="Greatest Hits")]
        self.assertEqual(lc.find(tracks), [])

    def test_matching_albums_come_before_similar_ones(self):
        tracks = [_song("A/X", 1, "x", artist="A", album="X"), _song("B/X", 2, "y", artist="A", album="X", YEAR="1"),
                  _song("C/Y", 1, "z", artist="C", album="Y"), _song("C feat. D/Y", 2, "w", artist="C feat. D", album="Y")]
        self.assertEqual([s.same for s in lc.find(tracks)], [True, False])


class MoveTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = d.name

    def _file(self, *parts):
        path = os.path.join(self.root, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, "wb").close()
        return path

    def _split(self):
        a = _track(self._file("Band", "Album", "01 One.flac"), ALBUM="Album", ARTIST="Band", TRACK="1")
        b = _track(self._file("Band", "Album", "02 Two.flac"), ALBUM="Album", ARTIST="Band", TRACK="2")
        c = _track(self._file("Band feat. Guest", "Album", "CD2", "03 Three.flac"), ALBUM="Album",
                   ARTIST="Band feat. Guest", TRACK="3")
        return lc.Split("Band - Album", [lc.Part(os.path.join(self.root, "Band", "Album"), [a, b]),
                                         lc.Part(os.path.join(self.root, "Band feat. Guest", "Album"), [c])]), c

    def test_a_moving_song_keeps_its_place_inside_its_album_folder(self):
        split, c = self._split()
        self.assertEqual(lc.moves(split), [(c, os.path.join(self.root, "Band", "Album", "CD2", "03 Three.flac"))])
        self.assertEqual(lc.clashes(split), [])

    def test_a_name_taken_in_the_target_is_a_clash(self):
        split, _c = self._split()
        self._file("Band", "Album", "CD2", "03 Three.flac")
        self.assertEqual(len(lc.clashes(split)), 1)

    def test_empty_folders_go_up_to_the_library_and_no_further(self):
        empty = os.path.join(self.root, "Band feat. Guest", "Album")
        os.makedirs(empty)
        kept = os.path.join(self.root, "Band", "Album")
        os.makedirs(kept)
        open(os.path.join(kept, "cover.jpg"), "wb").close()
        removed = lc.remove_empty_folders([empty, kept], self.root)
        self.assertEqual(removed, [empty, os.path.dirname(empty)])
        self.assertTrue(os.path.isdir(kept))
        self.assertTrue(os.path.isdir(self.root))


if __name__ == "__main__":
    unittest.main()
