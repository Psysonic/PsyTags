"""The release types of MusicBrainz: one main type and any number of extra ones.

They are stored as one value, e.g. ``Album, Compilation``. Servers like Navidrome split the
field on "," only. Reading also takes ";" and several values. The names are the ones of
MusicBrainz in every language of the app, because they end up in the file.
https://musicbrainz.org/doc/Release_Group/Type
"""
from __future__ import annotations

import re

FIELD = "MUSICBRAINZ_ALBUMTYPE"
SEPARATOR = ", "
PRIMARY = ("Album", "Single", "EP", "Broadcast", "Other")
SECONDARY = ("Compilation", "Soundtrack", "Spokenword", "Interview", "Audiobook", "Audio drama", "Live",
             "Remix", "DJ-mix", "Mixtape/Street", "Demo", "Field recording")


def _key(name: str) -> str:
    return re.sub(r"[\W_]+", "", name.casefold())


_NAMES = {_key(n): n for n in PRIMARY + SECONDARY}


def known(name: str) -> bool:
    return name in PRIMARY or name in SECONDARY


def parse(text: str) -> list[str]:
    """The types in ``text``, each once and in the spelling of MusicBrainz; unknown ones stay as they are."""
    out: list[str] = []
    for part in re.split(r"\\\\|[,;]", text):
        part = part.strip()
        name = _NAMES.get(_key(part), part)
        if name and name not in out:
            out.append(name)
    return out


def join(types: list[str]) -> str:
    return SEPARATOR.join(types)


def toggle(types: list[str], name: str) -> list[str]:
    """Add ``name`` or take it away. A main type replaces the one before, also a misspelled one in
    the first place."""
    if name in types:
        return [t for t in types if t != name]
    if name not in PRIMARY:
        return [*types, name]
    rest = [t for t in types if t not in PRIMARY]
    if len(rest) == len(types) and rest and not known(rest[0]):
        rest = rest[1:]
    return [name, *rest]
