"""Loading an update file and comparing it with the checksum GitHub names for it."""
from __future__ import annotations

import hashlib
import os
import shutil
import tempfile
import urllib.request

from ..i18n import tr
from ..websources import http

CHUNK = 256 * 1024


def folder() -> str:
    """Where updates are loaded to; emptied at the next start."""
    return os.path.join(tempfile.gettempdir(), "psytags-update")


def forget_downloads(where: str | None = None) -> None:
    """The setup of the last update is no longer needed once the new version runs.
    A file still in use stays; the next start tries again."""
    shutil.rmtree(where or folder(), ignore_errors=True)


class Cancelled(Exception):
    pass


class ChecksumMismatch(Exception):
    """The file differs from the one GitHub published; it has been deleted."""


def sha256_of(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(CHUNK), b""):
            h.update(block)
    return h.hexdigest()


def verify(path: str, expected: str) -> None:
    """Deletes the file and raises unless it has exactly the expected checksum."""
    if not expected or sha256_of(path) != expected.lower():
        try:
            os.remove(path)
        except OSError:
            pass
        raise ChecksumMismatch(tr("Die geladene Datei stimmt nicht mit der von GitHub überein. "
                                  "Sie wurde gelöscht, es wurde nichts installiert."))


def download(url: str, target: str, size: int = 0, progress=None, cancelled=lambda: False,
             opener=None, timeout: float = 60) -> str:
    """Streams ``url`` to ``target`` and reports ``progress(done, total)``.
    A broken or cancelled download leaves no file behind."""
    part = target + ".part"
    req = urllib.request.Request(url, headers={"User-Agent": http.USER_AGENT})

    def read(r):
        total = int(r.headers.get("Content-Length") or 0) or size
        done = 0
        with open(part, "wb") as f:
            while True:
                if cancelled():
                    raise Cancelled()
                block = r.read(CHUNK)
                if not block:
                    break
                f.write(block)
                done += len(block)
                if progress:
                    progress(done, total)
    try:
        if opener is None:
            http._download(req, url, timeout, read)
        else:
            with opener(req) as r:
                read(r)
        os.replace(part, target)
    except BaseException:
        try:
            os.remove(part)
        except OSError:
            pass
        raise
    return target
