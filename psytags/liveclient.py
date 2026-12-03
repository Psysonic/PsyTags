"""The other end of the live control (``ui/remote.py``): talks to the open PsyTags window
over its local socket, one JSON object per line. Plain Python, no Qt event loop."""
from __future__ import annotations

import json
import os
import socket
import sys

from . import config

TOKEN_FILE = "live.json"

# step name -> the window's action; steps without "_all" work on the selected files
STEPS = {
    "auto_all": "act_auto_all", "musicbrainz": "act_auto_mb", "musicbrainz_all": "act_auto_mb_all",
    "moods": "act_moods", "moods_all": "act_moods_all", "numbers": "act_numbers",
    "numbers_all": "act_numbers_all", "covers": "act_cover_fetch", "covers_all": "act_cover_fetch_all",
    "genres": "act_lastfm", "genres_all": "act_lastfm_all", "rename": "act_ttf", "rename_all": "act_ttf_all",
    "undo": "act_undo", "redo": "act_redo", "summary": "act_batch_summary",
}


def token_path() -> str:
    return os.path.join(config.config_dir(), TOKEN_FILE)


class LiveError(Exception):
    """PsyTags is not there, refused the command, or the connection broke."""


class LiveClient:
    def __init__(self, info_path: str | None = None):
        self.info_path = info_path or token_path()
        self._pipe = None          # Windows: the named pipe as a file
        self._sock = None          # elsewhere: a Unix socket
        self._buf = b""

    # ------------------------------------------------------------------ connection
    def _open(self) -> None:
        try:
            with open(self.info_path, encoding="utf-8") as fh:
                info = json.load(fh)
            server, token = info["server"], info["token"]
        except (OSError, ValueError, KeyError):
            raise LiveError("PsyTags is not running. Start it, then try again.") from None
        try:
            if sys.platform == "win32":
                self._pipe = open(server, "r+b", buffering=0)
            else:
                self._sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                self._sock.connect(server)
        except OSError:
            self.close()
            raise LiveError("PsyTags is not running. Start it, then try again.") from None
        self._buf = b""
        self._exchange({"token": token})

    def close(self) -> None:
        for conn in (self._pipe, self._sock):
            if conn is not None:
                try:
                    conn.close()
                except OSError:
                    pass
        self._pipe = self._sock = None

    @property
    def connected(self) -> bool:
        return self._pipe is not None or self._sock is not None

    def _write(self, data: bytes) -> None:
        if self._pipe is not None:
            self._pipe.write(data)
        else:
            self._sock.sendall(data)

    def _read_line(self) -> bytes:
        while b"\n" not in self._buf:
            chunk = self._pipe.read(65536) if self._pipe is not None else self._sock.recv(65536)
            if not chunk:
                raise OSError("connection closed")
            self._buf += chunk
        line, _, self._buf = self._buf.partition(b"\n")
        return line

    def _exchange(self, msg: dict):
        try:
            self._write((json.dumps(msg) + "\n").encode("utf-8"))
            reply = json.loads(self._read_line().decode("utf-8"))
        except (OSError, ValueError):
            self.close()
            raise LiveError("The connection to PsyTags broke off.") from None
        if not reply.get("ok"):
            error = reply.get("error") or "PsyTags refused."
            if "ended the remote control" in error or "token" in error.lower():
                self.close()
            raise LiveError(error)
        return reply.get("result")

    # ------------------------------------------------------------------ commands
    def call(self, cmd: str, **args):
        """One command; a connection that broke (PsyTags restarted, say) is opened once more."""
        for attempt in (1, 2):
            if not self.connected:
                self._open()
            try:
                return self._exchange({"cmd": cmd, "args": args})
            except LiveError:
                if self.connected or attempt == 2:
                    raise
