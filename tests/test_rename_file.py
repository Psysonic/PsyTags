"""Renaming a file: a clear message when the name is taken, and never a second copy."""
import errno
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

from psytags import convert


class RenameFileTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = d.name
        self.src = os.path.join(self.dir, "20 - Song.mp3")
        with open(self.src, "wb") as f:
            f.write(b"sound")
        self.dst = os.path.join(self.dir, "new", "18 - Song.mp3")
        self.track = SimpleNamespace(path=self.src)

    def _files(self):
        return sorted(os.path.relpath(os.path.join(r, f), self.dir) for r, _d, fs in os.walk(self.dir) for f in fs)

    def test_a_file_is_renamed(self):
        convert.rename(self.track, self.dst)
        self.assertEqual(self.track.path, self.dst)
        self.assertEqual(self._files(), [os.path.join("new", "18 - Song.mp3")])

    def test_a_taken_name_says_so(self):
        os.makedirs(os.path.dirname(self.dst))
        open(self.dst, "wb").close()
        with self.assertRaises(convert.RenameError) as caught:
            convert.rename(self.track, self.dst)
        self.assertEqual(str(caught.exception), "Eine Datei mit diesem Namen gibt es schon: 18 - Song.mp3")
        self.assertEqual(self.track.path, self.src)

    def test_a_file_in_use_stays_without_a_copy(self):
        # A file another program holds cannot be renamed; copying it would leave it twice.
        busy = OSError(errno.EBUSY, "Device or resource busy")
        with mock.patch.object(convert.os, "rename", side_effect=busy):
            with self.assertRaises(convert.RenameError) as caught:
                convert.rename(self.track, self.dst)
        self.assertIn("in einem anderen Programm geöffnet", str(caught.exception))
        self.assertEqual(self._files(), ["20 - Song.mp3"])
        self.assertEqual(self.track.path, self.src)

    def test_to_another_drive_it_is_copied_and_the_original_goes(self):
        with mock.patch.object(convert.os, "rename", side_effect=OSError(errno.EXDEV, "other drive")):
            convert.rename(self.track, self.dst)
        self.assertEqual(self._files(), [os.path.join("new", "18 - Song.mp3")])

    def test_to_another_drive_an_original_in_use_keeps_no_copy(self):
        real_remove = os.remove

        def remove(path):
            if path == self.src:
                raise PermissionError(errno.EACCES, "in use")
            real_remove(path)

        with mock.patch.object(convert.os, "rename", side_effect=OSError(errno.EXDEV, "other drive")), \
                mock.patch.object(convert.os, "remove", side_effect=remove):
            with self.assertRaises(convert.RenameError):
                convert.rename(self.track, self.dst)
        self.assertEqual(self._files(), ["20 - Song.mp3"])
        self.assertEqual(self.track.path, self.src)


class ReasonTests(unittest.TestCase):
    """Reasons in words, without error codes or paths."""

    def test_reasons(self):
        cases = [
            (OSError(errno.EBUSY, "busy"), "in einem anderen Programm geöffnet"),
            (FileNotFoundError(errno.ENOENT, "gone"), "gibt es nicht mehr"),
            (PermissionError(errno.EACCES, "denied"), "Kein Zugriff"),
            (OSError(errno.ENOSPC, "full"), "kein Platz"),
            (OSError(errno.ENAMETOOLONG, "long"), "zu lang"),
        ]
        for error, words in cases:
            with self.subTest(error=error):
                self.assertIn(words, convert.why_not(error))

    @unittest.skipUnless(sys.platform == "win32", "Windows error numbers")
    def test_a_file_another_program_holds_on_windows(self):
        held = OSError(None, "used by another process", None, 32)
        self.assertIn("in einem anderen Programm geöffnet", convert.why_not(held))

    def test_anything_else_keeps_the_systems_words_without_numbers(self):
        self.assertEqual(convert.why_not(OSError(errno.EIO, "Input/output error")), "Input/output error")


if __name__ == "__main__":
    unittest.main()
