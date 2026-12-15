"""Albums whose CDs lie in folders of their own: each folder is one CD of the release, and
folders named only 1, 2, 3 belong together."""
import os
import tempfile
import unittest

from psytags import convert, namescheme
from psytags.track import Track
from psytags.websources import albumauto, albummatch
from psytags.websources.base import Album

# The same songs in three mixes, each disc in its own order; their lengths are close enough to be
# mistaken for each other
DISCS = {"1": [("Rain", 315), ("Fire", 323), ("Stone", 370), ("River", 300), ("Cloud", 248)],
         "2": [("Rain", 316), ("River", 303), ("Fire", 322), ("Cloud", 249), ("Stone", 369)],
         "3": [("Stone", 369), ("River", 301), ("Cloud", 248), ("Fire", 324), ("Rain", 314)]}
SIZE = 5


def _track(folder, name, title, length, album="Album"):
    t = Track(os.path.join("Temp", "Album", folder, name))
    t.set("TITLE", title)
    t.set("ALBUM", album)
    t.data.info.length = float(length)
    return t


def _files(discs="123", off=0.4, folders=None):
    return [_track((folders or {}).get(d, d), f"{d}{n:02} - {title}.mp3", title, length + off)
            for d in discs for n, (title, length) in enumerate(DISCS[d], 1)]


def _release(discs="123"):
    rows = [(title, f"{n}/{SIZE}", f"{d}/{len(discs)}", length)
            for d in discs for n, (title, length) in enumerate(DISCS[d], 1)]
    return Album(fields={"TITLE": [r[0] for r in rows], "TRACK": [r[1] for r in rows],
                         "DISCNUMBER": [r[2] for r in rows], "ALBUM": ["Album"]},
                 per_track={"TITLE", "TRACK", "DISCNUMBER"}, tracks=len(rows),
                 lengths=[f"{r[3] // 60}:{r[3] % 60:02}" for r in rows])


class OneFolderIsOneDiscTests(unittest.TestCase):
    def test_every_way_of_assigning_keeps_the_folders_together(self):
        files, album = _files(), _release()
        for way in (albumauto.initial_align, albumauto.prealign, albumauto.align_by_length):
            self.assertEqual(way(list(files), album), files, way.__name__)

    def test_the_automatic_run_keeps_them_together_too(self):
        files, album = _files(), _release()
        match = albummatch.match_release(albumauto.file_infos(files), albumauto.to_release(album, {}))
        self.assertEqual(match.mapping, {i: i for i in range(len(files))})

    def test_a_single_folder_goes_to_its_disc(self):
        for n, disc in enumerate("123"):
            files = _files(disc)
            got = albumauto.initial_align(files, _release())
            self.assertEqual(got[SIZE * n:SIZE * n + SIZE], files, disc)

    def test_one_song_in_another_version_does_not_break_up_the_folder(self):
        for n, disc in enumerate("123"):
            files = _files(disc)
            files[2].data.info.length += 100
            self.assertEqual(albumauto.initial_align(files, _release())[SIZE * n:SIZE * n + SIZE], files, disc)

    def test_the_folder_names_do_not_decide(self):
        files = _files(folders={"1": "Remix", "2": "Album", "3": "Bonus"})
        self.assertEqual(albumauto.initial_align(list(reversed(files)), _release()), files)

    def test_a_song_with_another_title_stays_out(self):
        files = _files()
        files[6] = _track("2", "202 - Something else.mp3", "Something else", 999)
        got = albumauto.prealign(files, _release())
        self.assertEqual(got[:15], [*files[:6], None, *files[7:]])
        self.assertEqual(got[15:], [files[6]])

    def test_all_songs_in_one_folder_are_assigned_as_before(self):
        files = _files(folders=dict.fromkeys("123", "all"))
        got = albumauto.initial_align(files, _release())
        self.assertEqual(sorted(map(id, got)), sorted(map(id, files)))
        self.assertEqual([albumauto._first(t, "TITLE") for t in got],
                         [title for d in "123" for title, _length in DISCS[d]])

    def test_bonus_songs_in_the_folder_of_the_first_disc_find_the_second(self):
        album = _release("12")
        album.fields["TITLE"][SIZE:] = ["Moon", "Sun", "Star", "Sky", "Sea"]
        files = _files("1") + [_track("1", "106 - Moon.mp3", "Moon", 316)]
        self.assertEqual(albumauto.prealign(files, album)[:6], files)


class NumberedFolderTests(unittest.TestCase):
    @staticmethod
    def _t(folder, album="Album"):
        return _track(folder, "01.mp3", "Song", 200, album)

    def test_folders_1_2_3_are_one_album(self):
        files = [self._t(d) for d in ("1", "2", "3")]
        self.assertEqual(albumauto.group_albums(files), [files])
        self.assertEqual(albumauto.album_folder(files), os.path.dirname(files[0].folder))
        files = [self._t(d) for d in ("01", "02")]
        self.assertEqual(albumauto.group_albums(files), [files])

    def test_punctuation_in_the_album_name_does_not_split_them(self):
        files = [self._t("1", "Still Here"), self._t("2", "Still... Here")]
        self.assertEqual(albumauto.group_albums(files), [files])

    def test_albums_named_with_numbers_stay_apart(self):
        a, b = self._t("1", "1"), self._t("2", "2")
        self.assertEqual(albumauto.group_albums([a, b]), [[a], [b]])
        a, b = self._t("1", ""), self._t("2", "")
        self.assertEqual(albumauto.group_albums([a, b]), [[a], [b]])

    def test_numbers_with_a_gap_stay_apart(self):
        for names in (("1", "3"), ("2", "3"), ("1", "2001"), ("1", "Live")):
            a, b = (self._t(n) for n in names)
            self.assertEqual(albumauto.group_albums([a, b]), [[a], [b]], names)

    def test_one_folder_alone_stands_for_itself(self):
        a = self._t("1")
        self.assertEqual(albumauto.group_albums([a]), [[a]])
        self.assertEqual(albumauto.album_folder([a]), a.folder)


class RenamedNumberedFoldersTests(unittest.TestCase):
    """The new album goes next to the old one, not into it, and the old one goes away."""
    SCHEME = ["album", namescheme.FOLDER, "disc", "track"]

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.temp = os.path.join(d.name, "a", "b", "Temp")

    def _files(self, *folders, album="New", root="Old"):
        out = []
        for folder in folders:
            path = os.path.join(self.temp, root, folder, "01.mp3")
            os.makedirs(os.path.dirname(path))
            for name in (path, os.path.join(os.path.dirname(path), "cover.jpg")):
                open(name, "wb").close()
            t = Track(path)
            for k, v in (("ALBUM", album), ("DISCNUMBER", folder), ("TRACK", "1")):
                t.set(k, v)
            out.append(t)
        return out

    def _targets(self, tracks, among=None):
        return [os.path.relpath(os.path.dirname(new), self.temp)
                for _t, new in namescheme.plan(tracks, self.SCHEME, None, among=among)]

    def _emptied(self, tracks):
        """The old folders that go after all files moved."""
        discs = albumauto.numbered_discs(tracks)
        moves = namescheme.plan(tracks, self.SCHEME, None)
        for t, _new in moves:
            os.remove(t.path)
        return [os.path.relpath(f, self.temp)
                for f in convert.emptied_album_folders([(t.path, new) for t, new in moves], discs)]

    def test_the_new_album_goes_next_to_the_old_one(self):
        self.assertEqual(self._targets(self._files("1", "2")), ["New", "New"])

    def test_one_disc_picked_from_the_list_goes_there_too(self):
        files = self._files("1", "2")
        self.assertEqual(self._targets(files[:1], among=files), ["New"])

    def test_the_whole_old_album_goes_away(self):
        self.assertEqual(self._emptied(self._files("1", "2")), ["Old"])

    def test_another_album_beside_them_keeps_the_parent(self):
        files = self._files("1", "2")
        self._files("Live", album="Other")
        self.assertEqual(self._targets(files), [os.path.join("Old", "New")] * 2)
        self.assertEqual(sorted(self._emptied(files)), [os.path.join("Old", "1"), os.path.join("Old", "2")])

    def test_albums_called_by_numbers_stay_beside_each_other(self):
        files = self._files("1", album="1") + self._files("2", album="2")
        self.assertEqual(self._targets(files), [os.path.join("Old", "1"), os.path.join("Old", "2")])

    def test_leftovers_go_when_the_album_keeps_its_folder(self):
        files = self._files("1", "2", album="Old")
        discs = albumauto.numbered_discs(files)
        moves = []
        for t, new in namescheme.plan(files, self.SCHEME, None):
            moves.append((t.path, new))
            os.replace(t.path, new)
        left = convert.leftovers_in_renamed_albums(moves, discs)
        self.assertEqual(sorted(os.path.relpath(f, self.temp) for f in left),
                         [os.path.join("Old", "1"), os.path.join("Old", "2")])


if __name__ == "__main__":
    unittest.main()
