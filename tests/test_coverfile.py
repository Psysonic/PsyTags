"""The cover as an image file in the album folder after renaming."""
import os
import tempfile
import unittest
from types import SimpleNamespace as NS
from unittest import mock

from psytags import config, coverfile, namescheme
from psytags.tags import Cover


def track(path, *covers):
    return NS(path=path, data=NS(covers=list(covers)))


class CoverFileTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.album = os.path.join(self.dir.name, "Band - (2001) - Album")
        os.makedirs(self.album)

    def test_the_front_cover_wins(self):
        back, front = Cover(b"back", type=4), Cover(b"front", type=3)
        self.assertIs(coverfile.front_cover([track("a", back), track("b", front)]), front)
        self.assertIs(coverfile.front_cover([track("a", back)]), back)
        self.assertIsNone(coverfile.front_cover([track("a")]))

    def test_written_once_per_album_with_its_type(self):
        tracks = [track(os.path.join(self.album, f"{n}.mp3"), Cover(b"\x89PNG..", "image/png")) for n in (1, 2)]
        written = coverfile.write_album_covers(tracks)
        self.assertEqual(written, [os.path.join(self.album, "cover.png")])
        with open(written[0], "rb") as f:
            self.assertEqual(f.read(), b"\x89PNG..")

    def test_an_existing_cover_file_stays(self):
        with open(os.path.join(self.album, "Folder.jpg"), "wb") as f:
            f.write(b"mine")
        tracks = [track(os.path.join(self.album, "1.mp3"), Cover(b"new"))]
        self.assertEqual(coverfile.write_album_covers(tracks), [])
        self.assertFalse(os.path.exists(os.path.join(self.album, "cover.jpg")))

    def test_no_cover_no_file(self):
        self.assertEqual(coverfile.write_album_covers([track(os.path.join(self.album, "1.mp3"))]), [])

    def test_each_album_folder_gets_its_own(self):
        other = os.path.join(self.dir.name, "Band - (2002) - Other")
        os.makedirs(other)
        tracks = [track(os.path.join(self.album, "1.mp3"), Cover(b"a")),
                  track(os.path.join(other, "1.mp3"), Cover(b"b"))]
        self.assertEqual(sorted(coverfile.write_album_covers(tracks)),
                         sorted([os.path.join(self.album, "cover.jpg"), os.path.join(other, "cover.jpg")]))


class SettingTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        patcher = mock.patch.object(config, "config_dir", lambda: d.name)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_off_by_default_and_remembered(self):
        self.assertFalse(namescheme.cover_file_enabled())
        namescheme.set_cover_file(True)
        self.assertTrue(namescheme.cover_file_enabled())


if __name__ == "__main__":
    unittest.main()
