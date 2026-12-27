"""Automatic album choice from a tag source: candidates, lookups, and what gets written."""
from __future__ import annotations

import itertools
import os
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from ..albumorder import is_disc_folder, numbered_folders
from ..i18n import tr
from . import albummatch, coverfetch, http
from .albummatch import Decision, FileInfo, Match, Release
from .base import Album, TagSource

MAX_CANDIDATES = 8


def _first(track, name: str) -> str:
    values = track.get(name)
    return values[0] if values else ""


def track_count(row: dict, n_files: int | None = None) -> int | None:
    """Tracks of a search result. With ``n_files``: of a release with video media only the
    audio tracks, unless there are files for every track (see ``for_files``)."""
    m = re.match(r"\s*(\d+)", row.get("Tracks", ""))
    count = int(m.group(1)) if m else None
    audio = row.get("_audio_tracks", "")
    if audio.isdecimal() and n_files is not None and (count is None or n_files < count):
        return int(audio)
    return count


def _dvd_tracks_possible(row: dict, n_files: int) -> bool:
    """More files than the CDs of a release with a DVD have: some may be tracks of the DVD."""
    audio, whole = row.get("_audio_tracks", ""), re.match(r"\s*(\d+)", row.get("Tracks", ""))
    return audio.isdecimal() and whole is not None and int(audio) < n_files < int(whole.group(1))


def for_files(album: Album, n_files: int) -> Album:
    """A release with a DVD beside its CDs: the files of a rip are the CDs, so only the audio
    media count. The whole release stays when there are files for every track."""
    slim = album.audio_only
    return slim if slim is not None and n_files < album.tracks else album


def _release_of(album: Album, indexes: list[int]) -> Release:
    return Release(None, [album.value("TITLE", i) for i in indexes],
                   [albummatch.seconds(album.lengths[i]) if i < len(album.lengths) else None for i in indexes],
                   media=[_disc(album, i) for i in indexes])


def _disc(album: Album, i: int) -> str:
    return album.value("DISCNUMBER", i).split("/")[0]


def _subset(album: Album, indexes: list[int]) -> Album:
    """The tracks ``indexes`` of a release; their numbers stay those of the whole release."""
    out = Album(tracks=len(indexes), cover_url=album.cover_url, partial=True,
                lengths=[album.lengths[i] if i < len(album.lengths) else "" for i in indexes],
                video_tracks=[n for n, i in enumerate(indexes) if i in set(album.video_tracks)])
    out.per_track = set(album.per_track)
    out.fields = {k: [album.value(k, i) for i in indexes] if k in album.per_track else list(v)
                  for k, v in album.fields.items()}
    return out


def with_video_tracks(album: Album, tracks: list) -> Album | None:
    """A release with a DVD beside its CDs and more files than CD tracks: the CD tracks plus
    the DVD tracks whose titles the files without a CD track have. None if no file fits one."""
    slim = album.audio_only
    if slim is None or not album.video_tracks or not slim.tracks < len(tracks) < album.tracks:
        return None
    infos = file_infos(tracks)
    video = album.video_tracks
    cd = [i for i in range(album.tracks) if i not in set(video)]
    on_cd = {f for f, _t, s in albummatch.align(infos, _release_of(album, cd)) if s >= albummatch.THRESHOLD}
    extra = [info for f, info in enumerate(infos) if f not in on_cd]
    fits = [video[t] for _f, t, s in albummatch.align(extra, _release_of(album, video)) if s >= albummatch.THRESHOLD]
    return _subset(album, sorted(cd + fits)) if fits else None


def _leftover_count(tracks: list, album: Album) -> int | None:
    """Files without a track if ``album`` fits the files, None if it does not."""
    m = albummatch.match_release(file_infos(tracks), _release_of(album, list(range(album.tracks))))
    return len(m.leftovers) if isinstance(m, Match) else None


def for_tracks(album: Album, tracks: list) -> Album:
    """``for_files``, but DVD tracks that files fit count as well when that leaves fewer files over."""
    slim = for_files(album, len(tracks))
    dvd = with_video_tracks(album, tracks)
    if dvd is None:
        return slim
    with_dvd, without = _leftover_count(tracks, dvd), _leftover_count(tracks, slim)
    return dvd if with_dvd is not None and (without is None or with_dvd < without) else slim


def is_digital(row: dict) -> bool:
    return "digital" in row.get("Format", "").lower()


def _score(row: dict) -> int:
    m = re.match(r"\s*(\d+)", row.get("Score", ""))
    return int(m.group(1)) if m else 0


def tag_total(tracks: list) -> int | None:
    """The track count of the edition the files come from, when their tags tell one ("4/18",
    TRACKTOTAL) that is larger than the number of files: some songs of it are missing."""
    totals = set()
    for t in tracks:
        total = _first(t, "TRACK").partition("/")[2] or _first(t, "TRACKTOTAL") or _first(t, "TOTALTRACKS")
        if total.strip().isdecimal():
            totals.add(int(total))
    if len(totals) != 1:
        return None
    total = totals.pop()
    return total if total > len(tracks) else None


def digital_first(rows: list[dict], n_files: int, prefer_digital: bool = True,
                  total: int | None = None) -> list[dict]:
    """Search results by score; among equal scores, the edition with the track count of the
    tags (``tag_total``) and then digital editions of the right size on top."""
    sizes = {n_files, total or n_files}

    def key(r):
        other_size = total is not None and track_count(r, n_files) != total
        return -_score(r), other_size, prefer_digital and not (is_digital(r) and track_count(r, n_files) in sizes)
    return sorted(rows, key=key)


# the tag in which a source keeps the release it was tagged from; only its own ID is a candidate
RELEASE_FIELD = {"MusicBrainz": "MUSICBRAINZ_ALBUMID", "Discogs": "DISCOGS_RELEASE_ID", "Apple Music": "APPLE_ALBUM_ID"}


def own_release_id(src: TagSource, track) -> str:
    """The release the files were tagged from at ``src``; an ID of another source means nothing there."""
    field = RELEASE_FIELD.get(getattr(src, "name", ""))
    return _first(track, field) if field else ""


def candidate_rows(matches: list, n_files: int, mbid: str = "", prefer_digital: bool = True) -> list[dict]:
    """Releases worth a lookup: a track count that can work, no leftover files first,
    digital editions first within that. One track more than files can work too: the search
    counts a hidden track before the first one (pregap). An ID from the tags is one more candidate."""
    lowest = n_files - min(albummatch.MAX_LEFTOVERS, n_files // 4)
    fit = [m.row for m in matches                   # a search may not tell the count: the lookup will
           if (c := track_count(m.row, n_files)) is None or lowest <= c <= n_files + 1
           or _dvd_tracks_possible(m.row, n_files)]
    fit.sort(key=lambda r: (track_count(r, n_files) != n_files, (track_count(r, n_files) or 0) > n_files,
                            prefer_digital and not is_digital(r)))
    if mbid and not any(mbid.lower() in r.get("_url", "").lower() for r in fit):
        fit.insert(0, {"_url": mbid})
    return fit[:MAX_CANDIDATES]


def file_infos(tracks: list) -> list[FileInfo]:
    out = []
    for t in tracks:
        artist = _first(t, "ARTIST") or _first(t, "ALBUMARTIST")
        length = getattr(getattr(t.data, "info", None), "length", 0) or 0
        info = albummatch.file_info(t, _first(t, "TITLE"), t.filename, artist, length)
        info.folder = getattr(t, "folder", "")
        out.append(info)
    return out


def to_release(album: Album, row: dict, tight: bool = False, prefer_digital: bool = True) -> Release:
    n = album.tracks
    lengths = [albummatch.seconds(album.lengths[i]) if i < len(album.lengths) else None for i in range(n)]
    return Release(album, [album.value("TITLE", i) for i in range(n)], lengths,
                   album.value("YEAR", 0)[:4], prefer_digital and is_digital(row), tight,
                   [_disc(album, i) for i in range(n)])


@dataclass
class AutoResult:
    match: Match | None
    reason: str = ""

    @property
    def album(self) -> Album | None:
        return self.match.release.key if self.match else None


def _title_steps(album: str) -> list[str]:
    """Further titles to search: first without edition notes, then without notes like "(Live)"."""
    steps = []
    base = albummatch.base_title(album)
    if base and base != album.strip():
        steps.append(base)
    bare = albummatch.base_title(album, True)
    if bare and bare != base:
        steps.append(bare)
    return steps


def fallback_searches(src: TagSource, tracks: list) -> list[list[str]]:
    """Search values without the notes behind the album title, most specific first."""
    return [src.prefill(tracks, title) for title in _title_steps(_first(tracks[0], "ALBUM"))]


def needs_second_search(rows: list[dict], tracks: list) -> bool:
    """True if the results contain nothing that looks like this album."""
    artist = _first(tracks[0], "ALBUMARTIST") or _first(tracks[0], "ARTIST")
    return not coverfetch.rank(rows, _first(tracks[0], "ALBUM"), artist, len(tracks))


def find_album(src: TagSource, tracks: list, strict: bool = False, prefer_digital: bool = True) -> AutoResult:
    """Search and decide; if that fails or leaves files without a track, again without the
    notes behind the album title: the words of a note can hide the edition that fits.
    ``strict``: for a source besides MusicBrainz, every track must have a known length.
    ``prefer_digital``: among equally good editions the digital one wins.
    Raises http.FetchError."""
    album = _first(tracks[0], "ALBUM")
    if not album:
        return AutoResult(None, tr("Kein Album-Tag"))
    result = _search(src, tracks, album, src.prefill(tracks), album, strict, prefer_digital)
    for title in _title_steps(album):
        if result.match is not None and not result.match.leftover_keys:
            break
        step = _search(src, tracks, title, src.prefill(tracks, title), album, strict, prefer_digital)
        if step.match is not None and (result.match is None or len(step.match.leftover_keys) < len(result.match.leftover_keys)):
            result = step
        elif result.match is None:
            result = AutoResult(None, step.reason or result.reason)
    return result


def find_with_fallback(src: TagSource, fallbacks: TagSource | list | None, tracks: list,
                       prefer_digital: bool = True) -> tuple[TagSource, AutoResult]:
    """(source that decided, result): the ``fallbacks``, one source or several in order, only
    get the albums ``src`` leaves open. A failure must not end the run: the album stays open
    and the reason says why."""
    result = find_album(src, tracks, prefer_digital=prefer_digital)
    if result.match is not None:
        return src, result
    others = fallbacks if isinstance(fallbacks, list) else [fallbacks] if fallbacks is not None else []
    for second in others:
        try:
            # the window says why another source is asked now, not only its requests
            with http.activity(tr("{1} fand nichts Sicheres, jetzt {2}", src.name, second.name)):
                found = find_album(second, tracks, strict=True, prefer_digital=prefer_digital)
        except http.FetchError as e:
            result = AutoResult(None, f"{result.reason} · {e.plain}")
            continue
        if found.match is not None:
            return second, found
    return src, result


_KINDS = {"live": ("live",), "remix": ("remix", "remixes"), "demo": ("demo", "demos")}


def _words(text: str) -> set[str]:
    return set(re.findall(r"\w+", text.casefold()))


def _fits_album(found: Album, album: str, artist: str) -> bool:
    """Same artist, and a title that says "(Live)" never lands on a release of another kind."""
    if not albummatch.same_artist(found.value("ALBUMARTIST", 0), artist):
        return False
    note = albummatch.recording_note(album)
    if not note:
        return True
    forms = next((f for f in _KINDS.values() if note in f), (note,))
    return bool((_words(found.value("MUSICBRAINZ_ALBUMTYPE", 0)) | _words(found.value("ALBUM", 0))) & set(forms))


def _needs_tight_lengths(found: Album, album: str) -> bool:
    """A live release for files whose album tag does not say so: only the lengths can tell
    whether these really are the live recordings and not the studio songs."""
    kind_of_release, in_tag = _words(found.value("MUSICBRAINZ_ALBUMTYPE", 0)), _words(album)
    return any(kind_of_release & set(f) and not in_tag & set(f) for f in _KINDS.values())


def _all_lengths_known(found: Album) -> bool:
    return len(found.lengths) == found.tracks and all(albummatch.seconds(v) for v in found.lengths)


def _load_editions(src: TagSource, rows: list):
    """The albums of ``rows`` in their order: several at once where the source allows it."""
    workers = min(getattr(src, "workers", 1), len(rows))
    if workers > 1:
        with ThreadPoolExecutor(workers) as ex:
            yield from ex.map(src.album, rows)
        return
    for number, row in enumerate(rows, 1):
        with http.activity(tr("Ausgabe {1} von {2}", number, len(rows))):
            album = src.album(row)
        yield album


def _search(src: TagSource, tracks: list, title: str, values: list[str], album: str, strict: bool = False,
            prefer_digital: bool = True) -> AutoResult:
    artist = _first(tracks[0], "ALBUMARTIST") or _first(tracks[0], "ARTIST")
    rows = src.search(values)
    matches = coverfetch.rank(rows, title, artist, len(tracks))
    releases = []
    candidates = candidate_rows(matches, len(tracks), "" if strict else own_release_id(src, tracks[0]),
                                prefer_digital)
    for row, loaded in zip(candidates, _load_editions(src, candidates)):
        found = for_tracks(loaded, tracks)
        if _fits_album(found, album, artist) and (not strict or _all_lengths_known(found)):
            releases.append(to_release(found, row, _needs_tight_lengths(found, album), prefer_digital))
    infos, year = file_infos(tracks), _first(tracks[0], "YEAR")[:4]
    d: Decision | None = None
    plain = _plain_recordings(releases, album)
    if plain:
        d = albummatch.decide(infos, plain, year)
    if d is None or d.match is None:
        d = albummatch.decide(infos, releases, year)
    return AutoResult(d.match, d.reason)


def _plain_recordings(releases: list[Release], album: str) -> list[Release]:
    """For an album tag without a note, the releases without one ("(instrumentals)", "(Live)")
    when there are others: an instrumental edition has the same lengths and would leave two
    track lists. Nothing when there is nothing to leave out."""
    if albummatch.recording_note(album):
        return []
    plain = [r for r in releases if not albummatch.recording_note(r.key.value("ALBUM", 0))]
    return plain if plain and len(plain) < len(releases) else []


def release_year(match: Match) -> str:
    album = match.release.key
    return match.release.year or album.value("ORIGYEAR", 0)[:4]


def match_notes(match: Match) -> list[str]:
    """What the overview should say about an accepted release."""
    return [tr("Letzter Track fehlt: {1}", match.release.titles[-1])] if match.missing_last else []


def release_label(match: Match) -> str:
    """ "Album (Year)", without brackets if the release has no date at all."""
    album, year = match.release.key.value("ALBUM", 0), release_year(match)
    return f"{album} ({year})" if year else album


def plan_for(match: Match, disabled: set[str]) -> list[tuple[object, dict[str, str]]]:
    """(file, {field: value}) like the adjust dialog would produce them."""
    album = match.release.key
    names = [k for k in album.fields if k not in disabled]
    out = []
    for f, t in sorted(match.mapping.items(), key=lambda item: item[1]):
        vals = {k: album.value(k, t) for k in names}
        out.append((match.files[f].key, {k: v for k, v in vals.items() if v != "" or k not in album.per_track}))
    return out


def _media(album: Album) -> list[list[int]]:
    """The track indexes of each medium (disc), in the order of the release."""
    groups: dict[str, list[int]] = {}
    for i in range(album.tracks):
        groups.setdefault(_disc(album, i), []).append(i)
    return list(groups.values())


def _title_hits(infos: list, album: Album, indexes: list[int]) -> list[tuple[int, int]]:
    """(file index, track index) of the files whose titles fit a track among ``indexes``."""
    return [(f, indexes[t]) for f, t, s in albummatch.align(infos, _release_of(album, indexes))
            if s >= albummatch.THRESHOLD]


def _folder_pairs(infos: list, album: Album) -> dict[int, int]:
    return {f: t for f, t, _s in albummatch.folder_pairs(infos, _release_of(album, list(range(album.tracks))))}


def _title_pairs(tracks: list, album: Album) -> dict[int, int]:
    """file index -> track index by title. A folder that is one disc of the release goes there as
    a whole. When the same songs are on several media (a CD with the highlights beside the whole
    concert on DVD), the files are one recording: they go to the medium where most of them fit,
    and only the rest looks at the other media."""
    infos = file_infos(tracks)
    media = _media(album)
    titles = [{albummatch.norm(album.value("TITLE", i)) for i in m} for m in media]
    repeated = any(a & b for a, b in itertools.combinations(titles, 2))
    if not repeated:
        media = [list(range(album.tracks))]
    else:
        media.sort(key=lambda m: -len(_title_hits(infos, album, m)))     # stable: equal ones keep their order
    pairs = _folder_pairs(infos, album)
    taken = set(pairs.values())
    for m in media:
        m = [t for t in m if t not in taken]
        free = [f for f in range(len(infos)) if f not in pairs]
        if not free:
            break
        for f, t in _title_hits([infos[f] for f in free], album, m):
            pairs[free[f]] = t
    return pairs


def prealign(tracks: list, album: Album) -> list:
    """Files in the order of the source's tracks, as far as the titles tell; the rest stands
    behind the last track."""
    return _slots(tracks, max(album.tracks, 1), _title_pairs(tracks, album))


def title_fits(tracks: list, album: Album) -> int:
    """How many files have a title that fits a track of their own."""
    return len(_title_pairs(tracks, album))


_NO_PAIR = 1e6


def _assign(cost: list[list[float]]) -> list[int]:
    """The column of each row with the smallest total cost (Hungarian method, square matrix)."""
    n = len(cost)
    u, v, p, way = [0.0] * (n + 1), [0.0] * (n + 1), [0] * (n + 1), [0] * (n + 1)
    for i in range(1, n + 1):
        p[0], j0 = i, 0
        minv, used = [float("inf")] * (n + 1), [False] * (n + 1)
        while True:
            used[j0] = True
            i0, delta, j1 = p[j0], float("inf"), 0
            for j in range(1, n + 1):
                if not used[j]:
                    cur = cost[i0 - 1][j - 1] - u[i0] - v[j]
                    if cur < minv[j]:
                        minv[j], way[j] = cur, j0
                    if minv[j] < delta:
                        delta, j1 = minv[j], j
            for j in range(n + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while j0:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
    out = [0] * n
    for j in range(1, n + 1):
        if p[j]:
            out[p[j] - 1] = j - 1
    return out


def _length_pairs(tracks: list, album: Album, max_gap: float) -> dict[int, int]:
    """file index -> track index by playing time: the smallest total difference, where every
    pair lies within ``max_gap`` seconds. A matching title outweighs up to
    ``MIN_LENGTH_MARGIN`` seconds, so songs of equal length keep their names; the file order
    breaks what is left."""
    infos = file_infos(tracks)
    titles = [albummatch.variants(album.value("TITLE", i)) for i in range(album.tracks)]
    lengths = [albummatch.seconds(album.lengths[t]) if t < len(album.lengths) else None
               for t in range(album.tracks)]
    size = max(len(infos), album.tracks)
    cost = [[_NO_PAIR] * size for _ in range(size)]
    for f, info in enumerate(infos):
        for t, have in enumerate(lengths):
            if have and info.length and abs(have - info.length) <= max_gap:
                cost[f][t] = (abs(have - info.length)
                              + albummatch.MIN_LENGTH_MARGIN * (1 - albummatch.similarity(info.titles, titles[t]))
                              + 0.001 * abs(f - t))
    return {f: t for f, t in enumerate(_assign(cost)) if f < len(infos) and cost[f][t] < _NO_PAIR}


def _slots(tracks: list, n: int, pairs: dict[int, int]) -> list:
    """The file of each of the ``n`` tracks (None: no file), then the files without a pair: in a
    free track they would be saved with the title of another song. Without any pair there is
    nothing to go by, and the files keep their order."""
    if not pairs:
        return list(tracks) + [None] * (n - len(tracks))
    slots: list = [None] * n
    for f, t in pairs.items():
        slots[t] = tracks[f]
    return slots + [t for i, t in enumerate(tracks) if i not in pairs]


# Seconds a file must gain to leave the track of its title for another one: a live recording
# runs a few seconds off everywhere, a shifted name puts a file on a different song.
SHIFT_GAIN = 10.0


def align_by_length(tracks: list, album: Album, max_gap: float = 3.0) -> list:
    """Files in the order of the source's tracks by their playing time, for files whose names do
    not fit their sound. A file whose title fits a track leaves it only for a track within
    ``max_gap`` seconds that is ``SHIFT_GAIN`` seconds closer, and only on the same medium when
    the release has the same songs on several; a file without a fitting title goes to the
    closest length. The smallest total difference wins; files without any pair stand
    behind the last track."""
    tracks = [t for t in tracks if t is not None]
    infos = file_infos(tracks)
    by_title = _title_pairs(tracks, album)
    media = _media(album)
    medium_of = {t: n for n, m in enumerate(media) for t in m}
    titles = [{albummatch.norm(album.value("TITLE", i)) for i in m} for m in media]
    repeated = any(a & b for a, b in itertools.combinations(titles, 2))
    names = [albummatch.variants(album.value("TITLE", i)) for i in range(album.tracks)]
    lengths = [albummatch.seconds(album.lengths[t]) if t < len(album.lengths) else None
               for t in range(album.tracks)]
    size = max(len(infos), album.tracks)
    cost = [[_NO_PAIR] * size for _ in range(size)]
    for f, info in enumerate(infos):
        own = by_title.get(f)
        for t, have in enumerate(lengths):
            gap = abs(have - info.length) if have and info.length else None
            if t == own:
                cost[f][t] = gap or 0.0
            elif gap is not None and gap <= max_gap                     and (own is None or not repeated or medium_of[t] == medium_of[own]):
                cost[f][t] = (gap + (SHIFT_GAIN if own is not None else 0.0)
                              + albummatch.MIN_LENGTH_MARGIN * (1 - albummatch.similarity(info.titles, names[t]))
                              + 0.001 * abs(f - t))
    pairs = {f: t for f, t in enumerate(_assign(cost)) if f < len(infos) and cost[f][t] < _NO_PAIR}
    return _slots(tracks, max(album.tracks, 1), pairs)


def initial_align(tracks: list, album: Album, max_gap: float = 3.0) -> list:
    """The first order of the track check: folders that are one disc of the release stay together.
    Else, when every file finds a track of its length, the sound decides (names may be shifted by
    an old tagging), otherwise the titles."""
    tracks = [t for t in tracks if t is not None]
    if len(_folder_pairs(file_infos(tracks), album)) == len(tracks):
        return prealign(tracks, album)
    if tracks and len(tracks) <= album.tracks:
        pairs = _length_pairs(tracks, album, max_gap)
        if len(pairs) == len(tracks):
            return _slots(tracks, max(album.tracks, 1), pairs)
    return prealign(tracks, album)


def _numbered(tracks: list) -> dict[str, str]:
    return numbered_folders((t.folder, albummatch.norm(albummatch.base_title(_first(t, "ALBUM")))) for t in tracks)


def numbered_discs(tracks: list) -> frozenset[str]:
    """The folders named only 1, 2, 3 that are the discs of one album. Their names alone do not
    tell, so renaming has to ask before the files move."""
    return frozenset(_numbered(tracks))


def group_albums(tracks: list) -> list[list]:
    """One album per folder and album name (case, spaces and edition notes aside); disc folders (CD1, Disc 2) of an album belong
    together, and so do folders named only 1, 2, 3. Album folders side by side never merge on their own; albums merged in the list
    share an ``album_link`` and stay one album."""
    groups: dict[tuple, list] = {}
    numbered = _numbered(tracks)
    for t in tracks:
        link = getattr(t, "album_link", None)
        if link is not None:
            groups.setdefault(("link", link), []).append(t)
            continue
        # In one folder, "Band and Album", "Band And Album " and "Band and Album
        # (Bonus Tracks)" name the same album; clearly other names stay apart
        album = albummatch.base_title(_first(t, "ALBUM"))
        folder, album = t.folder, " ".join(album.split()).casefold()
        if folder in numbered:
            key = (os.path.dirname(folder), numbered[folder], "discs")
        elif is_disc_folder(folder):
            key = (os.path.dirname(folder), album, "discs")
        else:
            key = (folder, album)
        groups.setdefault(key, []).append(t)
    return list(groups.values())


def album_folder(tracks: list) -> str:
    """The folder of an album from ``group_albums``; disc folders count as their parent."""
    folder = tracks[0].folder
    if is_disc_folder(folder) or folder in numbered_folders((t.folder, "album") for t in tracks):
        return os.path.dirname(folder)
    return folder


# What one release gives every file alike; a file added to a tagged album may take it over
ALBUM_FIELDS = ("MUSICBRAINZ_ALBUMID", "MUSICBRAINZ_RELEASEGROUPID", "MUSICBRAINZ_ALBUMARTISTID",
                "MUSICBRAINZ_ALBUMTYPE", "MUSICBRAINZ_ALBUMRELEASECOUNTRY", "ALBUMARTIST",
                "ALBUMARTISTSORT", "ORIGYEAR", "YEAR", "ASIN", "CATALOGNUMBER", "PUBLISHER", "BARCODE",
                "COMPILATION")
# Belongs to the artist of a song: only from files of the same artist
ARTIST_FIELDS = ("ARTISTSORT", "MUSICBRAINZ_ARTISTID")


def _shared(tracks: list, name: str) -> list[str]:
    """The value all ``tracks`` have alike, else nothing."""
    values = {tuple(t.get(name)) for t in tracks}
    return list(values.pop()) if len(values) == 1 else []


def album_gaps(tracks: list) -> list[tuple]:
    """Files of an album without a MusicBrainz release while the others have one, e.g. bonus
    tracks added later: (file, values from the others). Only empty fields are filled; nothing
    when the tagged files belong to different releases."""
    tagged = [t for t in tracks if _first(t, "MUSICBRAINZ_ALBUMID")]
    bare = [t for t in tracks if not _first(t, "MUSICBRAINZ_ALBUMID")]
    if not tagged or not bare or len({_first(t, "MUSICBRAINZ_ALBUMID") for t in tagged}) != 1:
        return []
    plan = []
    for t in bare:
        values = {}
        same_artist = [s for s in tagged if s.get("ARTIST") == t.get("ARTIST")]
        for names, source in ((ALBUM_FIELDS, tagged), (ARTIST_FIELDS, same_artist)):
            for name in names:
                shared = _shared(source, name) if source else []
                if shared and not t.get(name):
                    values[name] = shared
        plan.append((t, values))
    return plan


def attach_strays(entries: list) -> list:
    """A few files the run could not place, in the folder of an album it finished (a bonus track
    whose album tag differs, say), are that album's files without a track and not an album of
    their own; left alone, they would stay unnoticed beside the renamed album. A folder with two
    finished albums keeps its open rows: it is not clear which album they belong to."""
    finished: dict[str, list] = {}
    for e in entries:
        if e.ok and e.tracks:
            finished.setdefault(album_folder(e.tracks), []).append(e)
    out = []
    for e in entries:
        hosts = finished.get(album_folder(e.tracks), []) if not e.ok and e.tracks else []
        if len(hosts) == 1 and len(e.tracks) <= albummatch.MAX_LEFTOVERS:
            hosts[0].leftovers.extend(t for t in e.tracks if not any(t is x for x in hosts[0].leftovers))
            continue
        out.append(e)
    return out


def merge_batch(old: list, new: list) -> list:
    """The overview after a second run over some of its albums: a new row takes the place of the
    row with the same files, the other albums stay; an album not yet listed comes at the end."""
    out = list(old)
    for entry in new:
        ids = {id(t) for t in entry.tracks}
        at = [i for i, e in enumerate(out) if any(id(t) in ids for t in e.tracks)]
        if not at:
            out.append(entry)
            continue
        out[at[0]] = entry
        for i in reversed(at[1:]):
            del out[i]
    return out


def album_title(tracks: list) -> str:
    t = tracks[0]
    album = _first(t, "ALBUM")
    artist = _first(t, "ALBUMARTIST") or _first(t, "ARTIST")
    return f"{artist} - {album}" if artist and album else album or os.path.basename(t.folder)


@dataclass
class BatchEntry:
    title: str
    tracks: list
    ok: bool
    detail: str
    leftovers: list = field(default_factory=list)
    cover: str | None = None           # cover source: None did not run, "" worked, else why not
    genres: str | None = None          # Last.fm: same meaning
    cover_seen: list | None = None     # the front covers when the cover step failed
    genres_seen: list | None = None    # the genres when the genre step failed
    source: str = ""                   # the tag source that tagged the album
    by_sound: bool = False             # recognized by its sound (AcoustID), not by its tags


def needs_check(entry) -> bool:
    """Tagged, but files without a track are still in the album: not done until they are dealt with."""
    return entry.ok and bool(entry.leftovers)


def by_sound_count(entries) -> int:
    return sum(1 for e in entries if getattr(e, "by_sound", False))


def open_to_hear(entries) -> list:
    """Open albums the fingerprint has not been tried on yet."""
    return [e for e in entries if not e.ok and not getattr(e, "by_sound", False)]


def run_counts(entries) -> tuple[int, int, int]:
    """(done, to check, open) albums of a run."""
    check = sum(1 for e in entries if needs_check(e))
    done = sum(1 for e in entries if e.ok) - check
    return done, check, len(entries) - done - check
