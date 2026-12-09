"""The album of files recognized by their sound.

AcoustID names the MusicBrainz recordings and the releases they are on. The releases with
most of the files go through the same check as a search by tags: titles and lengths must
fit, the files get their tracks. The titles come from what AcoustID heard, so files without
any tags fit as well as tagged ones.
"""
from __future__ import annotations

from ..i18n import tr
from . import acoustid, albumauto, albummatch, http
from .acoustid import Heard
from .albummatch import FileInfo

REASON = "acoustid"                 # BatchEntry.found_by: recognized by the sound


def heard_infos(tracks: list, heard: list[Heard | None]) -> list[FileInfo]:
    """The files as the album check sees them, each with the titles AcoustID heard."""
    infos = albumauto.file_infos(tracks)
    for info, h in zip(infos, heard):
        if h is None:
            continue
        for rec in h.recordings:
            if rec.title:
                info.titles |= albummatch.variants(rec.title)
                info.full.add(albummatch.norm(rec.title))
        if not info.label and h.recordings[0].title:
            info.label = h.recordings[0].title
    return infos


def find_by_sound(src, tracks: list, heard: list[Heard | None], prefer_digital: bool = True) -> albumauto.AutoResult:
    """The release the heard files fit, read from MusicBrainz (``src``)."""
    if not acoustid.known(heard):
        return albumauto.AutoResult(None, tr("AcoustID kennt keinen dieser Titel"))
    ids = acoustid.releases(heard)
    if not ids:
        return albumauto.AutoResult(None, tr("AcoustID kennt kein Album mit diesen Titeln"))
    releases = []
    for number, rid in enumerate(ids, 1):
        row = {"_url": rid}
        with http.activity(tr("Ausgabe {1} von {2}", number, len(ids))):
            try:
                found = albumauto.for_tracks(src.album(row), tracks)
            except http.NotFound:            # a release AcoustID still knows, merged away at MusicBrainz
                continue
        releases.append(albumauto.to_release(found, row, False, prefer_digital))
    d = albummatch.decide(heard_infos(tracks, heard), releases)
    return albumauto.AutoResult(d.match, d.reason)


def single_plan(tracks: list, heard: list[Heard | None], values_of) -> list[tuple[object, dict[str, str]]]:
    """For files no album fits, such as a mix tape: each heard file gets its own song's tags,
    ``values_of(recording_id)`` reads them. The album tags stay as they are."""
    plan = []
    for t, h in zip(tracks, heard):
        if h is None:
            continue
        values = values_of(h.recordings[0].id)
        if values:
            plan.append((t, values))
    return plan
