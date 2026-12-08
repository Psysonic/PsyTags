"""Cue sheets after renaming: the FILE lines name the new file names, and on request albums
without one get a sheet written from their tags.

Only the names in FILE lines change; every other byte, the line endings and the encoding stay
as they are. Many cue sheets are not UTF-8 but the Windows code page; if a new name cannot be
written in the sheet's encoding, the sheet is left alone.
"""
from __future__ import annotations

import os
import re

from . import longpath

_FILE = re.compile(r'^(?P<head>\s*FILE\s+)(?:"(?P<quoted>[^"]*)"|(?P<bare>\S+))(?P<tail>.*?)(?P<end>\r?\n?)$',
                   re.IGNORECASE)
_BOM = b"\xef\xbb\xbf"


def _key(path: str) -> str:
    return os.path.normcase(os.path.normpath(path))


def _decode(data: bytes) -> tuple[str, str]:
    if data.startswith(_BOM):
        return data[len(_BOM):].decode("utf-8"), "utf-8-sig"
    try:
        return data.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="strict"), "cp1252"


def rewrite_text(text: str, renames: dict[str, str], old_folder: str, new_folder: str) -> str:
    """``text`` with every FILE line that names a renamed file (``renames``: old path in
    normcase -> new path) pointing at the new name, relative to ``new_folder``."""
    out = []
    for line in text.splitlines(keepends=True):
        m = _FILE.match(line)
        if m:
            name = m.group("quoted") if m.group("quoted") is not None else m.group("bare")
            new = renames.get(_key(os.path.join(old_folder, name)))
            if new is not None:
                rel = os.path.relpath(new, new_folder)
                line = f'{m.group("head")}"{rel}"{m.group("tail")}{m.group("end")}'
        out.append(line)
    return "".join(out)


def rewrite(path: str, renames: dict[str, str], old_folder: str) -> bool:
    """Rewrite the cue sheet at ``path`` (already in its new place) whose file names were
    relative to ``old_folder``. True if it changed."""
    try:
        with open(longpath.io(path), "rb") as fh:
            data = fh.read()
        text, encoding = _decode(data)
    except (OSError, UnicodeDecodeError):
        return False
    new = rewrite_text(text, renames, old_folder, os.path.dirname(path))
    if new == text:
        return False
    try:
        encoded = new.encode(encoding)
    except UnicodeEncodeError:
        return False
    try:
        with open(longpath.io(path), "wb") as fh:
            fh.write(encoded)
    except OSError:
        return False
    return True


# -- new cue sheets ------------------------------------------------------------
def _quoted(value: str) -> str:
    return '"' + value.replace('"', "'") + '"'


def _first(track, name: str) -> str:
    values = track.get(name)
    return values[0].strip() if values else ""


def build(tracks: list, folder: str) -> str:
    """A cue sheet for the files of one disc, from their tags: one FILE per track, each with
    its own index at the start. The CD's own gaps are not known from the files."""
    head = tracks[0]
    album_artist = _first(head, "ALBUMARTIST") or _first(head, "ARTIST")
    lines = []
    for name, field in (("GENRE", "GENRE"), ("DATE", "YEAR")):
        value = _first(head, field)
        if value:
            lines.append(f"REM {name} {_quoted(value)}")
    if album_artist:
        lines.append(f"PERFORMER {_quoted(album_artist)}")
    if _first(head, "ALBUM"):
        lines.append(f"TITLE {_quoted(_first(head, 'ALBUM'))}")
    for n, t in enumerate(tracks, 1):
        kind = "MP3" if t.path.lower().endswith(".mp3") else "WAVE"
        lines.append(f"FILE {_quoted(os.path.relpath(t.path, folder))} {kind}")
        lines.append(f"  TRACK {n:02d} AUDIO")
        if _first(t, "TITLE"):
            lines.append(f"    TITLE {_quoted(_first(t, 'TITLE'))}")
        if _first(t, "ARTIST"):
            lines.append(f"    PERFORMER {_quoted(_first(t, 'ARTIST'))}")
        lines.append("    INDEX 01 00:00:00")
    return "\r\n".join(lines) + "\r\n"


def _file_name(tracks: list, disc: int | None) -> str:
    from .convert import FILENAME_REPLACEMENTS
    album = _first(tracks[0], "ALBUM") or os.path.basename(os.path.dirname(tracks[0].path))
    for bad, good in FILENAME_REPLACEMENTS.items():
        album = album.replace(bad, good)
    album = album.strip().rstrip(". ") or "album"
    return f"{album} (CD {disc}).cue" if disc else f"{album}.cue"


def write_missing(albums: list[list]) -> list[str]:
    """For every album whose folder holds no cue sheet yet, write one per disc (UTF-8 with a
    byte order mark, as rippers do). Returns the sheets written."""
    from .albummerge import disc
    from .albumorder import sort_key
    written = []
    for album in albums:
        folder = os.path.dirname(album[0].path)
        tracks = sorted((t for t in album if os.path.dirname(t.path) == folder), key=sort_key)
        try:
            if any(n.lower().endswith(".cue") for n in os.listdir(longpath.io(folder))):
                continue
        except OSError:
            continue
        discs = sorted({disc(t) for t in tracks})
        for d in discs:
            part = [t for t in tracks if disc(t) == d]
            path = os.path.join(folder, _file_name(part, d if len(discs) > 1 else None))
            try:
                with open(longpath.io(path), "wb") as fh:
                    fh.write(_BOM + build(part, folder).encode("utf-8"))
            except OSError:
                continue
            written.append(path)
    return written
