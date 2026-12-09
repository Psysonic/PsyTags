"""Albums recognized by their sound: Chromaprint fingerprints, looked up at AcoustID.

AcoustID knows which MusicBrainz recordings a fingerprint belongs to and on which releases
they are. PsyTags then reads those releases from MusicBrainz as usual, so an album found
this way is tagged like any other MusicBrainz match. Only the fingerprints leave the
computer, never the audio.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import time
from collections import Counter
from dataclasses import dataclass, field

from .. import config
from ..i18n import tr
from . import http

LOOKUP_URL = "https://api.acoustid.org/v2/lookup"
LINK_URL = "https://api.acoustid.org/v2/user/request_link"
STATUS_URL = "https://api.acoustid.org/v2/user/link_status"
MIN_SCORE = 0.8                     # below this a match is a guess
MAX_RELEASES = 6                    # releases read from MusicBrainz per album, most frequent first
_INTERVAL = 0.34                    # AcoustID allows three requests a second
# The application key belongs to the app. The release packages bring one, like the Last.fm key
# (packaging/psytags.spec writes it into this file); a build from source sets PSYTAGS_ACOUSTID_KEY.
KEY_ENV = "PSYTAGS_ACOUSTID_KEY"
KEY_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "acoustid.key")
USER_KEY = "acoustid/user_key"      # the user's own key, from linking the account
ENABLED = "acoustid/enabled"        # ask AcoustID when the tag sources find nothing certain

_lock = threading.Lock()
_last_call = [0.0]


class AcoustIDError(http.FetchError):
    pass


class NotSetUp(AcoustIDError):
    """fpcalc or the app key is missing: no file of the album can be heard."""


# ------------------------------------------------------------------ keys and settings
def app_key() -> str:
    key = os.environ.get(KEY_ENV, "").strip()
    if key:
        return key
    try:
        with open(KEY_FILE, encoding="utf-8") as fh:
            return fh.read().strip()
    except OSError:
        return ""


def user_key() -> str:
    return str(config.settings().value(USER_KEY, "") or "").strip()


def set_user_key(key: str) -> None:
    config.settings().setValue(USER_KEY, key)


def enabled() -> bool:
    return config.settings().value(ENABLED, True) not in (False, "false", "0", 0)


def set_enabled(on: bool) -> None:
    config.settings().setValue(ENABLED, bool(on))


def fpcalc_path() -> str | None:
    """The fpcalc inside the package first, then one installed on the system."""
    name = "fpcalc.exe" if sys.platform == "win32" else "fpcalc"
    package = getattr(sys, "_MEIPASS", "")
    bundled = os.path.join(package, "fpcalc", name) if package else ""
    if bundled and os.path.isfile(bundled):
        return bundled
    return os.environ.get("PSYTAGS_FPCALC") or shutil.which("fpcalc")


def ready() -> bool:
    """Everything there for the automatic: switched on, an app key and fpcalc."""
    return enabled() and bool(app_key()) and fpcalc_path() is not None


# ------------------------------------------------------------------ fingerprints
@dataclass
class Print:
    duration: int
    fingerprint: str


def parse_fpcalc(output: str) -> Print:
    """The JSON line ``fpcalc -json`` prints."""
    data = json.loads(output.strip().splitlines()[-1])
    return Print(int(round(float(data["duration"]))), str(data["fingerprint"]))


def fingerprint(path: str, run=subprocess.run) -> Print:
    exe = fpcalc_path()
    if not exe:
        raise NotSetUp(tr("Für das Erkennen am Klang fehlt das Programm fpcalc."))
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    p = run([exe, "-json", "-length", "120", path], capture_output=True, text=True, creationflags=flags)
    if p.returncode != 0 or not p.stdout.strip():
        raise AcoustIDError(tr("Diese Datei ließ sich nicht anhören: {1}", os.path.basename(path)))
    return parse_fpcalc(p.stdout)


# ------------------------------------------------------------------ lookup
@dataclass
class Recording:
    id: str
    title: str = ""
    artist: str = ""
    releases: list[str] = field(default_factory=list)


@dataclass
class Heard:
    """What AcoustID knows about one file: the recordings of its best result."""
    score: float
    recordings: list[Recording]


def _polite(call):
    with _lock:
        wait = _last_call[0] + _INTERVAL - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _last_call[0] = time.monotonic()
    return call()


def _artist(credits) -> str:
    names = []
    for a in credits or []:
        if isinstance(a, dict) and a.get("name"):
            names.append(a["name"] + (a.get("joinphrase") or ""))
    text = "".join(names).strip()
    return text or ", ".join(a.get("name", "") for a in credits or [] if isinstance(a, dict))


def _ids(items) -> list[str]:
    out = []
    for item in items or []:
        value = item.get("id") if isinstance(item, dict) else item
        if isinstance(value, str) and value:
            out.append(value)
    return out


def parse_lookup(text: str) -> Heard | None:
    """The best result of a lookup, or None when nothing is good enough."""
    data = json.loads(text)
    if data.get("status") != "ok":
        message = (data.get("error") or {}).get("message", "")
        raise AcoustIDError(tr("AcoustID hat die Anfrage abgelehnt: {1}", message) if message
                            else tr("AcoustID hat keine lesbare Antwort geliefert"))
    results = sorted(data.get("results") or [], key=lambda r: -float(r.get("score") or 0))
    for r in results:
        score = float(r.get("score") or 0)
        recordings = [Recording(rec["id"], rec.get("title", ""), _artist(rec.get("artists")),
                                _ids(rec.get("releases")))
                      for rec in r.get("recordings") or [] if isinstance(rec, dict) and rec.get("id")]
        if score >= MIN_SCORE and recordings:
            return Heard(score, recordings)
    return None


def lookup(p: Print, post=None) -> Heard | None:
    key = app_key()
    if not key:
        raise NotSetUp(tr("PsyTags hat keinen AcoustID-Schlüssel."))
    fields = {"format": "json", "client": key, "duration": str(p.duration), "fingerprint": p.fingerprint,
              "meta": "recordings releaseids"}
    if user_key():
        fields["user"] = user_key()
    send = post or http.post_form
    try:
        return parse_lookup(_polite(lambda: send(LOOKUP_URL, fields)))
    except ValueError as e:
        raise AcoustIDError(tr("AcoustID hat keine lesbare Antwort geliefert")) from e


def hear(tracks: list, listen=None, ask=None) -> list[Heard | None]:
    """What AcoustID knows about each file; a file it does not know stays None."""
    listen = listen or (lambda t: fingerprint(t.path))
    ask = ask or lookup
    out: list[Heard | None] = []
    for i, t in enumerate(tracks, 1):
        try:
            with http.activity(tr("Fingerabdruck {1} von {2}", i, len(tracks))):
                out.append(ask(listen(t)))
        except NotSetUp:
            raise
        except AcoustIDError:          # one file that cannot be heard does not stop the album
            out.append(None)
    return out


def releases(heard: list[Heard | None], most: int = MAX_RELEASES) -> list[str]:
    """Releases with the most of the album's recordings on them, most first."""
    counts: Counter = Counter()
    for h in heard:
        if h is None:
            continue
        counts.update({r for rec in h.recordings for r in rec.releases})
    return [r for r, _n in counts.most_common(most)]


def known(heard: list[Heard | None]) -> int:
    return sum(1 for h in heard if h is not None)


# ------------------------------------------------------------------ account
@dataclass
class Link:
    key: str
    url: str
    code: str
    expires: str


def request_link(device: str, post=None) -> Link:
    """Asks AcoustID for a user key; it works once the user approves it in the browser."""
    fields = {"format": "json", "client": app_key(), "device": device[:100]}
    data = json.loads((post or http.post_form)(LINK_URL, fields))
    user = data.get("user") or {}
    link = user.get("link") or {}
    if data.get("status") != "ok" or not user.get("apikey") or not link.get("url"):
        raise AcoustIDError(tr("AcoustID hat keine lesbare Antwort geliefert"))
    return Link(user["apikey"], link["url"], link.get("code", ""), link.get("expires", ""))


def link_state(key: str, post=None) -> str:
    """pending, approved, declined, expired, revoked or unknown; asked by POST, never cached."""
    fields = {"format": "json", "client": app_key(), "user": key}
    data = json.loads((post or http.post_form)(STATUS_URL, fields))
    return str((data.get("key") or {}).get("state") or "unknown")
