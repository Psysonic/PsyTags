"""Covers picked by hand on COV, the cover search at covers.musichoarders.xyz.

COV searches many shops and streaming services at once. Its rules allow programs to open the
site with a search filled in and to receive the cover the user clicks, but not to query it on
their own; so this is never part of an automatic run.

The handover is COV's remote protocol over HTTP: the site is opened with ``remote.port`` set to
a port on this machine. It then asks ``/lifeline`` and keeps that request open; answering it
closes the page. A click on a cover is a POST to ``/remote/pick`` with the result as JSON; the
answer's text, if it is not OK, is shown on the site as an error.
"""
from __future__ import annotations

import json
import queue
import select
import socket
import threading
import time
import urllib.parse
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .. import __version__
from . import http

NAME = "COV"
SITE = "https://covers.musichoarders.xyz"
ORIGIN = SITE                       # only the site itself may hand over a cover
PICK_WAIT = 120                     # seconds a click waits for the answer of the program
RELOAD_GRACE = 3.0                  # seconds without a page before a closed tab counts


def site_url(artist: str, album: str, port: int, text: str) -> str:
    """The site with the search filled in and started, connected to ``port``."""
    query = {"artist": artist.strip(), "album": album.strip(), "remote.port": str(port),
             "remote.agent": f"PsyTags/{__version__}", "remote.text": text}
    return f"{SITE}/?" + urllib.parse.urlencode({k: v for k, v in query.items() if v},
                                                 quote_via=urllib.parse.quote)


def image_url(message: dict) -> str:
    """The address of the big cover in a pick message; "" if there is none that can be loaded."""
    url = message.get("bigCoverUrl") if isinstance(message, dict) else None
    return url if isinstance(url, str) and url.startswith("https://") else ""


# COV names its sources by lowercase IDs; the names as the site shows them
SOURCE_NAMES = {
    "amazonmusic": "Amazon Music", "applemusic": "Apple Music", "bandcamp": "Bandcamp",
    "beatport": "Beatport", "deezer": "Deezer", "discogs": "Discogs", "fanarttv": "Fanart.tv",
    "itunes": "iTunes", "lastfm": "Last.fm", "musicbrainz": "MusicBrainz", "qobuz": "Qobuz",
    "soundcloud": "SoundCloud", "spotify": "Spotify", "tidal": "TIDAL",
}


def source_name(message: dict) -> str:
    """Where COV found the cover, e.g. "Amazon Music"; "" if the message does not say."""
    source = message.get("source") if isinstance(message, dict) else None
    if not isinstance(source, str) or not source.strip():
        return ""
    source = source.strip()
    return SOURCE_NAMES.get(source.casefold(), source[:1].upper() + source[1:])


@dataclass
class Pick:
    """A cover the user clicked. ``reply`` answers the site: None takes it, a text refuses it."""
    data: bytes
    source: str
    _answer: queue.Queue = field(default_factory=lambda: queue.Queue(maxsize=1), repr=False)

    def reply(self, error: str | None = None) -> None:
        try:
            self._answer.put_nowait(error)
        except queue.Full:
            pass


class Bridge:
    """The local end of the handover, for one album at a time."""

    def __init__(self, fetch=None):
        self._fetch = fetch or (lambda url: http.fetch_bytes(url, timeout=30, browser=True))
        self.picks: queue.Queue[Pick] = queue.Queue()
        self._done = threading.Event()
        self._lock = threading.Lock()
        self._pages = 0
        self._seen = False
        self._left = 0.0
        self._server: ThreadingHTTPServer | None = None

    @property
    def port(self) -> int:
        return self._server.server_address[1] if self._server else 0

    def start(self) -> int:
        bridge = self

        class Handler(_Handler):
            owner = bridge
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._server.daemon_threads = True
        threading.Thread(target=self._server.serve_forever, daemon=True).start()
        return self.port

    def tab_closed(self) -> bool:
        """True once the site was open and no page has been connected for a moment (a reload
        connects again at once)."""
        with self._lock:
            return self._seen and self._pages == 0 and time.monotonic() - self._left > RELOAD_GRACE

    def stop(self) -> None:
        """Close the page (its lifeline is answered) and the server."""
        self._done.set()
        if self._server is not None:
            time.sleep(0.2)                         # let the lifeline answers go out
            self._server.shutdown()
            self._server.server_close()
            self._server = None

    # called by the handler threads

    def _page_open(self) -> None:
        with self._lock:
            self._pages += 1
            self._seen = True

    def _page_gone(self) -> None:
        with self._lock:
            self._pages -= 1
            self._left = time.monotonic()

    def _picked(self, message: dict) -> tuple[int, str]:
        url = image_url(message)
        if not url:
            return 400, "No cover address"
        try:
            data = self._fetch(url)
        except http.FetchError as e:
            return 502, str(e).splitlines()[0]
        pick = Pick(data, source_name(message))
        self.picks.put(pick)
        try:
            error = pick._answer.get(timeout=PICK_WAIT)
        except queue.Empty:
            return 504, "PsyTags did not answer"
        return (200, "") if error is None else (409, error)


class _Handler(BaseHTTPRequestHandler):
    owner: Bridge
    protocol_version = "HTTP/1.1"

    def log_message(self, *args) -> None:           # no output on the console
        pass

    def _allowed(self) -> bool:
        return self.headers.get("Origin") == ORIGIN

    def _send(self, status: int, text: str = "") -> None:
        body = text.encode("utf-8")
        self.send_response(status)
        if self._allowed():
            self.send_header("Access-Control-Allow-Origin", ORIGIN)
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Allow-Private-Network", "true")
            self.send_header("Vary", "Origin")
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self) -> None:
        self._send(204 if self._allowed() else 403)

    def do_GET(self) -> None:
        if self.path != "/lifeline" or not self._allowed():
            self._send(404)
            return
        self.owner._page_open()
        try:
            while not self.owner._done.wait(0.25):
                if _hung_up(self.connection):
                    return
            self._send(200, "ok")
        finally:
            self.owner._page_gone()

    def do_POST(self) -> None:
        if self.path != "/remote/pick" or not self._allowed():
            self._send(404)
            return
        try:
            size = int(self.headers.get("Content-Length") or 0)
            message = json.loads(self.rfile.read(min(size, 1_000_000)) or b"{}")
        except (ValueError, OSError):
            self._send(400, "Unreadable message")
            return
        self._send(*self.owner._picked(message))


def _hung_up(conn: socket.socket) -> bool:
    """True if the browser closed the connection (the tab was closed)."""
    try:
        readable, _, _ = select.select([conn], [], [], 0)
        return bool(readable) and conn.recv(1, socket.MSG_PEEK) == b""
    except (OSError, ValueError):
        return True
