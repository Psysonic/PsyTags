"""Read-only looks at albums on disk: what is there, what is missing, and what the automatic
would choose. Nothing here writes a file; the MCP server (``mcpserver``) offers these functions.
"""
from __future__ import annotations

import os
import re

from . import longpath, tags
from .albumorder import album_root
from .track import Track
from .websources import albumauto, http

AUDIO_EXT = set(tags.SUPPORTED_EXTENSIONS)
_YEAR = re.compile(r"^\d{4}$")
_NUMBER = re.compile(r"\s*(\d+)")


class Roots:
    """The folders a caller may look into; every path is checked against them."""

    def __init__(self, folders: list[str]):
        self.folders = [os.path.realpath(f) for f in folders]
        self._keys = [os.path.normcase(f) for f in self.folders]

    def check(self, path: str) -> str:
        """``path`` as an absolute path, or ValueError when it lies outside every root."""
        full = os.path.realpath(os.path.abspath(path))
        key = os.path.normcase(full)
        for root in self._keys:
            if key == root or key.startswith(root.rstrip(os.sep) + os.sep):
                return full
        raise ValueError(f"Outside the allowed folders: {path}")


def audio_files(folder: str) -> list[str]:
    """Audio files in ``folder`` and below, sorted like the app's list."""
    out = []
    for root, dirs, names in os.walk(longpath.io(folder)):
        dirs.sort(key=str.lower)
        for n in sorted(names, key=str.lower):
            if os.path.splitext(n)[1].lower().lstrip(".") in AUDIO_EXT:
                out.append(os.path.join(root, n).removeprefix("\\\\?\\"))
    return out


def load_albums(folder: str) -> list[list[Track]]:
    """The albums below ``folder``, grouped as "Alle Alben automatisch" groups them."""
    return albumauto.group_albums([Track(f).load() for f in audio_files(folder)])


def _first(t: Track, name: str) -> str:
    values = t.get(name)
    return values[0] if values else ""


def album_summary(tracks: list[Track]) -> dict:
    return {"folder": album_root(tracks[0].folder), "title": albumauto.album_title(tracks),
            "files": len(tracks),
            "has_release_id": all(_first(t, "MUSICBRAINZ_ALBUMID") for t in tracks)}


def list_albums(folder: str) -> dict:
    albums = load_albums(folder)
    return {"folder": folder, "count": len(albums), "albums": [album_summary(a) for a in albums]}


def tag_record(t: Track) -> dict:
    info = t.data.info
    rec = {"path": t.path, "fields": dict(t.data.fields), "tag_types": list(t.data.tag_types),
           "length": round(info.length, 2), "bitrate": info.bitrate, "codec": info.codec,
           "covers": [{"type": c.type, "mime": c.mime, "bytes": len(c.data)} for c in t.data.covers]}
    if t.error:
        rec["error"] = t.error
    return rec


def read_tags(paths: list[str]) -> list[dict]:
    return [tag_record(Track(p).load()) for p in paths]


def _numbers(tracks: list[Track]) -> list[str]:
    """What is wrong with the track numbers of an album: missing, twice, or a gap per disc."""
    discs: dict[str, list[int]] = {}
    missing = []
    for t in tracks:
        m = _NUMBER.match(_first(t, "TRACK"))
        if not m:
            missing.append(t.filename)
            continue
        disc = (_NUMBER.match(_first(t, "DISCNUMBER")) or _NUMBER.match("1")).group(1)
        discs.setdefault(disc, []).append(int(m.group(1)))
    out = []
    if missing:
        out.append(f"no track number: {', '.join(missing)}")
    for disc, numbers in sorted(discs.items()):
        where = f" (disc {disc})" if len(discs) > 1 else ""
        twice = sorted({n for n in numbers if numbers.count(n) > 1})
        if twice:
            out.append(f"track number twice{where}: {', '.join(map(str, twice))}")
        gaps = sorted(set(range(1, max(numbers) + 1)) - set(numbers))
        if gaps:
            out.append(f"track numbers missing{where}: {', '.join(map(str, gaps))}")
    return out


def album_issues(tracks: list[Track]) -> list[dict]:
    """Checks that need no network. Each issue: {"check": code, "detail": text}."""
    issues = []

    def add(check: str, detail: str):
        issues.append({"check": check, "detail": detail})
    unreadable = [t.filename for t in tracks if t.error]
    if unreadable:
        add("unreadable", ", ".join(unreadable))
    for name in ("YEAR", "ORIGYEAR"):
        bad = sorted({v for t in tracks for v in t.get(name) if v and not _YEAR.match(v)})
        if bad:
            add("year", f"{name} is not a plain year: {', '.join(bad)}")
    for check, test in (("no_cover", lambda t: not t.data.covers), ("no_genre", lambda t: not t.get("GENRE")),
                        ("no_release_id", lambda t: not _first(t, "MUSICBRAINZ_ALBUMID"))):
        without = [t for t in tracks if test(t)]
        if without:
            add(check, "all files" if len(without) == len(tracks) else ", ".join(t.filename for t in without))
    for text in _numbers(tracks):
        add("numbering", text)
    return issues


def find_issues(folder: str) -> dict:
    albums = load_albums(folder)
    found = []
    for tracks in albums:
        issues = album_issues(tracks)
        if issues:
            found.append({**album_summary(tracks), "issues": issues})
    return {"folder": folder, "albums_checked": len(albums), "albums_with_issues": len(found), "albums": found}


# ---------------------------------------------------------------------------
# What the automatic would do

def default_sources():
    """(MusicBrainz, the second sources) as the app sets them up."""
    from .websources import discogs, musicbrainz
    return musicbrainz.Source(), [s for s in (discogs.from_settings(),) if s is not None]


def _probe_one(src, fallbacks, tracks: list[Track], prefer_digital: bool) -> albumauto.BatchEntry:
    """Like one album of "Alle Alben automatisch", without writing anything."""
    title = albumauto.album_title(tracks)
    plan = albumauto.album_gaps(tracks)
    if plan:
        return albumauto.BatchEntry(title, tracks, True,
                                    f"would copy the album's values to {len(plan)} files without a release",
                                    source="album")
    try:
        used, res = albumauto.find_with_fallback(src, fallbacks, tracks, prefer_digital)
    except http.FetchError as e:
        return albumauto.BatchEntry(title, tracks, False, (str(e) or type(e).__name__).splitlines()[0])
    if res.match is None:
        return albumauto.BatchEntry(title, tracks, False, res.reason)
    entry = albumauto.BatchEntry(title, tracks, True,
                                 " · ".join([albumauto.release_label(res.match)] + albumauto.match_notes(res.match)),
                                 list(res.match.leftover_keys), source=used.name)
    entry.match = res.match
    return entry


def entry_record(e: albumauto.BatchEntry) -> dict:
    state = "check" if albumauto.needs_check(e) else "done" if e.ok else "open"
    rec = {**album_summary(e.tracks), "result": state, ("release" if e.ok else "reason"): e.detail}
    if e.ok:
        rec["source"] = e.source
    if e.leftovers:
        rec["files_without_track"] = [t.filename for t in e.leftovers]
    for step in ("cover", "genres"):                 # a run of the app: why that step failed
        if getattr(e, step, None):
            rec[f"{step}_failed"] = getattr(e, step)
    match = getattr(e, "match", None)
    if match is not None:
        album = match.release.key
        rec["release_id"] = album.value("MUSICBRAINZ_ALBUMID", 0)
        order = sorted(match.mapping.items(), key=lambda item: item[1])
        rec["tracks"] = [{"file": match.files[f].key.filename, "title": album.value("TITLE", i),
                          "track": album.value("TRACK", i)} for f, i in order]
    return rec


def probe(albums: list[list[Track]], prefer_digital: bool = True, sources=None) -> dict:
    src, fallbacks = sources or default_sources()
    entries = albumauto.attach_strays([_probe_one(src, fallbacks, a, prefer_digital) for a in albums])
    done, check, still_open = albumauto.run_counts(entries)
    return {"done": done, "to_check": check, "open": still_open, "albums": [entry_record(e) for e in entries]}


def albums_in(folder: str, albums: list[list[Track]]) -> list[list[Track]]:
    """The albums whose own folder is ``folder`` (its disc folders included)."""
    key = os.path.normcase(os.path.realpath(folder))
    return [a for a in albums if os.path.normcase(os.path.realpath(album_root(a[0].folder))) == key]


# ---------------------------------------------------------------------------
# MusicBrainz by hand

_ROW_KEYS = {"Score": "score", "Album": "album", "Artist": "artist", "Tracks": "tracks", "Year": "date",
             "Country": "country", "Format": "format", "Publisher": "label", "CatNo": "catalog_number",
             "Type": "type"}


def search_musicbrainz(album: str, artist: str, src=None) -> dict:
    """The releases MusicBrainz finds for free search words, as the app's hit list shows them."""
    from .websources import musicbrainz
    src = src or musicbrainz.Source()
    rows = src.search([album, artist])
    return {"count": len(rows), "releases": [{"release_id": r.get("_url", ""),
                                              **{out: r.get(key, "") for key, out in _ROW_KEYS.items()}}
                                             for r in rows]}


def _length(value: str) -> str:
    """A track length as minutes and seconds ("3:28"); empty when the source does not know it."""
    from .websources import albummatch
    secs = albummatch.seconds(value or "")
    if not secs:
        return ""
    whole = int(round(secs))
    return f"{whole // 60}:{whole % 60:02d}"


def release_record(album, release_id: str) -> dict:
    """One release: the values for the whole album and every track with its length."""
    common = {k: v[0] for k, v in album.fields.items() if k not in album.per_track and v}
    tracks = [{"disc": album.value("DISCNUMBER", i), "track": album.value("TRACK", i),
               "title": album.value("TITLE", i), "artist": album.value("ARTIST", i),
               "length": _length(album.lengths[i] if i < len(album.lengths) else "")} for i in range(album.tracks)]
    return {"release_id": release_id, "fields": common, "track_count": album.tracks, "tracks": tracks}


def musicbrainz_release(release_id: str, src=None) -> dict:
    from .websources import musicbrainz
    src = src or musicbrainz.Source()
    return release_record(src.album({"_url": release_id}), release_id)
