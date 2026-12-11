"""Merging albums of the file list into one.

The discs of an album sometimes lie in folders of their own that the list does not recognise as
one album, or a file was tagged with another album name. Merged tracks share an
``album_link``, so they stay one album in the list, in the automatic run and when renaming.
"""
from __future__ import annotations

import itertools

from . import numbering
from .albumorder import sort_key
from .websources.albumauto import ALBUM_FIELDS

# What a track takes over from the album it is added to
COPIED = ("ALBUM",) + ALBUM_FIELDS

_links = itertools.count(1)


def new_link() -> int:
    return next(_links)


def disc(track) -> int:
    d = numbering._disc_of(track)
    return int(d) if d.isdecimal() and int(d) > 0 else 1


def _track_number(track) -> int:
    n = numbering._split((track.get("TRACK") or [""])[0])
    return n[0] if n else 0


def discs(tracks: list) -> list[int]:
    return sorted({disc(t) for t in tracks})


def plan(target: list, moving: list, own_disc: bool,
         fmt: numbering.NumberFormat) -> dict[int, dict[str, list[str]]]:
    """Track id -> fields to write, for the tracks of ``target`` and those ``moving`` into it.

    ``own_disc``: the moving tracks become the next discs of the album, each disc of theirs one
    more, and keep their track numbers. Otherwise they are added to the album's last disc and
    numbered on from its highest track number. The moving tracks take over the album fields of
    the target, empty ones included, so the album looks the same in every file."""
    target = sorted(target, key=sort_key)
    moving = sorted(moving, key=sort_key)
    reference = target[0]
    out: dict[int, dict[str, list[str]]] = {id(t): {} for t in target + moving}
    for t in moving:
        out[id(t)].update({name: list(reference.get(name)) for name in COPIED})
    last = max(disc(t) for t in target)
    number = {id(t): disc(t) for t in target}
    if own_disc:
        new = {d: last + i for i, d in enumerate(discs(moving), 1)}
        number.update({id(t): new[disc(t)] for t in moving})
    else:
        number.update({id(t): last for t in moving})
        on_last = [t for t in target if disc(t) == last]
        start = max((_track_number(t) for t in on_last), default=0)
        count = max(start, len(on_last)) + len(moving)
        for i, t in enumerate(moving, 1):
            out[id(t)]["TRACK"] = [numbering._number(start + i, count, fmt.track_zeros, fmt.track_total)]
        if fmt.track_total:
            for t in on_last:
                if _track_number(t):
                    out[id(t)]["TRACK"] = [numbering._number(_track_number(t), count, fmt.track_zeros, True)]
    total = max(number.values())
    for t in target + moving:
        if total > 1 or fmt.disc_on or t.get("DISCNUMBER"):
            out[id(t)]["DISCNUMBER"] = [numbering._number(number[id(t)], total, fmt.disc_zeros, fmt.disc_total)]
    return out


def is_whole_album(moving: list, albums: list[list]) -> bool:
    """True if ``moving`` is made of complete albums of ``albums`` (the list's grouping)."""
    ids = {id(t) for t in moving}
    for album in albums:
        inside = sum(1 for t in album if id(t) in ids)
        if inside and inside != len(album):
            return False
    return bool(ids)
