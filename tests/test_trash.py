import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

from PySide6.QtCore import QFile

from psytags import trash


def _fake_qt(fail_files=()):
    """Qt as it behaves on Linux for a drive other than the home folder: files move, folders don't."""
    def move(path):
        if os.path.isdir(path) or os.path.basename(path) in fail_files:
            return False
        os.remove(path)
        return True
    return mock.patch.object(trash.QFile, "moveToTrash", side_effect=move)


class MoveToTrashTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.album = os.path.join(self.tmp, "Album")
        os.makedirs(os.path.join(self.album, "Scans"))
        for name in ("cover.jpg", os.path.join("Scans", "back.jpg"), "album.cue"):
            with open(os.path.join(self.album, name), "wb") as f:
                f.write(b"x")

    def test_a_folder_qt_cannot_move_is_emptied_into_the_trash_and_removed(self):
        with _fake_qt():
            self.assertTrue(trash.move_to_trash(self.album))
        self.assertFalse(os.path.exists(self.album))

    def test_a_folder_stays_when_one_of_its_files_cannot_go(self):
        with _fake_qt(fail_files=("album.cue",)):
            self.assertFalse(trash.move_to_trash(self.album))
        self.assertTrue(os.path.exists(os.path.join(self.album, "album.cue")))

    def test_a_file_qt_cannot_move_is_reported(self):
        path = os.path.join(self.album, "album.cue")
        with _fake_qt(fail_files=("album.cue",)):
            self.assertFalse(trash.move_to_trash(path))
        self.assertTrue(os.path.exists(path))


def _other_drive():
    """A writable folder on another file system than the temp folder, or None."""
    if not sys.platform.startswith("linux") or not os.path.isdir("/dev/shm"):
        return None
    if os.stat("/dev/shm").st_dev == os.stat(tempfile.gettempdir()).st_dev:
        return None
    return "/dev/shm" if os.access("/dev/shm", os.W_OK) else None


@unittest.skipUnless(_other_drive(), "needs Linux with /dev/shm on its own file system")
class OtherDriveTests(unittest.TestCase):
    """The real Qt on Linux: the home trash lives in the temp folder, the album on /dev/shm."""

    def setUp(self):
        home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, home, True)
        patcher = mock.patch.dict(os.environ, {"XDG_DATA_HOME": home})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.drive_trash = os.path.join(_other_drive(), f".Trash-{os.getuid()}")
        had_trash = os.path.exists(self.drive_trash)
        self.addCleanup(lambda: had_trash or shutil.rmtree(self.drive_trash, True))
        self.root = tempfile.mkdtemp(dir=_other_drive())
        self.addCleanup(shutil.rmtree, self.root, True)
        self.album = os.path.join(self.root, "Album")
        os.makedirs(self.album)
        with open(os.path.join(self.album, "cover.jpg"), "wb") as f:
            f.write(b"x")

    def test_qt_alone_cannot_move_the_folder(self):
        # The reason for trash.move_to_trash; once this fails, Qt moves such folders itself.
        self.assertFalse(QFile.moveToTrash(self.album))
        self.assertTrue(os.path.isdir(self.album))

    def test_the_folder_goes_to_the_trash(self):
        self.assertTrue(trash.move_to_trash(self.album))
        self.assertFalse(os.path.exists(self.album))
        self.assertIn("cover.jpg", os.listdir(os.path.join(self.drive_trash, "files")))


if __name__ == "__main__":
    unittest.main()
