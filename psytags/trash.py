"""Moving files and folders to the recycle bin."""
from __future__ import annotations

import os

from PySide6.QtCore import QFile


def move_to_trash(path: str) -> bool:
    """Move ``path`` to the recycle bin; True if it is gone.

    On Linux, Qt moves a folder that lies on another drive than the home folder (a network
    share, a second disk) only if it can rename it into the home trash, which fails across
    drives. Files on such a drive go to the drive's own trash folder. So a folder that does
    not move as a whole is emptied into the trash entry by entry and then removed.
    """
    if QFile.moveToTrash(path):
        return True
    if os.path.islink(path) or not os.path.isdir(path):
        return False
    try:
        names = os.listdir(path)
    except OSError:
        return False
    if not all([move_to_trash(os.path.join(path, n)) for n in names]):
        return False
    try:
        os.rmdir(path)
    except OSError:
        return False
    return True
