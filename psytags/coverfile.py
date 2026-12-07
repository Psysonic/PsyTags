"""The cover as an image file next to the music: ``cover.jpg`` (or ``cover.png``) in the album
folder, written after renaming. Players and servers that read folder images find it there; the
cover in the tags stays as it is. An image file the folder already has is never replaced."""
from __future__ import annotations

import os

from . import longpath

NAMES = ("cover", "folder", "front", "albumart")      # files players take as the album image
EXTENSIONS = (".jpg", ".jpeg", ".png")
FRONT = 3


def front_cover(tracks):
    """The front cover of an album, else its first picture; None without any."""
    covers = [c for t in tracks for c in t.data.covers]
    return next((c for c in covers if c.type == FRONT), covers[0] if covers else None)


def file_name(cover) -> str:
    return "cover.png" if cover.mime == "image/png" else "cover.jpg"


def has_cover_file(folder: str) -> bool:
    try:
        names = os.listdir(longpath.io(folder))
    except OSError:
        return True                          # a folder we cannot read gets nothing written
    for name in names:
        stem, ext = os.path.splitext(name.lower())
        if stem in NAMES and ext in EXTENSIONS:
            return True
    return False


def write_album_covers(tracks) -> list[str]:
    """One cover file per album folder the tracks are in; returns the files written."""
    folders: dict[str, list] = {}
    for t in tracks:
        folders.setdefault(os.path.dirname(t.path), []).append(t)
    written = []
    for folder, members in folders.items():
        cover = front_cover(members)
        if cover is None or has_cover_file(folder):
            continue
        path = os.path.join(folder, file_name(cover))
        try:
            with open(longpath.io(path), "wb") as f:
                f.write(cover.data)
        except OSError:
            continue
        written.append(path)
    return written
