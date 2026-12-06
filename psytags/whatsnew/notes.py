"""The texts of "What's new": the highlights of a version and its changelog section.

Highlights come first from the file ``whats-new.md`` that the release workflow attaches
to every release (kept on disk per version once loaded), then from the WHATS_NEW.md that
was built into the program, then from its CHANGELOG.md. The changelog tab always shows
the built-in CHANGELOG.md."""
from __future__ import annotations

import os
import re
import sys
import urllib.request

from .. import __version__, config

ASSET = "whats-new.md"
MAX_BYTES = 64 * 1024
HEADING = re.compile(r"^## \[(?P<version>[^\]]+)\](?:[ \t]*-[ \t]*(?P<date>[^\n]+))?[^\n]*$", re.MULTILINE)
CORE = re.compile(r"^v?(\d+\.\d+\.\d+)")


def section(text: str, version: str) -> tuple[str, str]:
    """(body, date) of the section ``## [version]``; a 1.3.0-rc.1 finds 1.3.0. Empty if none."""
    matches = list(HEADING.finditer(text or ""))
    blocks = [(m.group("version"), (m.group("date") or "").strip(), m.end(),
               matches[i + 1].start() if i + 1 < len(matches) else len(text)) for i, m in enumerate(matches)]
    hit = next((b for b in blocks if b[0] == version), None)
    if hit is None:
        core = CORE.match(version)
        same = [b for b in blocks if core and CORE.match(b[0]) and CORE.match(b[0]).group(1) == core.group(1)]
        hit = next((b for b in same if b[0] == core.group(1)), same[0] if same else None)
    if hit is None:
        return "", ""
    return text[hit[2]:hit[3]].strip(), hit[1]


def bundled_file(name: str) -> str:
    """WHATS_NEW.md or CHANGELOG.md as built into the program; next to the source when run from it."""
    base = getattr(sys, "_MEIPASS", "") or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    try:
        with open(os.path.join(base, name), encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def asset_url(version: str) -> str:
    return f"https://github.com/Psysonic/PsyTags/releases/download/v{version}/{ASSET}"


def _cache_path(version: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", version)
    return os.path.join(config.config_dir(), "release-notes", f"{safe}.md")


def read_cached(version: str) -> str:
    try:
        with open(_cache_path(version), encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def write_cached(version: str, text: str) -> None:
    path = _cache_path(version)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def fetch_text(url: str, timeout: float = 15) -> str:
    """A small text file from GitHub; anything larger than MAX_BYTES is no release note."""
    from ..websources import http
    req = urllib.request.Request(url, headers={"User-Agent": http.USER_AGENT})
    data = http._download(req, url, timeout, lambda r: r.read(MAX_BYTES + 1))
    if len(data) > MAX_BYTES:
        raise ValueError("release note too large")
    return data.decode("utf-8", "replace").strip()


def highlights(version: str = __version__, fetch=fetch_text) -> str:
    """The highlights in Markdown; an empty string if nothing is known about the version."""
    text = read_cached(version)
    if text:
        return text
    if fetch is not None:
        try:
            text = fetch(asset_url(version))
        except Exception:                 # noqa: BLE001 - offline, no asset yet: the built-in text
            text = ""
        if text:
            write_cached(version, text)
            return text
    body, _ = section(bundled_file("WHATS_NEW.md"), version)
    return body or changelog(version)


def changelog(version: str = __version__) -> str:
    body, _ = section(bundled_file("CHANGELOG.md"), version)
    return body


def date_of(version: str = __version__) -> str:
    for name in ("WHATS_NEW.md", "CHANGELOG.md"):
        _, date = section(bundled_file(name), version)
        if date:
            return date
    return ""


# ---------------------------------------------------------------- the hint after an update
SEEN = "whatsnew/last_seen"


def hint_due(settings, version: str = __version__, enabled: bool = True, first_start: bool = False) -> bool:
    """After an update until dismissed; never on the very first start of a new installation."""
    if first_start:
        mark_seen(settings, version)
        return False
    return enabled and str(settings.value(SEEN) or "") != version


def mark_seen(settings, version: str = __version__) -> None:
    settings.setValue(SEEN, version)
