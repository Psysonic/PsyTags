"""MusicBrainz as a tag source: search releases, load one release, load its cover."""
from __future__ import annotations

import json
import re
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
from typing import Callable

from .. import config
from ..i18n import tr
from . import coverart, http
from .base import APPLE_MARK, DISCOGS_MARK, LIST_MARK, Album

OFFICIAL = "https://musicbrainz.org"
API = f"{OFFICIAL}/ws/2/release/"
_INC = "?inc=artists+artist-credits+labels+recordings+release-groups+isrcs&fmt=json"
_INTERVAL = 1.1                         # MusicBrainz allows one request per second
_PARALLEL = 4                           # editions fetched at once from an own server
_LONGEST_WAIT = 60                      # seconds: no pause before a new try is longer
_SYNTAX_CHARS = r'+!(){}\[\]^"~*?:\\/'
_QUERY_SYNTAX = re.compile(f"[{_SYNTAX_CHARS}]")
# query syntax at the edge of a word, not inside it like the "!" of "P!nk"
_QUERY_SYNTAX_AT_EDGE = re.compile(rf"(?<!\w)[{_SYNTAX_CHARS}]+|[{_SYNTAX_CHARS}]+(?!\w)")
# Media that carry a film: their tracks are no audio files
_VIDEO_FORMATS = {"dvd", "dvd-video", "blu-ray", "blu-ray-r", "hd-dvd", "vhs", "betamax", "vcd", "svcd",
                  "laserdisc", "ced", "vhd", "umd"}
_lock = threading.Lock()
_last_call = [0.0]


def _patience() -> tuple[int, int]:
    """(further tries, seconds before the first one) for a busy server, from the options."""
    defaults = config.Options()
    s = config.settings()
    try:
        return (max(0, int(s.value("options/mb_retries", defaults.mb_retries))),
                max(1, int(s.value("options/mb_wait", defaults.mb_wait))))
    except (TypeError, ValueError):
        return defaults.mb_retries, defaults.mb_wait


def busy_waits(retries: int, first: int) -> list[int]:
    """Seconds before each further try: the pause grows by ``first`` every time."""
    return [min(first * n, _LONGEST_WAIT) for n in range(1, retries + 1)]


def _count_down(attempt: int, total: int, pause: int) -> None:
    """Wait ``pause`` seconds; the progress window shows the seconds that are left."""
    for left in range(pause, 0, -1):
        with http.activity(tr("MusicBrainz ist ausgelastet, Versuch {1} von {2} in {3} s", attempt, total, left)):
            time.sleep(1)


def server() -> str:
    """The server from the options without trailing slash or "/ws/2"; musicbrainz.org if empty."""
    url = str(config.settings().value("options/mb_server", "") or "").strip().rstrip("/")
    url = url.removesuffix("/ws/2")
    if not url:
        return OFFICIAL
    return url if "://" in url else f"http://{url}"


def uses_official() -> bool:
    """True when the requests go to musicbrainz.org, with its limit of one per second."""
    return _is_official(server())


def _is_official(url: str) -> bool:
    try:
        host = urllib.parse.urlsplit(url).hostname
    except ValueError:                  # no address at all, such as "http://[x"
        return False
    return host in ("musicbrainz.org", "www.musicbrainz.org")


def _polite(call: Callable):
    """One request per second on musicbrainz.org, no pause on an own server. A busy server
    (HTTP 503) gets more tries with growing pauses, as many and as far apart as the options say."""
    waits: list[int] | None = None          # read on the first busy answer only
    attempt = 0
    while True:
        if _is_official(server()):
            with _lock:
                wait = _last_call[0] + _INTERVAL - time.monotonic()
                if wait > 0:
                    time.sleep(wait)
                _last_call[0] = time.monotonic()
        try:
            return call()
        except http.FetchError as e:
            if not isinstance(e, http.ServerError) or "503" not in str(e):
                raise
            if waits is None:
                waits = busy_waits(*_patience())
            if attempt == len(waits):
                raise
            attempt += 1
            _count_down(attempt, len(waits), waits[attempt - 1])


def _unreachable() -> str:
    return tr("Eigener MusicBrainz-Server nicht erreichbar, Adresse in den Optionen prüfen")


def _without_address(e: http.FetchError, base: str) -> http.FetchError:
    """The same error for messages and logs: the path of an own server can be what keeps it
    private. The server's page (it may repeat the path) and the text of the cause are left out;
    of the cause only its kind and the words of the system stay. Raise it ``from None``."""
    text = (str(e).splitlines() or [""])[0]
    cause = getattr(e.__cause__, "reason", e.__cause__)
    if isinstance(cause, OSError):
        text += f" ({type(cause).__name__}: {cause.strerror})"
    elif e.__cause__ is not None:
        text += f" ({type(e.__cause__).__name__})"
    for part in (base, http._host(base)):
        text = text.replace(part, tr("MusicBrainz-Server"))
    if isinstance(e, (http.NotFound, http.ServerError)):
        words = e.plain
    elif isinstance(e.__cause__, urllib.error.HTTPError):
        words = tr("Ihr MusicBrainz-Server hat die Anfrage abgelehnt. Geschieht das bei jedem Album, "
                   "prüfen Sie die Adresse in den Optionen.")
    else:
        words = _unreachable()
    return type(e)(text, words)


def _get(url: str) -> dict:
    """``url`` is an address on musicbrainz.org; the request goes to the server of the options."""
    base = server()
    if not _is_official(base):
        http.musicbrainz_servers.add(f"{base}/ws/2/")
    url = base + url.removeprefix(OFFICIAL)
    try:
        data = json.loads(_polite(lambda: http.fetch(url)))
    except http.FetchError as e:
        if _is_official(base):
            raise
        raise _without_address(e, base) from None
    except json.JSONDecodeError as e:
        raise http.FetchError(tr("MusicBrainz hat keine lesbare Antwort geliefert")) from e
    except ValueError as e:                 # no address at all, such as "http://host:abc"
        if _is_official(base):
            raise http.FetchError(tr("MusicBrainz hat keine lesbare Antwort geliefert")) from e
        raise http.FetchError(_unreachable()) from None
    if not isinstance(data, dict):
        raise http.FetchError(tr("MusicBrainz hat keine lesbare Antwort geliefert"))
    return data


def _clean(value: str) -> str:
    """Query syntax between words goes ("Foo (Live)" becomes "Foo Live"); inside a word it stays,
    so "P!nk" is still searched as "P!nk" and not as "Pnk", which finds nothing."""
    return " ".join(_QUERY_SYNTAX_AT_EDGE.sub(" ", value).split())


def _quote(word: str) -> str:
    """One word for the query: its query syntax escaped with a backslash, then URL-encoded."""
    escaped = _QUERY_SYNTAX.sub(lambda m: "\\" + m.group(0), word)
    return urllib.parse.quote(escaped, safe="-_.~", encoding="utf-8", errors="replace")


def _encode(value: str) -> str:
    words = unicodedata.normalize("NFC", value.strip()).split()
    return "+".join(_quote(w) for w in words)


_GLUED_DIGITS = re.compile(r"(?<=\d)(?=[^\W\d_])|(?<=[^\W\d_])(?=\d)")


def _digits_apart(value: str) -> str:
    """Digits and letters of one word as words of their own: "12x5" becomes "12 x 5"."""
    return _GLUED_DIGITS.sub(" ", value)


def _loose(value: str) -> str:
    """Like _encode, with "~" (a letter or two may differ) behind every word of four letters
    or more; shorter words would match too much."""
    words = unicodedata.normalize("NFC", value.strip()).split()
    # a word with query syntax inside ("P!nk") finds nothing with "~": it stays exact
    return "+".join(_quote(w) + ("~" if len(w) >= 4 and not _QUERY_SYNTAX.search(w) else "") for w in words)


def _text(value) -> str:
    return "" if value is None else str(value)


def _credits(entries: list | None) -> tuple[str, str, str]:
    """(names, sort names, artist IDs) of an artist credit."""
    names = sorts = ids = join = ""
    for entry in entries or []:
        artist = entry.get("artist") or {}
        names += join + _text(entry.get("name"))
        sorts += ("; " if join else "") + _text(artist.get("sort-name"))
        ids += (", " if join else "") + _text(artist.get("id"))
        join = _text(entry.get("joinphrase"))
    return names, sorts, ids


def _is_video(medium: dict) -> bool:
    return _text(medium.get("format")).casefold() in _VIDEO_FORMATS


def _audio_media(media: list) -> list | None:
    """The audio media of a release that also has video media, None if it is not such a mix."""
    audio = [m for m in media if not _is_video(m)]
    return audio if audio and len(audio) < len(media) else None


def _row(release: dict) -> dict[str, str]:
    rid = _text(release.get("id"))
    first_label = (release.get("label-info") or [{}])[0] or {}
    audio = _audio_media(release.get("media") or [])
    row = {
        "_preview": f"https://musicbrainz.org/release/{rid}",
        "_coverurl": f"{coverart.BASE}/release/{rid}/front-250",
        "_url": rid,
        "Score": _text(release.get("score")),
        "Type": _text((release.get("release-group") or {}).get("primary-type")),
        "Artist": _credits(release.get("artist-credit"))[0],
        "Album": _text(release.get("title")),
        "Tracks": _text(release.get("track-count")),
        "Year": _text(release.get("date")),
        "Country": _text(release.get("country")),
        "Format": ", ".join(_text(m.get("format")) for m in release.get("media") or []),
        "Publisher": _text((first_label.get("label") or {}).get("name")),
        "CatNo": _text(first_label.get("catalog-number")),
    }
    if audio:                           # a DVD beside the CDs: what a rip of the CDs has
        row["_audio_tracks"] = _text(sum(m.get("track-count") or 0 for m in audio))
    return row


def _joined(values: list[str]) -> str:
    out = ""
    for value in values:
        out += (", " if out else "") + value
    return out


def _parse_album(release: dict, audio_only: bool = False) -> Album:
    """``audio_only`` leaves out the video media and counts the discs without them."""
    rid = _text(release.get("id"))
    group = release.get("release-group") or {}
    secondary = ", ".join(_text(s) for s in group.get("secondary-types") or [])
    album_artist, album_sort, album_artist_ids = _credits(group.get("artist-credit"))
    labels = release.get("label-info") or []
    common = {
        "MUSICBRAINZ_ALBUMID": rid,
        "ALBUM": _text(release.get("title")),
        "ALBUMARTIST": album_artist,
        "ALBUMARTISTSORT": album_sort,
        "MUSICBRAINZ_ALBUMARTISTID": album_artist_ids,
        "MUSICBRAINZ_RELEASEGROUPID": _text(group.get("id")),
        "MUSICBRAINZ_ALBUMTYPE": _text(group.get("primary-type")) + (f", {secondary}" if secondary else ""),
        "COMPILATION": "1" if secondary == "Compilation" else "",
        "ORIGYEAR": _text(group.get("first-release-date")),
        "ASIN": _text(release.get("asin")),
        "YEAR": _text(release.get("date")),
        "CATALOGNUMBER": _joined([_text(l.get("catalog-number")) for l in labels]),
        "PUBLISHER": _joined([_text((l.get("label") or {}).get("name")) for l in labels]),
        "MUSICBRAINZ_ALBUMRELEASECOUNTRY": _text(release.get("country")),
        "BARCODE": _text(release.get("barcode")),
    }
    every = release.get("media") or []
    audio = _audio_media(every)
    media = audio if audio_only and audio else every
    rows: dict[str, list[str]] = {k: [] for k in (
        "SETSUBTITLE", "DISCNUMBER", "TRACK", "MUSICBRAINZ_TRACKID", "ISRC", "TITLE",
        "ARTIST", "ARTISTSORT", "MUSICBRAINZ_ARTISTID")}
    lengths: list[str] = []
    video: list[int] = []
    for disc, medium in enumerate(media, 1):
        position = disc if audio_only else _text(medium.get("position"))
        for track in medium.get("tracks") or []:
            if _is_video(medium):
                video.append(len(lengths))
            recording = track.get("recording") or {}
            artist, sort, ids = _credits(recording.get("artist-credit"))
            rows["SETSUBTITLE"].append(_text(medium.get("title")))
            rows["DISCNUMBER"].append(f"{position}/{len(media)}" if len(media) > 1 else "")
            rows["TRACK"].append(f"{_text(track.get('position'))}/{_text(medium.get('track-count'))}")
            rows["MUSICBRAINZ_TRACKID"].append(_text(recording.get("id")))
            rows["ISRC"].append(", ".join(_text(i) for i in recording.get("isrcs") or []))
            rows["TITLE"].append(_text(recording.get("title")))
            rows["ARTIST"].append(artist)
            rows["ARTISTSORT"].append(sort)
            rows["MUSICBRAINZ_ARTISTID"].append(ids)
            lengths.append(_text(recording.get("length")))
    album = Album(tracks=len(rows["TITLE"]), lengths=lengths, video_tracks=video)
    album.fields = {k: [v] for k, v in common.items() if v}
    for mark in (DISCOGS_MARK, APPLE_MARK, LIST_MARK):     # an earlier tagging from elsewhere no longer applies
        album.fields[mark] = [""]
    for name, values in rows.items():
        if any(values):
            album.fields[name] = values
            album.per_track.add(name)
    if not any(rows["DISCNUMBER"]):
        album.fields["DISCNUMBER"] = [""]       # a single disc: files tagged as part of a set lose that number
    if (release.get("cover-art-archive") or {}).get("front"):
        album.cover_url = f"{coverart.BASE}/release/{rid}/front"
    if audio and not audio_only:
        album.audio_only = _parse_album(release, True)
    return album


RECORDING_API = f"{OFFICIAL}/ws/2/recording/"


def recording_values(recording_id: str) -> dict[str, str]:
    """Tags for one song alone, for files without an album that fits: title, artist, the
    year it first came out and the IDs."""
    data = _get(f"{RECORDING_API}{urllib.parse.quote(recording_id, safe='')}?inc=artists+artist-credits+isrcs&fmt=json")
    artist, sort, ids = _credits(data.get("artist-credit"))
    values = {"TITLE": _text(data.get("title")), "ARTIST": artist, "ARTISTSORT": sort,
              "MUSICBRAINZ_ARTISTID": ids, "MUSICBRAINZ_TRACKID": _text(data.get("id")),
              "YEAR": _text(data.get("first-release-date"))[:4],
              "ISRC": ", ".join(_text(i) for i in data.get("isrcs") or [])}
    return {k: v for k, v in values.items() if v}


class Source:
    name = "MusicBrainz"
    search_fields = ("Album", "Interpret")
    index_columns = ("Score", "Type", "Artist", "Album", "Tracks", "Year", "Country", "Format", "Publisher", "CatNo")

    @property
    def workers(self) -> int:
        """How many editions may be asked for at once: one on musicbrainz.org."""
        return 1 if _is_official(server()) else _PARALLEL

    def prefill(self, tracks: list, album: str | None = None) -> list[str]:
        if not tracks:
            return ["", ""]
        t = tracks[0]
        title = (t.field("ALBUM") or [""])[0] if album is None else album
        artist = (t.field("ALBUMARTIST") or t.field("ARTIST") or [""])[0]
        return [_clean(title), _clean(artist)]

    def search(self, values: list[str]) -> list[dict[str, str]]:
        album, artist = (list(values) + ["", ""])[:2]
        url = f"{API}?fmt=json&limit=50&query=release:{_encode(album)}%20AND%20artist:%28{_encode(artist)}%29"
        found = _get(url).get("releases") or []
        apart = _digits_apart(album)
        if not found and apart != album:
            # "12x5" is listed as "12 X 5": the search compares whole words
            url = f"{API}?fmt=json&limit=50&query=release:{_encode(apart)}%20AND%20artist:%28{_encode(artist)}%29"
            found = _get(url).get("releases") or []
        if not found and (album.strip() or artist.strip()):
            # The search compares whole words: "Revelation" never finds "Revelations", and a typo
            # finds nothing. Once more with a letter or two of leeway; the album check stays as strict.
            url = f"{API}?fmt=json&limit=50&query=release:%28{_loose(album)}%29%20AND%20artist:%28{_loose(artist)}%29"
            found = _get(url).get("releases") or []
        return [_row(r) for r in found]

    def album(self, row: dict[str, str]) -> Album:
        return _parse_album(_get(API + row.get("_url", "") + _INC))

    def cover(self, album: Album) -> bytes | None:
        if not album.cover_url:
            return None
        return coverart.fetch_front(album.value("MUSICBRAINZ_ALBUMID", 0))
