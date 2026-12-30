"""The fields the tag panel offers, with names and a line of explanation in plain language.

The texts are German, like every text in the code; ``tr`` turns them into the language of the
app when they are shown. A field the catalog does not know still works in the panel: it just
shows the name the user gave it.
"""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class CatalogField:
    field: str          # tag name, e.g. MUSICBRAINZ_ALBUMID
    name: str           # label in the panel
    hint: str           # one line: what the field holds
    group: str
    size: int = 12      # width in twelfths of the panel
    link: str = ""      # address of the page for the value, "{}" stands for it


BASICS = "Grundangaben"
PEOPLE = "Mitwirkende"
RELEASE = "Veröffentlichung"
IDS = "Kennungen für Datenbanken"
SORTING = "Sortieren"
MORE = "Weiteres"
GROUPS = (BASICS, PEOPLE, RELEASE, IDS, SORTING, MORE)

CATALOG: tuple[CatalogField, ...] = (
    CatalogField("TITLE", "Titel", "Name des Stücks", BASICS),
    CatalogField("ARTIST", "Interpret", "Wer das Stück spielt oder singt", BASICS),
    CatalogField("ALBUM", "Album", "Name des Albums", BASICS),
    CatalogField("YEAR", "Jahr", "Wann diese Ausgabe erschien", BASICS, 3),
    CatalogField("TRACK", "Track", "Nummer des Stücks auf der CD oder Platte", BASICS, 3),
    CatalogField("DISCNUMBER", "Disc-Nummer", "Welche CD eines Sets, z. B. 2", BASICS, 4),
    CatalogField("COMMENT", "Kommentar", "Freier Text zum Stück", BASICS),
    CatalogField("SETSUBTITLE", "Disc-Titel", "Name einer einzelnen CD im Set, z. B. „Bonus“", BASICS),
    CatalogField("SUBTITLE", "Untertitel", "Zusatz zum Titel, z. B. „Live“", BASICS),
    CatalogField("GROUPING", "Gruppierung", "Fasst Stücke zusammen, z. B. die Sätze eines Werks", BASICS),
    CatalogField("ALBUMARTIST", "Album-Interpret", "Wer auf dem Albumcover steht", PEOPLE),
    CatalogField("COMPOSER", "Komponist", "Wer die Musik geschrieben hat", PEOPLE),
    CatalogField("LYRICIST", "Texter", "Wer den Text geschrieben hat", PEOPLE),
    CatalogField("CONDUCTOR", "Dirigent", "Wer das Orchester leitet", PEOPLE),
    CatalogField("ORIGARTIST", "Original-Interpret", "Bei einer Coverversion: wer das Stück zuerst spielte", PEOPLE),
    CatalogField("PUBLISHER", "Label/Verlag", "Die Plattenfirma", RELEASE),
    CatalogField("CATALOGNUMBER", "Katalognummer", "Nummer der Ausgabe beim Label, z. B. LBL 001", RELEASE),
    CatalogField("BARCODE", "Barcode", "Die Zahl unter dem Strichcode auf der Hülle", RELEASE),
    CatalogField("MUSICBRAINZ_ALBUMRELEASECOUNTRY", "Erscheinungsland", "Wo diese Ausgabe herauskam", RELEASE, 6),
    CatalogField("MEDIATYPE", "Medium", "CD, Vinyl, Kassette …", RELEASE, 6),
    CatalogField("MUSICBRAINZ_ALBUMTYPE", "Albumtyp", "Album, Single, EP, Live …", RELEASE),
    CatalogField("ORIGYEAR", "Original-Jahr", "Wann das Album zuerst erschien", RELEASE, 4),
    CatalogField("COMPILATION", "Sampler", "1, wenn das Album von verschiedenen Interpreten ist", RELEASE, 4),
    CatalogField("COPYRIGHT", "Copyright", "Wem die Rechte gehören", RELEASE),
    CatalogField("LANGUAGE", "Sprache", "Sprache des Textes, z. B. deu oder eng", RELEASE, 4),
    CatalogField("MUSICBRAINZ_ALBUMID", "MusicBrainz-Ausgabe", "Die genaue CD oder Platte auf MusicBrainz", IDS,
                 link="https://musicbrainz.org/release/{}"),
    CatalogField("MUSICBRAINZ_RELEASEGROUPID", "MusicBrainz-Album (alle Ausgaben)",
                 "Fasst alle Ausgaben eines Albums auf MusicBrainz zusammen", IDS,
                 link="https://musicbrainz.org/release-group/{}"),
    CatalogField("MUSICBRAINZ_TRACKID", "MusicBrainz-Aufnahme", "Die Aufnahme dieses Stücks auf MusicBrainz", IDS,
                 link="https://musicbrainz.org/recording/{}"),
    CatalogField("MUSICBRAINZ_ARTISTID", "MusicBrainz-Interpret", "Der Interpret auf MusicBrainz", IDS,
                 link="https://musicbrainz.org/artist/{}"),
    CatalogField("MUSICBRAINZ_ALBUMARTISTID", "MusicBrainz-Album-Interpret", "Der Album-Interpret auf MusicBrainz",
                 IDS, link="https://musicbrainz.org/artist/{}"),
    CatalogField("DISCOGS_RELEASE_ID", "Discogs-Ausgabe", "Die genaue CD oder Platte auf Discogs", IDS,
                 link="https://www.discogs.com/release/{}"),
    CatalogField("APPLE_ALBUM_ID", "Apple-Music-Album", "Das Album auf Apple Music", IDS,
                 link="https://music.apple.com/album/{}"),
    CatalogField("ISRC", "ISRC", "Weltweite Kennung einer Aufnahme", IDS),
    CatalogField("ASIN", "Amazon-Kennung (ASIN)", "Die Nummer des Albums bei Amazon", IDS),
    CatalogField("ARTISTSORT", "Interpret zum Sortieren", "z. B. „Band, The“ statt „The Band“", SORTING),
    CatalogField("ALBUMARTISTSORT", "Album-Interpret zum Sortieren", "z. B. „Band, The“ für den Album-Interpreten", SORTING),
    CatalogField("ALBUMSORT", "Album zum Sortieren", "Ordnet das Album unter einem anderen Namen ein", SORTING),
    CatalogField("TITLESORT", "Titel zum Sortieren", "Ordnet das Stück unter einem anderen Namen ein", SORTING),
    CatalogField("COMPOSERSORT", "Komponist zum Sortieren", "z. B. „Bach, Johann Sebastian“", SORTING),
    CatalogField("BPM", "Tempo (BPM)", "Schläge pro Minute", MORE, 4),
    CatalogField("INITIALKEY", "Tonart", "z. B. Am oder 8A", MORE, 4),
    CatalogField("ENCODEDBY", "Kodiert von", "Programm oder Person, die die Datei erstellt hat", MORE),
    CatalogField("UNSYNCEDLYRICS", "Liedtext", "Der Text des Stücks", MORE),
)

_BY_FIELD = {c.field: c for c in CATALOG}

# Labels of earlier versions: a panel that still carries one shows the plain name instead.
_OLD_NAMES = {"MusicBrainz Album-ID": "MUSICBRAINZ_ALBUMID"}

_MNEMONIC = re.compile(r"&(?=[^&])")


def find(field: str) -> CatalogField | None:
    return _BY_FIELD.get(field.upper())


def label(name: str, field: str) -> str:
    """The German label of a panel field: a label of an earlier version becomes the plain name,
    any other one stays as the user gave it."""
    entry = find(field)
    if entry is not None and _OLD_NAMES.get(_MNEMONIC.sub("", name)) == entry.field:
        return entry.name
    return name


def link(field: str, value: str) -> str:
    """The page of an ID on MusicBrainz, Discogs or Apple Music; "" for another field or no single plain ID."""
    entry = find(field)
    value = value.strip()
    if entry is None or not entry.link or not re.fullmatch(r"[0-9A-Za-z-]+", value):
        return ""
    return entry.link.format(value)


def grouped(query: str = "", hidden: set[str] | None = None, translate=lambda s: s) -> list[tuple[str, list[CatalogField]]]:
    """The catalog by group, in order. ``query`` keeps the fields whose name, explanation or
    tag name contain it (translated and German both count); ``hidden`` leaves fields out."""
    q = query.strip().lower()
    hidden = hidden or set()
    out = []
    for group in GROUPS:
        items = [c for c in CATALOG if c.group == group and c.field not in hidden
                 and (not q or any(q in s.lower() for s in (c.name, c.hint, c.field,
                                                             translate(c.name), translate(c.hint))))]
        if items:
            out.append((group, items))
    return out
