"""Apple's music catalog as a tag source for albums that MusicBrainz and Discogs do not know.

It is only asked by hand, never by the automatic, and gives texts only: Apple allows its cover
pictures for promoting its own store alone. The search service is public and needs no key.
"""
from __future__ import annotations

import json
import re
import threading
import time
import urllib.parse
from collections import deque

from ..i18n import tr
from . import albummatch, http
from .base import APPLE_MARK, DISCOGS_MARK, LIST_MARK, Album

NAME = "Apple Music"
API = "https://itunes.apple.com"
_PER_MINUTE = 18                        # Apple allows about 20 requests a minute
_FALLBACK_STORE = "US"
_MAX_SONGS = 4                          # how many songs are looked for when the album title finds nothing
_SAME = 0.85                            # from here on two titles count as the same
_NEAR = 3.0                             # seconds between two lengths of one recording
_SUFFIX = re.compile(r"\s+-\s+(?:single|ep)\s*$", re.IGNORECASE)
# the line of rights: "This Compilation ℗ 1998, 2009 Label (a division of Group), under exclusive license to Group"
_RIGHTS_YEAR = re.compile(r"^\s*(?:this\s+compilation\s*)?(?:[℗©]|\([pc]\))?\s*(?:\d{4}\b(?:\s*[,/]\s*\d{4}\b)*[\s,]*)?", re.IGNORECASE)
_RELEASE_OF = re.compile(r"^\s*an?\s+(\S.*?)\s+release\s*[;,]?\s*[℗©]", re.IGNORECASE)      # "An ABC release; ℗ 2020 Group"
_ADDED = (r"(?:under\s+(?:exclusive\s+)?licen[sc]e|(?:marketed|distributed)(?:\s+and\s+(?:marketed|distributed))?\s+by"
          r"|a\s+division\s+of)\b")
_IN_BRACKETS = re.compile(rf"""\s*(?:\({_ADDED}[^)]*\)|\[{_ADDED}[^\]]*\]|"{_ADDED}[^"]*")""", re.IGNORECASE)
_LICENSE = re.compile(rf"[\s,]+{_ADDED}.*$", re.IGNORECASE)
_NO_TITLE = re.compile(r"(?:(?:audio)?\s*(?:track|titel|spur))?\s*\d*", re.IGNORECASE)
_VARIOUS = {"various artists", "various", "va", "verschiedene interpreten", "verschiedene"}
_PAGE = re.compile(r"(?:music|itunes)\.apple\.com/([a-z]{2})/album/(?:[^/?#]+/)?(?:id)?(\d+)", re.IGNORECASE)
# IDs of an earlier tagging would belong to another release
_OTHER_IDS = ("MUSICBRAINZ_ALBUMID", "MUSICBRAINZ_RELEASEGROUPID", "MUSICBRAINZ_ALBUMARTISTID", "MUSICBRAINZ_ALBUMTYPE",
              "MUSICBRAINZ_ALBUMRELEASECOUNTRY", "MUSICBRAINZ_TRACKID", "MUSICBRAINZ_ARTISTID", DISCOGS_MARK, LIST_MARK)
_lock = threading.Lock()
_calls: deque[float] = deque()


def _wait_for_turn() -> None:
    """A few requests go out at once; a long series is held to the number a minute Apple allows."""
    while True:
        with _lock:
            now = time.monotonic()
            while _calls and now - _calls[0] >= 60:
                _calls.popleft()
            if len(_calls) < _PER_MINUTE:
                _calls.append(now)
                return
            wait = 60 - (now - _calls[0])
        with http.activity(tr("Apple Music: kurze Pause, höchstens 20 Anfragen pro Minute")):
            time.sleep(wait)


def _get(path: str, **query) -> list[dict]:
    url = f"{API}/{path}?{urllib.parse.urlencode(query)}"
    if url not in http._cache:
        _wait_for_turn()
    try:
        data = json.loads(http.fetch(url))
        return [r for r in data["results"] if isinstance(r, dict)]
    except (ValueError, KeyError, TypeError) as e:
        raise http.FetchError(tr("Apple Music hat keine lesbare Antwort geliefert")) from e


def _text(value) -> str:
    return "" if value is None else " ".join(str(value).split())


def album_title(name) -> str:
    """Apple writes "Album - Single" and "Album - EP"; the addition is no part of the title."""
    return _SUFFIX.sub("", _text(name))


def label_of(rights) -> str:
    """The label in a line like "℗ 2014 Label Records"."""
    line = _text(rights)
    if release := _RELEASE_OF.match(line):
        return release.group(1)
    return _LICENSE.sub("", _IN_BRACKETS.sub("", _RIGHTS_YEAR.sub("", line, count=1))).strip(" ,.")


def store() -> str:
    """The country whose catalog is searched: the one of the system."""
    from PySide6.QtCore import QLocale
    code = QLocale.territoryToCode(QLocale.system().territory())
    return code if re.fullmatch(r"[A-Z]{2}", code) else _FALLBACK_STORE


def page_of(address: str) -> tuple[str, str] | None:
    """(country, number) of the address of an album page; None for anything else."""
    m = _PAGE.search(address.strip())
    return (m.group(1).upper(), m.group(2)) if m else None


def _row(result: dict, country: str) -> dict[str, str]:
    """An album, or the album a song is on, as a row of the result list."""
    number = _text(result.get("collectionId"))
    return {
        "_preview": _text(result.get("collectionViewUrl")),
        "_url": number,
        "_store": country,
        "Score": "",
        "Artist": _text(result.get("collectionArtistName") or result.get("artistName")),
        "Album": album_title(result.get("collectionName")),
        "Tracks": _text(result.get("trackCount")),
        "Year": _text(result.get("releaseDate"))[:4],
        "Country": country,
        "Format": "Digital Media",
        "Publisher": label_of(result.get("copyright")),
    }


def _parse_album(results: list[dict]) -> Album:
    head = next((r for r in results if r.get("wrapperType") == "collection"), None)
    songs = [r for r in results if r.get("wrapperType") == "track" and r.get("kind") == "song"]
    if head is None or not songs:
        raise http.NotFound("no songs", tr("{1} hat dazu nichts gefunden", NAME))
    songs.sort(key=lambda s: (s.get("discNumber") or 1, s.get("trackNumber") or 0))
    discs = max(s.get("discCount") or 1 for s in songs)
    common = {
        "ALBUM": album_title(head.get("collectionName")),
        "ALBUMARTIST": _text(head.get("artistName")),
        "YEAR": _text(head.get("releaseDate"))[:10],
        "PUBLISHER": label_of(head.get("copyright")),
        APPLE_MARK: _text(head.get("collectionId")),        # marks the album as tagged from Apple Music
    }
    rows = {
        "TITLE": [_text(s.get("trackName")) for s in songs],
        "ARTIST": [_text(s.get("artistName")) for s in songs],
        "TRACK": [f"{s.get('trackNumber') or i}/{s.get('trackCount') or len(songs)}" for i, s in enumerate(songs, 1)],
        "DISCNUMBER": [f"{s.get('discNumber') or 1}/{discs}" if discs > 1 else "" for s in songs],
    }
    album = Album(tracks=len(songs), lengths=[_text(s.get("trackTimeMillis")) for s in songs])
    album.fields = {k: [v] for k, v in common.items() if v}
    album.fields.update({name: [""] for name in _OTHER_IDS})
    for name, values in rows.items():
        if any(values):
            album.fields[name] = values
            album.per_track.add(name)
    if discs == 1:
        album.fields["DISCNUMBER"] = [""]       # files tagged as part of a set lose that number
    return album


class Source:
    name = NAME
    search_fields = ("Album", "Interpret")
    address_field = "Adresse einer Albumseite von Apple Music"
    address_example = "https://music.apple.com/…/album/…"
    address_tip = "Albumseite von Apple Music einfügen, dann lädt PsyTags genau dieses Album."
    index_columns = ("Score", "Artist", "Album", "Tracks", "Year", "Country", "Publisher")

    def __init__(self, country: str = ""):
        self.country = country or store()
        self.files: list[albummatch.FileInfo] = []
        self.artists: list[str] = []        # of the files, in the same order

    def prefill(self, tracks: list, album: str | None = None) -> list[str]:
        """The form; the titles and lengths of the files are kept, the search can go by them."""
        from .albumauto import file_infos
        self.files, self.artists = file_infos(tracks), [(t.field("ARTIST") or [""])[0] for t in tracks]
        if not tracks:
            return ["", ""]
        t = tracks[0]
        title = (t.field("ALBUM") or [""])[0] if album is None else album
        artist = (t.field("ALBUMARTIST") or t.field("ARTIST") or [""])[0]
        return [title.strip(), artist.strip()]

    def search(self, values: list[str]) -> list[dict[str, str]]:
        album, artist, address = (v.strip() for v in (list(values) + ["", "", ""])[:3])
        if address:
            return self._by_address(address)
        rows: list[dict[str, str]] = []
        for country in dict.fromkeys((self.country, _FALLBACK_STORE)):
            rows = self._in_store(album, artist, country)
            if rows:
                break
        return rows

    def _by_address(self, address: str) -> list[dict[str, str]]:
        page = page_of(address)
        if page is None:
            return []
        country, number = page
        return [_row(r, country) for r in _get("lookup", id=number, country=country)
                if r.get("wrapperType") == "collection"]

    def _in_store(self, album: str, artist: str, country: str) -> list[dict[str, str]]:
        rows: dict[str, dict[str, str]] = {}
        if album:
            term = " ".join(p for p in (artist, album) if p and albummatch.norm(p) not in _VARIOUS)
            for r in _get("search", term=term, media="music", entity="album", limit=50, country=country):
                rows.setdefault(_text(r.get("collectionId")), _row(r, country))
        found: dict[str, set[int]] = {}
        if not any(self._is_it(r, album, artist) for r in rows.values()):
            found = self._by_songs(artist, country, rows)
        out = []
        for number, row in rows.items():
            likeness = _likeness(row["Album"], album)
            songs = len(found.get(number, ()))
            if not songs and (likeness < _SAME or not _artist_fits(row["Artist"], artist)):
                continue
            score = 50 * likeness + 20 * _artist_fits(row["Artist"], artist)
            score += 10 * (row["Tracks"] == str(len(self.files))) + 20 * min(1.0, songs / min(_MAX_SONGS, len(self.files) or 1))
            row["Score"] = str(round(score))
            out.append(row)
        return sorted(out, key=lambda r: -int(r["Score"]))

    def _is_it(self, row: dict[str, str], album: str, artist: str) -> bool:
        return (_likeness(row["Album"], album) >= _SAME and _artist_fits(row["Artist"], artist)
                and (not self.files or row["Tracks"] == str(len(self.files))))

    def _by_songs(self, artist: str, country: str, rows: dict[str, dict[str, str]]) -> dict[str, set[int]]:
        """The search does not know every album by its title, but often by its songs: the albums with
        songs of these titles and lengths, each with the files found on it. New ones join ``rows``."""
        found: dict[str, set[int]] = {}
        for title, who in self._song_terms(artist):
            for r in _get("search", term=f"{who} {title}".strip(), media="music", entity="song", limit=50, country=country):
                if not r.get("collectionId") or not _artist_fits(_text(r.get("artistName")), who):
                    continue
                for i, file in enumerate(self.files):
                    if self._is_song(file, r):
                        number = _text(r["collectionId"])
                        rows.setdefault(number, _row(r, country))
                        found.setdefault(number, set()).add(i)
        return found

    def _song_terms(self, artist: str) -> list[tuple[str, str]]:
        """(title, artist) of the songs to look for: long titles first, they are rarely ambiguous. A
        title from the file name counts too, since a wrong tag is one reason to search by hand."""
        various = albummatch.norm(artist) in _VARIOUS
        per_file = []
        for file, own in zip(self.files, self.artists):
            titles = [t for t in dict.fromkeys([albummatch.norm(file.label), *sorted(file.full, key=len)])
                      if t and not _NO_TITLE.fullmatch(t)]
            if titles:
                per_file.append((titles, own if various or not artist else artist))
        per_file.sort(key=lambda p: (len(p[0]) > 1, -len(p[0][0])))     # tag and file name agree: first
        return [(titles[0], who) for titles, who in per_file][:_MAX_SONGS]

    @staticmethod
    def _is_song(file: albummatch.FileInfo, result: dict) -> bool:
        length = (result.get("trackTimeMillis") or 0) / 1000
        if file.length and length and abs(file.length - length) > _NEAR:
            return False
        return albummatch.similarity(file.titles, albummatch.variants(_text(result.get("trackName")))) >= _SAME

    def album(self, row: dict[str, str]) -> Album:
        return _parse_album(_get("lookup", id=row.get("_url", ""), entity="song", limit=200,
                                 country=row.get("_store") or self.country))

    def cover(self, album: Album) -> bytes | None:
        return None


def _likeness(found: str, wanted: str) -> float:
    if not wanted:
        return 0.0
    plain = re.sub(r"\s+(?:ep|single)\s*$", "", wanted, flags=re.IGNORECASE) or wanted
    return albummatch.similarity(albummatch.variants(found), albummatch.variants(wanted) | albummatch.variants(plain))


def _artist_fits(found: str, wanted: str) -> bool:
    if albummatch.norm(wanted) in _VARIOUS:
        return True
    return albummatch.same_artist(found, wanted)
