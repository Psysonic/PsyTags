"""A network share can refuse to open a file for a moment (macOS over NFS: errno 72)."""
import builtins
import os
import tempfile
import unittest
from unittest import mock

from psytags import tags

from fake_library import write_mp3


class RefusedOpenTest(unittest.TestCase):
    def _run(self, errors):
        calls = []

        def action():
            calls.append(1)
            if errors:
                try:
                    raise errors.pop(0)
                except OSError as e:
                    raise ValueError("wrapped, as mutagen does") from e
            return "done"
        with mock.patch.object(tags.time, "sleep"), mock.patch.object(tags, "_PASSING", {72}):
            try:
                return tags._again(action, "x.mp3"), len(calls)
            except ValueError:
                return "failed", len(calls)

    def test_a_refused_open_is_tried_again(self):
        self.assertEqual(self._run([OSError(72, "RPC struct is bad", "x.mp3")]), ("done", 2))

    def test_it_gives_up_after_three_tries(self):
        self.assertEqual(self._run([OSError(72, "bad", "x.mp3") for _ in range(5)]), ("failed", 3))

    def test_an_error_in_the_middle_of_writing_is_not_repeated(self):
        self.assertEqual(self._run([OSError(72, "bad")]), ("failed", 1))       # no file name: not open()

    def test_other_reasons_are_not_repeated(self):
        self.assertEqual(self._run([PermissionError(13, "denied", "x.mp3")]), ("failed", 1))

    def test_a_file_refused_once_is_still_written(self):
        with tempfile.TemporaryDirectory() as folder:
            path = write_mp3(os.path.join(folder, "Song.mp3"), TITLE="Old")
            real, refused = builtins.open, []

            def flaky(file, mode="r", *args, **kwargs):
                if str(file) == path and "+" in mode and not refused:
                    refused.append(1)
                    raise OSError(72, "RPC struct is bad", file)
                return real(file, mode, *args, **kwargs)
            with mock.patch.object(tags, "_PASSING", {72}), mock.patch.object(tags.time, "sleep"), \
                    mock.patch("builtins.open", flaky):
                tags.write(path, {"TITLE": ["New"]}, None)
            self.assertEqual(refused, [1])
            self.assertEqual(tags.read(path).fields.get("TITLE"), ["New"])


if __name__ == "__main__":
    unittest.main()
