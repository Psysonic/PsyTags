"""Albums whose files lie in several folders, found from the tags alone.

A tagger that names folders after the artist of each song spreads one album over
"Band", "Band feat. Guest" and "Band with Guest". The tags still say it is one album, so
the files only have to move: no lookup at a tag source is needed. Albums that look alike
but whose tags differ are kept apart for a check by hand.
"""
from __future__ import annotations

import os
import re
from collections import Counter
from dataclasses import dataclass, field

from .albumorder import number, sort_key
from .websources.albumauto import album_folder, album_title, group_albums

# The fields one album has alike; parts that differ in one of them are only "similar"
COMPARED = ("ALBUM", "ALBUMARTIST", "YEAR", "MUSICBRAINZ_ALBUMID")
_GUEST = re.compile(r"\s+(?:feat\.?|ft\.?|featuring|with)\s+.*$", re.IGNORECASE)
_EDITION = re.compile(r"\s*[(\[][^)\]]*[)\]]\s*$")
_SPACE = re.compile(r"\s+")


def _first(track, name: str) -> str:
    values = track.get(name)
    return values[0] if values else ""


def artist_key(name: str) -> str:
    """The artist without guests: "Band feat. Guest" and "Band with Guest" are "band"."""
    return _SPACE.sub(" ", _GUEST.sub("", name or "")).strip().casefold()


def album_key(name: str) -> str:
    """The album name without an edition in brackets at the end, "(Deluxe)" or "[Remaster]"."""
    name = name or ""
    while _EDITION.search(name):
        name = _EDITION.sub("", name)
    return _SPACE.sub(" ", name).strip().casefold()


def _artist(tracks: list) -> str:
    """The album artist of an album, else the artist most of its songs have, without guests."""
    shared = {_first(t, "ALBUMARTIST") for t in tracks}
    if len(shared) == 1 and next(iter(shared)):
        return artist_key(next(iter(shared)))
    counts = Counter(artist_key(_first(t, "ARTIST")) for t in tracks)
    return counts.most_common(1)[0][0] if counts else ""


@dataclass
class Part:
    folder: str
    tracks: list


@dataclass
class Split:
    """One album in several folders. The first part is where the others go."""
    title: str
    parts: list[Part]
    differences: list[str] = field(default_factory=list)     # fields the parts do not share

    @property
    def same(self) -> bool:
        return not self.differences

    @property
    def target(self) -> str:
        return self.parts[0].folder

    @property
    def tracks(self) -> list:
        return [t for p in self.parts for t in p.tracks]

    def moving(self) -> list:
        return [t for p in self.parts[1:] for t in p.tracks]


def _positions(tracks: list) -> set[tuple]:
    out = set()
    for t in tracks:
        n = number(_first(t, "TRACK"))
        if n is not None:
            out.add((number(_first(t, "DISCNUMBER")) or 1, n))
    return out


def _differences(parts: list[Part]) -> list[str]:
    out = [name for name in COMPARED
           if len({tuple(t.get(name)) for p in parts for t in p.tracks}) > 1]
    seen: set[tuple] = set()
    for p in parts:                         # the same track twice: two copies, not one album
        here = _positions(p.tracks)
        if here & seen:
            out.append("TRACK")
            break
        seen |= here
    return out


def _target_first(parts: list[Part], artist: str) -> list[Part]:
    """The folder with the most songs first; on a tie the one in a folder named after the artist."""
    def rank(p: Part):
        named = os.path.basename(os.path.dirname(p.folder)).strip().casefold() == artist
        return (-len(p.tracks), not named, p.folder.casefold())
    return sorted(parts, key=rank)


def find(tracks: list) -> list[Split]:
    """Albums whose songs lie in more than one album folder, those with matching tags first."""
    groups: dict[tuple, list[Part]] = {}
    for album in group_albums(tracks):
        name = _first(album[0], "ALBUM")
        if not name:
            continue
        key = (_artist(album), album_key(name))
        groups.setdefault(key, []).append(Part(album_folder(album), sorted(album, key=sort_key)))
    out = []
    for (artist, _album), parts in groups.items():
        folders: dict[str, Part] = {}
        for p in parts:                     # two names in one folder are no split
            k = os.path.normcase(os.path.normpath(p.folder))
            if k in folders:
                folders[k].tracks += p.tracks
            else:
                folders[k] = p
        if len(folders) < 2:
            continue
        ordered = _target_first(list(folders.values()), artist)
        out.append(Split(album_title(ordered[0].tracks), ordered, _differences(ordered)))
    return sorted(out, key=lambda s: (not s.same, s.title.casefold()))


def part_values(part: Part, names: list[str]) -> str:
    """What a part holds in the fields that differ, for comparing the parts side by side."""
    out = []
    for name in names:
        if name in ("TRACK", "MUSICBRAINZ_ALBUMID"):        # numbers twice; an ID says nothing to read
            continue
        values = sorted({_first(t, name) for t in part.tracks} - {""})
        out.append(" / ".join(values) if values else "–")
    return ", ".join(out)


def moves(split: Split) -> list[tuple]:
    """(track, new path) for every song that is not yet in the target folder. Its place inside
    its own album folder (a disc folder, say) stays the same."""
    out = []
    for p in split.parts[1:]:
        for t in p.tracks:
            out.append((t, os.path.join(split.target, os.path.relpath(t.path, p.folder))))
    return out


def clashes(split: Split) -> list[str]:
    """New paths that are taken already, on disk or twice in the plan; such an album waits."""
    seen: set[str] = set()
    out = []
    for _t, new in moves(split):
        key = os.path.normcase(os.path.normpath(new))
        if key in seen or os.path.exists(new):
            out.append(new)
        seen.add(key)
    return out


def remove_empty_folders(folders: list[str], stop: str) -> list[str]:
    """Removes folders left completely empty, and their empty parents up to ``stop``."""
    stop_key = os.path.normcase(os.path.normpath(stop))
    removed = []
    for folder in folders:
        current = os.path.normpath(folder)
        while os.path.normcase(current) != stop_key and os.path.normcase(current).startswith(stop_key + os.sep):
            from . import trash
            trash.drop_if_only_system_files(current)     # .DS_Store alone keeps no folder
            try:
                os.rmdir(current)                    # only when nothing is left in it
            except OSError:
                break
            removed.append(current)
            current = os.path.dirname(current)
    return removed
