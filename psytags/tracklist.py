"""A track list copied as text, for instance from the web page of an album, as an album to tag from.

Nothing is fetched here: the user copies the list and pastes it. The text is taken as it comes
out of a browser: number, title and playing time on one line or on lines of their own, with the
captions of buttons between them. A whole album page, or the page of a single song, works too:
then its title, artist and release date are read as well (``read``).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .websources.base import APPLE_MARK, DISCOGS_MARK, LIST_MARK, Album

_TIME = r"(?:\d{1,2}:)?\d{1,3}:[0-5]\d"
_ONLY_TIME = re.compile(rf"[(\[]?({_TIME})[)\]]?")
_TIME_AT_END = re.compile(rf"^(.*\S)[\s\-–—]*\s[(\[]?({_TIME})[)\]]?$")
_ONLY_NUMBER = re.compile(r"#?(\d{1,3})[.):]?")
_NUMBER_FIRST = re.compile(r"#?(\d{1,3})(?:\s*[.):]\s*|\s+[-–—]\s+|\s+)(\S.*)")
_SPLIT = re.compile(r"\s+[-–—]\s+")
_CAPTIONS = ("buy track", "buy", "lyrics", "video", "info", "share", "download", "play", "pause", "track kaufen", "kaufen",
             "songtext", "songtexte", "teilen", "abspielen", "herunterladen")
_CAPTION = re.compile("|".join(sorted((re.escape(c) for c in _CAPTIONS), key=len, reverse=True)), re.IGNORECASE)
_CAPTIONS_AFTER_TIME = re.compile(rf"({_TIME})((?:\s+(?:{_CAPTION.pattern}))+)$", re.IGNORECASE)
# A page of Bandcamp, in English or German
_BY = re.compile(r"(?:by|von)\s+(\S.*)")
_FROM = re.compile(r"(?:from|aus)\s+(\S.*)\s+(?:by|von)\s+(\S.*)")
_PLAYER = re.compile(rf"(?:^|\s){_TIME}\s*/\s*({_TIME})$")
_WHOLE_ALBUM = re.compile(r"digital(?:es)? album", re.IGNORECASE)
_ONE_SONG = re.compile(r"digital(?:er)? track", re.IGNORECASE)
_RELEASED = re.compile(r"(?:released|releases|erschienen|veröffentlicht)\s+(?:am\s+)?(\S.*)", re.IGNORECASE)
_MONTH_FIRST = re.compile(r"([^\W\d]+)\.?\s+(\d{1,2}),?\s+(\d{4})")
_DAY_FIRST = re.compile(r"(\d{1,2})\.?\s+([^\W\d]+)\.?\s+(\d{4})")
_MONTHS = {name: number for number, names in enumerate((
    "january januar", "february februar", "march märz", "april", "may mai", "june juni", "july juli", "august",
    "september", "october oktober", "november", "december dezember"), 1) for name in names.split()}
# IDs of an earlier tagging would belong to another release
_OTHER_IDS = ("MUSICBRAINZ_ALBUMID", "MUSICBRAINZ_RELEASEGROUPID", "MUSICBRAINZ_ALBUMARTISTID", "MUSICBRAINZ_ALBUMTYPE",
              "MUSICBRAINZ_ALBUMRELEASECOUNTRY", "MUSICBRAINZ_TRACKID", "MUSICBRAINZ_ARTISTID", DISCOGS_MARK, APPLE_MARK)


@dataclass
class Line:
    title: str
    length: str = ""            # "6:36", empty when the list does not tell
    number: int | None = None
    disc: int = 1
    artist: str = ""


@dataclass
class Page:
    """What a pasted text says; what it does not say is empty."""
    lines: list[Line]
    album: str = ""
    artist: str = ""
    date: str = ""              # "2023-08-28"
    single: str = ""            # title of the song when the page is about one song


@dataclass
class _Raw:
    text: str                   # the line with its number, as long as nobody knows that it is one
    title: str
    number: int | None
    length: str = ""


def _raw_lines(text: str) -> list[_Raw]:
    out: list[_Raw] = []
    waiting: int | None = None              # a number on a line of its own belongs to the next title
    for line in text.splitlines():
        line = " ".join(line.split())
        if not line or (_CAPTION.fullmatch(line) and waiting is None):
            continue
        only_time = _ONLY_TIME.fullmatch(line)
        if only_time and waiting is None:
            if out and not out[-1].length:
                out[-1].length = only_time.group(1)
            continue
        only_number = _ONLY_NUMBER.fullmatch(line)
        if only_number and waiting is None:
            waiting = int(only_number.group(1))
            continue
        line = _CAPTIONS_AFTER_TIME.sub(r"\1", line)
        length = ""
        timed = _TIME_AT_END.match(line)
        if timed:
            line, length = timed.group(1).rstrip(" -–—"), timed.group(2)
        if waiting is not None:
            out.append(_Raw(line, line, waiting, length))
            waiting = None
            continue
        numbered = _NUMBER_FIRST.fullmatch(line)
        out.append(_Raw(line, numbered.group(2), int(numbered.group(1)), length) if numbered
                   else _Raw(line, line, None, length))
    return out


def _discs(numbers: list[int]) -> list[int] | None:
    """The disc of each number when they count 1, 2, 3 …, from 1 again for each disc; else None."""
    discs, disc, before = [], 0, None
    for n in numbers:
        if n == 1:
            disc += 1
        elif before is None or n != before + 1:
            return None
        discs.append(disc)
        before = n
    return discs


def parse(text: str) -> list[Line]:
    """The tracks in ``text``. Numbers in front only count as such when they run through; then
    lines without one (credits, a heading) are no tracks."""
    raw = _raw_lines(text)
    numbered = [r for r in raw if r.number is not None]
    discs = _discs([r.number for r in numbered]) if numbered and len(numbered) * 2 >= len(raw) else None
    if discs is None:
        return [Line(r.text, r.length) for r in raw]
    return [Line(r.title, r.length, r.number, disc) for r, disc in zip(numbered, discs)]


def _date(line: str) -> str:
    """The day in a line such as "released August 28, 2023", else ""."""
    said = _RELEASED.fullmatch(line)
    if not said:
        return ""
    if m := _MONTH_FIRST.fullmatch(said.group(1)):
        month, day, year = m.groups()
    elif m := _DAY_FIRST.fullmatch(said.group(1)):
        day, month, year = m.groups()
    else:
        return ""
    number = _MONTHS.get(month.lower())
    return f"{year}-{number:02d}-{int(day):02d}" if number and 1 <= int(day) <= 31 else ""


def _list_on_page(rows: list[str]) -> list[Line]:
    """The numbered list of an album page. It ends where the numbers stop: the description after it
    may have lines with numbers too."""
    start = next((i for i, row in enumerate(rows) if re.match(r"1\.(?:\s|$)", row)), None)
    lines: list[Line] = []
    for raw in _raw_lines("\n".join(rows[start:])) if start is not None else ():
        dotted = raw.text == raw.title or re.match(r"\d+\.", raw.text)
        if raw.number != len(lines) + 1 or not dotted:
            break
        lines.append(Line(raw.title, raw.length, raw.number))
    return lines


def read(text: str) -> Page:
    """The tracks in ``text`` and, when it was copied from the page of an album or a song, what the
    page says about it. Price, description and credits are left out."""
    rows = [row for line in text.splitlines() if (row := " ".join(line.split()))]
    released = next((i for i, row in enumerate(rows) if _date(row)), None)
    date = _date(rows[released]) if released is not None else ""
    head = next((i for i, row in enumerate(rows[:released]) if _BY.fullmatch(row) or _FROM.fullmatch(row)), None)
    body = rows[head + 1:released] if head is not None else []
    player = next((m.group(1) for row in body if (m := _PLAYER.search(row))), "")
    one_song = any(_ONE_SONG.fullmatch(row) for row in body)
    whole_album = any(_WHOLE_ALBUM.fullmatch(row) for row in body)
    lines = _list_on_page(body)
    if not head or not (player or one_song or whole_album or lines):        # no page, or its title was not copied
        return Page(parse("\n".join(row for row in rows if not _date(row))), date=date)
    title, album = rows[head - 1], ""
    if of_album := _FROM.fullmatch(rows[head]):
        album, artist = of_album.groups()
    else:
        artist = _BY.fullmatch(rows[head]).group(1)
    if one_song or not (lines or whole_album):
        return Page([Line(title, player if player.strip("0:") else "")], album, artist, date, title)
    return Page(lines, title, artist, date)


def names_artists(lines: list[Line]) -> bool:
    """True when every line reads "artist - title", as on compilations."""
    return len(lines) > 1 and all(len(_SPLIT.split(line.title, maxsplit=1)) == 2 for line in lines)


def split_artists(lines: list[Line]) -> list[Line]:
    out = []
    for line in lines:
        parts = _SPLIT.split(line.title, maxsplit=1)
        artist, title = parts if len(parts) == 2 else ("", line.title)
        out.append(Line(title, line.length, line.number, line.disc, artist))
    return out


def to_album(lines: list[Line], album: str = "", artist: str = "", date: str = "", label: str = "") -> Album:
    """The pasted list as a release. What was left empty stays out, so the files keep it."""
    found = Album(tracks=len(lines), lengths=[line.length for line in lines])
    common = {"ALBUM": album, "ALBUMARTIST": artist, "YEAR": date, "PUBLISHER": label}
    found.fields = {k: [v.strip()] for k, v in common.items() if v.strip()}
    discs = [line.disc for line in lines]
    last, count, numbers = max(discs, default=1), {}, []
    for disc in discs:
        count[disc] = count.get(disc, 0) + 1
        numbers.append(count[disc])
    rows = {
        "TITLE": [line.title for line in lines],
        "ARTIST": [line.artist or artist.strip() for line in lines],
        "TRACK": [f"{n}/{count[d]}" for n, d in zip(numbers, discs)],
        "DISCNUMBER": [f"{d}/{last}" if last > 1 else "" for d in discs],
    }
    found.fields.update({name: [""] for name in _OTHER_IDS})
    for name, values in rows.items():
        if any(values):
            found.fields[name] = values
            found.per_track.add(name)
    found.fields[LIST_MARK] = ["pasted"]        # marks the album as tagged, it has no ID anywhere
    if last == 1:
        found.fields["DISCNUMBER"] = [""]
    return found
