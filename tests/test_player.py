"""Playing files: one song and a whole album go to the same player."""
import os
import sys
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from psytags import player

ONE = os.path.join("music", "01.flac")
TWO = os.path.join("music", "02 Ä.mp3")


class PlayTests(unittest.TestCase):
    def setUp(self):
        self.opened, self.like, self.like_works = [], [], True
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for patcher in (mock.patch.object(player, "_open", side_effect=self.opened.append),
                        mock.patch.object(player, "_open_like", side_effect=self._open_like),
                        mock.patch.object(tempfile, "tempdir", folder.name)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def _open_like(self, path, ext):
        with open(path, encoding="utf-8") as fh:
            self.like.append((fh.read().splitlines(), ext))
        return self.like_works

    def test_one_file_opens_directly(self):
        player.play([ONE])
        self.assertEqual((self.opened, self.like), ([ONE], []))

    def test_several_files_go_as_a_playlist_to_the_player_of_the_first(self):
        player.play([ONE, TWO])
        self.assertEqual(self.like, [(["#EXTM3U", ONE, TWO], ".flac")])
        self.assertEqual(self.opened, [])

    def test_without_such_a_player_the_playlist_opens_as_before(self):
        self.like_works = False
        player.play([ONE, TWO])
        self.assertEqual([os.path.splitext(p)[1] for p in self.opened], [".m3u8"])

    def test_nothing_selected_opens_nothing(self):
        player.play([])
        self.assertEqual((self.opened, self.like), ([], []))


class OpenLikeTests(unittest.TestCase):
    def test_other_systems_open_the_playlist_as_before(self):
        with mock.patch.object(sys, "platform", "linux"):
            self.assertFalse(player._open_like("list.m3u8", ".flac"))

    def test_the_class_of_the_music_file_is_used(self):
        with mock.patch.object(sys, "platform", "win32"), \
                mock.patch.object(player, "_file_class", return_value="Player.flac") as kind, \
                mock.patch.object(player, "_open_as", return_value=True) as opened:
            self.assertTrue(player._open_like("list.m3u8", ".flac"))
        kind.assert_called_once_with(".flac")
        opened.assert_called_once_with("list.m3u8", "Player.flac")

    @unittest.skipUnless(sys.platform == "win32", "registry classes exist on Windows only")
    def test_an_unknown_ending_or_class_is_turned_down(self):
        self.assertEqual(player._file_class(".psytags-no-such-type"), "")
        self.assertFalse(player._open_as("list.m3u8", "PsyTags.No.Such.Class"))


if __name__ == "__main__":
    unittest.main()
