"""The order of the tag sources for the automatic: the first that finds an album for certain wins.

Saved by name, so a source PsyTags brings later joins at the end. A source without what it
needs (Discogs without a token) is skipped, as is one that is switched off.
"""
from __future__ import annotations

from .. import config

MUSICBRAINZ = "MusicBrainz"
DISCOGS = "Discogs"
NAMES = (MUSICBRAINZ, DISCOGS)          # the order before anyone changed it
_ORDER_KEY = "tagorder/order"
_OFF_KEY = "tagorder/off"


def arranged() -> list[tuple[str, bool]]:
    """(name, on) of all tag sources in the saved order."""
    s = config.settings()
    saved = [n for n in config.string_list(s, _ORDER_KEY) if n in NAMES]
    off = set(config.string_list(s, _OFF_KEY))
    return [(n, n not in off) for n in saved + [n for n in NAMES if n not in saved]]


def save_arrangement(sources: list[tuple[str, bool]]) -> None:
    s = config.settings()
    s.setValue(_ORDER_KEY, [n for n, _on in sources])
    s.setValue(_OFF_KEY, [n for n, on in sources if not on])


def order_text() -> str:
    """The sources that are on, as the automatic asks them: "Discogs, MusicBrainz"."""
    return ", ".join(n for n, on in arranged() if on)


def _source(name: str):
    from . import discogs, musicbrainz
    if name == MUSICBRAINZ:
        return musicbrainz.Source()
    return discogs.from_settings()


def ready() -> list[str]:
    """The names of the sources the automatic would ask, in order: on and set up."""
    return [n for n, on in arranged() if on and _source(n) is not None]


def put_first(name: str) -> None:
    """``name`` moves to the top and is switched on; the others keep their order."""
    rest = [(n, on) for n, on in arranged() if n != name]
    save_arrangement([(name, True)] + rest)


def sources():
    """(first source, the others in order) for the automatic. MusicBrainz stands in when no
    source is on and set up, so a run never has nothing to ask."""
    found = [s for s in (_source(n) for n in ready()) if s is not None]
    if not found:
        found = [_source(MUSICBRAINZ)]
    return found[0], found[1:]
