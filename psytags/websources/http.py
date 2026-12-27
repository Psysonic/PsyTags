"""Downloads for tag sources (user agent, small in-memory cache)."""
from __future__ import annotations

import gzip
import http.client
import functools
import itertools
import os
import ssl
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib

from contextlib import contextmanager

from .. import __version__
from ..i18n import tr

USER_AGENT = f"PsyTags/{__version__} ( https://github.com/Psysonic/PsyTags )"
BROWSER_AGENT = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
                 "Chrome/140.0 Safari/537.36")
_cache: dict[str, bytes] = {}
RETRY_WAITS = (2.0, 5.0)                # seconds before the second and the third try
_CONNECTION_ERRORS = (urllib.error.URLError, TimeoutError, OSError, http.client.HTTPException, EOFError, zlib.error)


# Where distributions keep their certificate bundle: Debian/Ubuntu/Arch, Fedora/RHEL, openSUSE, Alpine.
CA_BUNDLES = ("/etc/ssl/certs/ca-certificates.crt", "/etc/pki/tls/certs/ca-bundle.crt",
              "/etc/ssl/ca-bundle.pem", "/etc/ssl/cert.pem")


def system_ca_file(candidates: tuple[str, ...] = CA_BUNDLES) -> str | None:
    return next((p for p in candidates if os.path.isfile(p)), None)


def bundled_ca_file() -> str | None:
    """Mozilla's root list as shipped with certifi; None if certifi is missing."""
    try:
        import certifi
    except ImportError:
        return None
    path = certifi.where()
    return path if os.path.isfile(path) else None


@functools.cache
def ssl_context() -> ssl.SSLContext:
    """The AppImage brings an OpenSSL built on Ubuntu, which looks in /usr/lib/ssl; other
    distributions have no certificates there, so every HTTPS request would fail. The Mac
    package's OpenSSL looks in the build machine's folders; macOS keeps its list in
    /etc/ssl/cert.pem. On Windows Python sees only the roots already in the local store,
    and Windows adds most roots there only when a site first needs them. So Mozilla's list
    is loaded everywhere on top of the system's."""
    ctx = ssl.create_default_context()
    if sys.platform.startswith("linux") or sys.platform == "darwin":
        cafile = system_ca_file()
        if cafile:
            ctx.load_verify_locations(cafile=cafile)
    bundled = bundled_ca_file()
    if bundled:
        ctx.load_verify_locations(cafile=bundled)
    return ctx


class FetchError(Exception):
    """``str()`` keeps the technical details (code, address, answer) for logs and tests;
    ``plain`` says in words for people what went wrong."""

    def __init__(self, message: str = "", plain: str = ""):
        super().__init__(message)
        self.plain = plain or (message.splitlines()[0] if message else "")


class NotFound(FetchError):
    """The server says it does not have this (HTTP 404)."""


class ServerError(FetchError):
    """The server failed by itself (HTTP 5xx); asking again later can work."""


# Addresses of own MusicBrainz servers ("https://host/path/ws/2/"), added by the MusicBrainz source
musicbrainz_servers: set[str] = set()


def _is_musicbrainz(url: str) -> bool:
    return _host(url).endswith("musicbrainz.org") or url.startswith(tuple(musicbrainz_servers))


def _host(url: str) -> str:
    return urllib.parse.urlsplit(url).hostname or url


def _service(url: str) -> str:
    """The name people know for the server of ``url``."""
    host = _host(url)
    if _is_musicbrainz(url):
        return "MusicBrainz"
    for end, name in (("discogs.com", "Discogs"), ("coverartarchive.org", "Cover Art Archive"), ("last.fm", "Last.fm"),
                      ("itunes.apple.com", "Apple Music")):
        if host.endswith(end):
            return name
    return host


_running: dict[int, str] = {}
_running_lock = threading.Lock()
_running_ids = itertools.count()


@contextmanager
def activity(text: str):
    """Lists ``text`` as running while the block lasts; any thread may use it."""
    key = next(_running_ids)
    with _running_lock:
        _running[key] = text
    try:
        yield
    finally:
        with _running_lock:
            _running.pop(key, None)


def running() -> list[str]:
    """What is going on right now, oldest first."""
    with _running_lock:
        return list(_running.values())


def describe(url: str) -> str:
    """A running request in words. Never the query of the address: it can hold an API key."""
    parts = urllib.parse.urlsplit(url)
    host = parts.hostname or ""
    if _is_musicbrainz(url):
        return tr("MusicBrainz: Suche") if "query=" in parts.query else tr("MusicBrainz: Album-Daten")
    if host.endswith("coverartarchive.org"):
        return tr("Cover Art Archive: Cover")
    if host.endswith("audioscrobbler.com"):
        return tr("Last.fm: Genres")
    if host == "api.github.com":
        return tr("GitHub: nach Updates suchen")
    if host == "github.com" or host.endswith("githubusercontent.com"):
        return tr("GitHub: Update laden")
    if host.endswith("discogs.com"):
        return tr("Discogs: Suche") if "/search" in parts.path else tr("Discogs: Album-Daten")
    if host == "itunes.apple.com":
        return tr("Apple Music: Suche") if "/search" in parts.path else tr("Apple Music: Album-Daten")
    return host


def _download(req: urllib.request.Request, url: str, timeout: float, read):
    """``read(response)``, again after a pause when the connection breaks: image servers
    drop connections now and then. An answer from the server, even an error, is final."""
    with activity(describe(url)):
        for wait in RETRY_WAITS + (None,):
            try:
                with urllib.request.urlopen(req, timeout=timeout, context=ssl_context()) as r:
                    return read(r)
            except urllib.error.HTTPError as e:
                body = e.read()[:300].decode("utf-8", "replace") if e.fp else ""
                if e.code >= 500:
                    raise ServerError(tr("{1} antwortet gerade nicht (HTTP {2})", _host(url), e.code),
                                      tr("{1} antwortet gerade nicht, später noch einmal versuchen",
                                         _service(url))) from e
                technical = f"HTTP {e.code} {e.reason}: {url}\n{body}"
                if e.code == 404:
                    raise NotFound(technical, tr("{1} hat dazu nichts gefunden", _service(url))) from e
                raise FetchError(technical, tr("{1} hat die Anfrage abgelehnt", _service(url))) from e
            except _CONNECTION_ERRORS as e:
                if wait is None:
                    raise FetchError(tr("Verbindung zu {1} abgebrochen", _host(url))) from e
                time.sleep(wait)


def fetch(url: str, user_agent: str = "1", timeout: float = 30, headers: dict[str, str] | None = None) -> str:
    known = _cache.get(url)             # one look: another thread may clear the cache
    if known is not None:
        return _decode(known)
    sent = {"Accept-Encoding": "gzip",
            "User-Agent": USER_AGENT if user_agent in ("", "1") else
            BROWSER_AGENT if user_agent == "2" else user_agent,
            **(headers or {})}
    req = urllib.request.Request(url, headers=sent)

    def read(r):
        data = r.read()
        return gzip.decompress(data) if r.headers.get("Content-Encoding") == "gzip" else data
    data = _download(req, url, timeout, read)
    if len(_cache) > 200:
        _cache.clear()
    _cache[url] = data
    return _decode(data)


def post_form(url: str, fields: dict[str, str], timeout: float = 30) -> str:
    """A form sent by POST, never cached: logins. The fields stay out of every message."""
    req = urllib.request.Request(url, data=urllib.parse.urlencode(fields).encode("ascii"),
                                 headers={"User-Agent": USER_AGENT,
                                          "Content-Type": "application/x-www-form-urlencoded"})
    return _decode(_download(req, url, timeout, lambda r: r.read()))


def fetch_bytes(url: str, timeout: float = 30, browser: bool = False) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": BROWSER_AGENT if browser else USER_AGENT})
    return _download(req, url, timeout, lambda r: r.read())


def _decode(data: bytes) -> str:
    for enc in ("utf-8", "cp1252"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1")
