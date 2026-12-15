"""Target paths and renames, without UI."""
from __future__ import annotations

import errno
import os
import pathlib
import re
import sys

from . import longpath
from .albumorder import album_root, is_disc_folder
from .i18n import tr

# What happens to characters in tag values that a file name cannot hold.
# "/" is dropped: DISCNUMBER "01/01" -> "0101", "AC/DC" -> "ACDC".
FILENAME_REPLACEMENTS = {"\\": "-", "/": "", ":": "-", "*": "", "?": "", '"': "''",
                         "<": "", ">": "", "|": ""}

# The folder that was opened; previews show target paths relative to it. Set by the UI.
working_dir = ""


WINDOWS_PATH_LIMIT = 259                  # MAX_PATH without its terminator
LINUX_NAME_LIMIT = 255                    # bytes of one file or folder name
_GUESTS = re.compile(r"\s+(feat\.?|ft\.?|featuring)\s.*?(?=\s+-\s|$)", re.IGNORECASE)


def _parent_is_album(disc_folder: str, old_folders=frozenset(), discs=frozenset()) -> bool:
    """A disc folder (CD2) belongs to the folder above it only if that holds no other album:
    no folder beside it that is not a disc folder and has audio, or had it before the files
    moved (``old_folders``, in normcase)."""
    parent = os.path.dirname(disc_folder)
    try:
        names = os.listdir(parent)
    except OSError:
        return True
    for name in names:
        path = os.path.join(parent, name)
        if os.path.isdir(path) and not is_disc_folder(path) and path not in discs and \
                (os.path.normcase(os.path.normpath(path)) in old_folders or _has_audio(path)):
            return False
    return True


def album_home(folder: str, old_folders=frozenset(), discs=frozenset()) -> str:
    """The folder that stands for the album: its album folder, or the folder around it when
    that only wraps the album, as an unpacked archive does (Temp/X/X/<files>): a folder of the
    same name with nothing else in it. A folder named like the artist is no wrapper. A disc
    folder lying beside other albums stands for itself. ``discs``: folders named only 1, 2, 3
    that are the discs of one album (``albumauto.numbered_discs``); their names do not tell."""
    home = _root(folder, discs)
    if home != folder and not _parent_is_album(folder, old_folders, discs):
        home = folder
    while len(pathlib.PurePath(home).parts) > 3:
        parent = os.path.dirname(home)
        try:
            names = os.listdir(parent)
        except OSError:
            break
        if names != [os.path.basename(home)] or \
                os.path.basename(parent).casefold() != os.path.basename(home).casefold():
            break
        home = parent
    return home


def _root(folder: str, discs) -> str:
    return os.path.dirname(folder) if folder in discs else album_root(folder)


def place(track, parts: list[str], base: str = "", discs=frozenset()) -> str:
    """Absolute target for name parts (folders, then the file name); the extension is kept.
    With folders the new album goes next to the old one, which then goes away; with ``base``
    (the target folder of the user) everything goes there instead. ``discs``: see ``album_home``."""
    parts = [p.strip().rstrip(". ") or "_" for p in parts if p.strip()]
    if not parts:
        return track.path
    rel = os.path.join(*parts) + os.path.splitext(track.path)[1]
    home = base or (os.path.dirname(album_home(track.folder, discs=discs)) if len(parts) > 1 else track.folder)
    target = os.path.normpath(os.path.join(home, rel))
    return fit_path(target) if sys.platform == "win32" else fit_names(target)


def fit_path(path: str, limit: int = WINDOWS_PATH_LIMIT) -> str:
    """Shorten a file name that would make the path too long for Windows: guest artists
    ("feat. X") go first, then the end of the name. Folders and tags stay as they are."""
    if len(path) <= limit:
        return path
    folder, name = os.path.split(path)
    stem, ext = os.path.splitext(name)
    stem = _GUESTS.sub("", stem)
    room = limit - len(folder) - 1 - len(ext)
    if len(stem) > room > 0:
        stem = stem[:room].rstrip(" .-")
    return os.path.join(folder, stem + ext)


def _cut_bytes(text: str, limit: int) -> str:
    """At most ``limit`` bytes of UTF-8, never half a character."""
    return text.encode("utf-8")[:limit].decode("utf-8", "ignore").rstrip(" .-")


def fit_names(path: str, limit: int = LINUX_NAME_LIMIT) -> str:
    """Linux limits every single name, in bytes: too long folders are cut, in a file name
    guest artists go first and then the end of the name."""
    folder, name = os.path.split(path)
    stem, ext = os.path.splitext(name)
    if len(name.encode("utf-8")) > limit:
        stem = _GUESTS.sub("", stem)
        stem = _cut_bytes(stem, limit - len(ext.encode("utf-8")))
    parts = [_cut_bytes(p, limit) if len(p.encode("utf-8")) > limit else p for p in folder.split(os.sep)]
    return os.path.join(os.sep.join(parts), stem + ext)


def _has_audio(folder: str) -> bool:
    from .tags import is_audio_name
    return any(is_audio_name(name) for _root, _dirs, names in os.walk(folder) for name in names)


def _is_inside(path: str, folder: str) -> bool:
    return os.path.normcase(os.path.normpath(path)).startswith(os.path.normcase(os.path.normpath(folder)) + os.sep)


def emptied_album_folders(moves: list[tuple[str, str]], discs=frozenset()) -> list[str]:
    """Album folders no longer needed after ``moves`` (old path, new path): no file went into
    them and no audio file is left anywhere below them. Other leftovers do not count.
    ``discs``: see ``album_home``, as it was before the files moved."""
    moved = [(old, new) for old, new in moves if os.path.normcase(old) != os.path.normcase(new)]
    old_folders = frozenset(os.path.normcase(os.path.normpath(os.path.dirname(old))) for old, _new in moved)
    targets: dict[str, list[str]] = {}
    for old, new in moved:
        targets.setdefault(album_home(os.path.dirname(old), old_folders, discs), []).append(new)
    return [root for root, news in targets.items()
            if len(pathlib.PurePath(root).parts) > 2                       # never a drive or a top folder
            and not any(_is_inside(new, root) for new in news) and not _has_audio(root)]


def remove_empty_folders(folders: list[str], stop: str = "") -> list[str]:
    """Delete each of ``folders`` that is empty, then every parent left empty by that, up to but
    not including ``stop`` (the folder the user opened). Without ``stop`` only the folders
    themselves go. Empty folders need no recycle bin, which network drives often lack.
    Returns what was removed."""
    removed: list[str] = []
    for folder in folders:
        current = os.path.normpath(folder)
        while len(pathlib.PurePath(current).parts) > 2:              # never a drive or a top folder
            from . import trash
            trash.drop_if_only_system_files(current)                 # .DS_Store alone keeps no folder
            try:
                if os.listdir(current):
                    break
                os.rmdir(current)
            except OSError:
                break
            removed.append(current)
            parent = os.path.dirname(current)
            if not stop or not _is_inside(parent, stop):
                break
            current = parent
    return removed


def _is_audio(name: str) -> bool:
    from .tags import is_audio_name
    return is_audio_name(name)


def _junk_in(folder: str) -> list[str]:
    """Everything below ``folder`` that is not audio; a subfolder without audio counts as one."""
    out: list[str] = []
    for name in os.listdir(folder):
        path = os.path.join(folder, name)
        if os.path.isdir(path):
            out += _junk_in(path) if _has_audio(path) else [path]
        elif not _is_audio(name):
            out.append(path)
    return out


def leftovers_in_renamed_albums(moves: list[tuple[str, str]], discs=frozenset()) -> list[str]:
    """Albums that stayed in their folder (same name, or only the case differs): what is left
    beside the audio files (images, cue sheets, ...). Skipped if the folder holds other audio."""
    news: dict[str, set[str]] = {}
    for old, new in moves:
        news.setdefault(_root(os.path.dirname(old), discs), set()).add(os.path.normcase(os.path.normpath(new)))
    out: list[str] = []
    for root, targets in news.items():
        if not os.path.isdir(root) or len(pathlib.PurePath(root).parts) <= 2:
            continue
        here = os.path.normcase(os.path.normpath(root)) + os.sep
        audio = {os.path.normcase(os.path.normpath(os.path.join(d, n)))
                 for d, _dirs, names in os.walk(root) for n in names if _is_audio(n)}
        if all(t.startswith(here) for t in targets) and audio == targets:
            out += _junk_in(root)
    return out


# Files of a rip that belong to the album: cue sheets and the ripper's log
RIP_FILES = (".cue", ".log")


def _free_name(path: str) -> str:
    """``path``, or "name (2).ext" and so on if it exists already."""
    stem, ext = os.path.splitext(path)
    n = 1
    while os.path.exists(longpath.io(path)):
        n += 1
        path = f"{stem} ({n}){ext}"
    return path


def carry_rip_files(moves: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Move the cue sheets and logs of every folder files left (old path, new path) into the
    folder most of those files went to; a name that is taken there gets a number. Cue sheets,
    moved or not, then name the new file names. Logs are never changed: rippers sign them.
    Returns the moves done; a file that cannot move stays where it is."""
    import shutil
    from . import cuesheet
    renames = {os.path.normcase(os.path.normpath(old)): new for old, new in moves if old != new}
    homes: dict[str, dict[str, int]] = {}
    for old, new in moves:
        if old == new:
            continue
        count = homes.setdefault(os.path.dirname(old), {})
        count[os.path.dirname(new)] = count.get(os.path.dirname(new), 0) + 1
    done = []
    for src, targets in homes.items():
        dst = max(targets, key=targets.get)
        same = os.path.normcase(os.path.normpath(src)) == os.path.normcase(os.path.normpath(dst))
        try:
            names = sorted(os.listdir(longpath.io(src)))
        except OSError:
            continue
        for name in names:
            path = os.path.join(src, name)
            ext = os.path.splitext(name)[1].lower()
            if ext not in RIP_FILES or not os.path.isfile(longpath.io(path)):
                continue
            target = path
            if not same:
                target = _free_name(os.path.join(dst, name))
                try:
                    shutil.move(longpath.io(path), longpath.io(target))
                except OSError:
                    continue
                done.append((path, target))
            if ext == ".cue":
                cuesheet.rewrite(target, renames, src)
    return done


def fix_folder_case(moves: list[tuple[str, str]]) -> None:
    """Windows keeps an existing folder's spelling: "Rise Of" must become "Rise of" by hand.
    Elsewhere the two are different folders, and nothing must be touched."""
    if sys.platform != "win32":
        return
    for folder in {os.path.dirname(new) for _old, new in moves}:
        parent, name = os.path.split(folder)
        try:
            actual = next((n for n in os.listdir(parent) if n.lower() == name.lower()), name)
            if actual != name:
                os.rename(os.path.join(parent, actual), folder + ".psytags-tmp")
                os.rename(folder + ".psytags-tmp", folder)
        except OSError:
            continue                                # the spelling is not worth an error


def display_path(new: str, track) -> str:
    """Target path for previews: relative to the working directory or the file's folder."""
    for base in (working_dir, os.path.dirname(album_home(track.folder)), track.folder):
        try:
            rel = os.path.relpath(new, base) if base else ""
        except ValueError:                               # other drive
            continue
        if rel and not rel.startswith(".."):
            return rel
    return new


class RenameError(OSError):
    """A rename that failed, with a reason a person understands."""


def why_not(e: OSError) -> str:
    """The reason a file operation failed, in words instead of error codes."""
    win = getattr(e, "winerror", None)
    if win in (32, 33) or e.errno in (errno.EBUSY, errno.ETXTBSY):
        return tr("Die Datei ist gerade in einem anderen Programm geöffnet. Schließen Sie es und versuchen Sie es noch einmal.")
    if isinstance(e, FileNotFoundError):
        return tr("Die Datei gibt es nicht mehr.")
    if isinstance(e, PermissionError):
        return tr("Kein Zugriff: Die Datei ist schreibgeschützt, oder Ihnen fehlen die Rechte für den Ordner.")
    if e.errno == errno.ENOSPC or win == 112:
        return tr("Auf dem Laufwerk ist kein Platz mehr.")
    if e.errno == errno.ENAMETOOLONG or win == 206:
        return tr("Der neue Name ist zu lang.")
    return e.strerror or str(e)


def rename(track, new_path: str) -> str:
    """Rename a file (creating folders as needed). Returns the old path. Raises RenameError
    with a readable reason; the file then stays where it was."""
    import shutil
    old = track.path
    if new_path == old:
        return old
    src, dst = longpath.io(old), longpath.io(new_path)
    # On case-insensitive file systems (Windows) the target "exists" when only the
    # case changes; that is the same file and must still be renamed.
    if os.path.exists(dst) and not _same_file(dst, src):
        raise RenameError(tr("Eine Datei mit diesem Namen gibt es schon: {1}", os.path.basename(new_path)))
    try:
        os.makedirs(longpath.io(os.path.dirname(new_path)), exist_ok=True)
        try:
            os.rename(src, dst)
        except OSError as e:
            if e.errno != errno.EXDEV:              # in use, no access, ...: the file stays where it is
                raise
            # Another drive: copy, then remove the original. If that fails (the file is in use),
            # the copy goes again, so no second file is left behind.
            shutil.copy2(src, dst)
            try:
                os.remove(src)
            except OSError:
                os.remove(dst)
                raise
    except RenameError:
        raise
    except OSError as e:
        raise RenameError(why_not(e)) from e
    track.path = new_path
    return old


def _same_file(a: str, b: str) -> bool:
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False
