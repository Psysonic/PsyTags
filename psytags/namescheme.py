"""Folder and file names built from chips: no format language, nothing to type."""
from __future__ import annotations

import json
import os
import re

from . import config, convert
from .i18n import tr

FOLDER = "/"
DATA = {"albumartist": "Albuminterpret", "year": "Jahr", "album": "Album", "track": "Track",
        "disc": "Disc", "artist": "Interpret", "title": "Titel"}
SEPARATORS = {" - ": "–", "-": "-", "(": "(", ")": ")", "[": "[", "]": "]", " ": "Abstand", "_": "_", ".": "."}
DEFAULT = ["albumartist", " - ", "(", "year", ")", " - ", "album", FOLDER,
           "track", "-", "disc", " - ", "artist", " - ", "title"]
SINGLE_DEFAULT = [t for t in DEFAULT if t not in ("disc", "-")]    # for albums with one CD
MULTI, SINGLE = "multi", "single"

_FIELDS = {"albumartist": ("ALBUMARTIST", "ARTIST"), "year": ("YEAR", "ORIGYEAR"), "album": ("ALBUM",),
           "track": ("TRACK",), "disc": ("DISCNUMBER",), "artist": ("ARTIST", "ALBUMARTIST"), "title": ("TITLE",)}
_CLOSING = {"(": ")", "[": "]"}
_OPENING = set(_CLOSING)
_BRACKETS = _OPENING | set(_CLOSING.values())


def label(token: str) -> str:
    if token == FOLDER:
        return tr("Neuer Ordner")
    if token in DATA:
        return tr(DATA[token])
    return tr(SEPARATORS[token]) if token == " " else SEPARATORS[token]


def value(track, token: str) -> str:
    """The cleaned text of a data chip: characters a file name cannot hold are replaced."""
    values = next((v for v in (track.get(name) for name in _FIELDS[token]) if v), [])
    text = ", ".join(v for v in values if v).strip()
    number = re.match(r"\d+", text) if token == "track" else None     # before "/" goes: "3/10" is 03
    if number:
        return number.group(0).zfill(2)
    for bad, good in convert.FILENAME_REPLACEMENTS.items():
        text = text.replace(bad, good)
    return text[:4] if token == "year" else text.strip()


def _is_sep(part: tuple[bool, str]) -> bool:
    return not part[0]


def _join(tokens: list[str], track) -> str:
    """Values and separators of one folder or file name. Separators in a row stay as built, with
    one space where several meet. Separators around an empty value disappear, so a missing year
    never leaves "()" or a doubled " - " behind."""
    parts: list[tuple[bool, str]] = []
    for token in tokens:
        if token in DATA:
            parts.append((True, value(track, token)))
        elif token not in _BRACKETS and parts and _is_sep(parts[-1]) and parts[-1][1] not in _BRACKETS:
            parts[-1] = (False, re.sub(" +", " ", parts[-1][1] + token))
        else:
            parts.append((False, token))
    keep = [True] * len(parts)
    for i, (is_value, text) in enumerate(parts):
        if is_value and not text:
            keep[i] = False
            if 0 < i < len(parts) - 1 and _CLOSING.get(parts[i - 1][1]) == parts[i + 1][1] \
                    and _is_sep(parts[i - 1]) and _is_sep(parts[i + 1]):
                keep[i - 1] = keep[i + 1] = False
    parts = [p for p, k in zip(parts, keep) if k]
    collapsed: list[tuple[bool, str]] = []
    for part in parts:                                  # of the separators around an empty value the longest stays
        previous = collapsed[-1] if collapsed else None
        if previous and _is_sep(part) and _is_sep(previous) and part[1] not in _BRACKETS and previous[1] not in _BRACKETS:
            if len(part[1]) > len(previous[1]):
                collapsed[-1] = part
        else:
            collapsed.append(part)
    while collapsed and _is_sep(collapsed[0]) and collapsed[0][1] not in _OPENING:
        collapsed.pop(0)
    while collapsed and _is_sep(collapsed[-1]) and collapsed[-1][1] not in _CLOSING.values():
        collapsed.pop()
    if not any(is_value for is_value, _text in collapsed):
        return ""
    return "".join(text for _is_value, text in collapsed)


def segments(track, tokens: list[str]) -> list[str]:
    """Folder names, then the file name; parts without any value are left out."""
    out, current = [], []
    for token in list(tokens) + [FOLDER]:
        if token == FOLDER:
            text = _join(current, track)
            if text:
                out.append(text)
            current = []
        else:
            current.append(token)
    return out


def target_path(track, tokens: list[str], base: str = "", discs=frozenset()) -> str:
    """Where a file goes; ``base`` is the target folder, empty for next to the old album.
    ``discs``: see ``convert.album_home``."""
    return convert.place(track, segments(track, tokens), base, discs)


def is_multi_disc(album: list) -> bool:
    """An album with several CDs: its files have more than one disc number, or one such as
    "1/2" that names more than one CD."""
    discs = set()
    for t in album:
        number, _slash, total = (t.get("DISCNUMBER") or [""])[0].partition("/")
        if total.strip().isdecimal() and int(total) > 1:
            return True
        number = number.strip().lstrip("0")
        if number:
            discs.add(number)
    return len(discs) > 1


def kinds(tracks: list, among: list | None = None) -> dict[int, str]:
    """Track id -> MULTI or SINGLE, decided per album (folder and album name, CD folders together).
    ``among``: the whole file list, so that one CD picked from an album with two still counts as such."""
    from .websources import albumauto
    wanted = {id(t) for t in tracks}
    known = list(among or [])
    listed = {id(t) for t in known}
    out: dict[int, str] = {}
    for album in albumauto.group_albums(known + [t for t in tracks if id(t) not in listed]):
        if not any(id(t) in wanted for t in album):
            continue
        kind = MULTI if is_multi_disc(album) else SINGLE
        out.update({id(t): kind for t in album if id(t) in wanted})
    return out


class _Sample:
    """A made-up file for the preview where no real file is at hand (the options)."""
    album_link = None

    def __init__(self, path: str, **tags: str):
        self.path, self.folder = path, os.path.dirname(path)
        self._tags = tags

    def get(self, name: str) -> list[str]:
        value = self._tags.get(name)
        return [value] if value else []


def samples() -> list:
    """Made-up files: the first song of each CD of an album with two, one of an album with one."""
    music = os.path.join(os.path.expanduser("~"), tr("Musik"))
    tags = {"ALBUMARTIST": tr("Band"), "ARTIST": tr("Band"), "YEAR": "2024", "TITLE": tr("Titel"), "TRACK": "1"}
    double = os.path.join(music, tr("Doppelalbum"))
    return [_Sample(os.path.join(double, "CD1", "01.flac"), ALBUM=tr("Doppelalbum"), DISCNUMBER="1", **tags),
            _Sample(os.path.join(double, "CD2", "01.flac"), ALBUM=tr("Doppelalbum"), DISCNUMBER="2", **tags),
            _Sample(os.path.join(music, tr("Album"), "01.flac"), ALBUM=tr("Album"), DISCNUMBER="1", **tags)]


def plan(tracks: list, multi: list[str], single: list[str] | None, base: str = "",
         among: list | None = None) -> list[tuple]:
    """(track, new path) for every file. With ``single``, albums with one CD use it and albums
    with several use ``multi``; without it ``multi`` is used for all, as before. ``among``: see ``kinds``."""
    from .websources import albumauto
    discs = albumauto.numbered_discs(list(among or []) + list(tracks))
    if single is None:
        return [(t, target_path(t, multi, base, discs)) for t in tracks]
    kind = kinds(tracks, among)
    return [(t, target_path(t, single if kind[id(t)] == SINGLE else multi, base, discs)) for t in tracks]


# ---------------------------------------------------------------------------
# settings

def _key(kind: str) -> str:
    return "rename/scheme_single" if kind == SINGLE else "rename/scheme"


def default(kind: str = MULTI) -> list[str]:
    return list(SINGLE_DEFAULT if kind == SINGLE else DEFAULT)


def load(kind: str = MULTI) -> list[str]:
    raw = config.settings().value(_key(kind), "")
    try:
        tokens = json.loads(raw) if raw else None
    except (TypeError, ValueError):
        tokens = None
    known = set(DATA) | set(SEPARATORS) | {FOLDER}
    if not isinstance(tokens, list) or not tokens or not all(t in known for t in tokens):
        return default(kind)
    return tokens


def save(tokens: list[str], kind: str = MULTI) -> None:
    config.settings().setValue(_key(kind), json.dumps(tokens))


def single_enabled() -> bool:
    """Albums with one CD get a scheme of their own; off: one scheme for all, as before."""
    return config.settings().value("rename/single_on", False) in (True, "true")


def set_single(on: bool) -> None:
    config.settings().setValue("rename/single_on", on)


def cleanup_enabled() -> bool:
    return config.settings().value("rename/cleanup", False) in (True, "true")


def set_cleanup(on: bool) -> None:
    config.settings().setValue("rename/cleanup", on)


def target_folder() -> str:
    """The folder finished albums go to; empty when the box is off."""
    on = config.settings().value("rename/target_on", False) in (True, "true")
    return saved_target_folder() if on else ""


def saved_target_folder() -> str:
    """The folder last chosen, also while the box is off, so ticking it again needs no search."""
    return str(config.settings().value("rename/target_dir", "") or "").strip()


def set_target(on: bool, folder: str) -> None:
    config.settings().setValue("rename/target_on", bool(on and folder.strip()))
    config.settings().setValue("rename/target_dir", folder.strip())


def cover_file_enabled() -> bool:
    """After renaming, put the cover as an image file into each album folder."""
    return config.settings().value("rename/cover_file", False) in (True, "true")


def set_cover_file(on: bool) -> None:
    config.settings().setValue("rename/cover_file", bool(on))


def rip_files_enabled() -> bool:
    """When renaming, point cue sheets at the new names and take them along with the logs."""
    return config.settings().value("rename/rip_files", True) in (True, "true")


def set_rip_files(on: bool) -> None:
    config.settings().setValue("rename/rip_files", bool(on))


def new_cue_enabled() -> bool:
    """After renaming, write a cue sheet from the tags for albums that have none. Off unless asked for."""
    return config.settings().value("rename/new_cue", False) in (True, "true")


def set_new_cue(on: bool) -> None:
    config.settings().setValue("rename/new_cue", bool(on))
