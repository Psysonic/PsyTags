"""Which version of PsyTags GitHub offers, and which of its files fits this computer.

Only what /releases/latest returns counts: GitHub leaves drafts and prereleases out of
it. The checksum of every file comes from the same answer (``digest``), so nothing in
the release workflow has to publish one."""
from __future__ import annotations

import json
import os
import platform
import re
import sys
import urllib.request
from dataclasses import dataclass, field, replace

from .. import __version__
from ..websources import http

LATEST = "https://api.github.com/repos/Psysonic/PsyTags/releases/latest"
RELEASES = "https://github.com/Psysonic/PsyTags/releases"

# How PsyTags was installed decides what "update" means.
WINDOWS = "windows"        # installed with the setup: run the new setup silently
MACOS = "macos"            # PsyTags.app: replace the bundle where it lies
APPIMAGE = "appimage"      # replace the AppImage file
PACKAGE = "package"        # deb/rpm, a portable folder or the source: show the release only


@dataclass(frozen=True)
class Asset:
    name: str
    url: str
    size: int
    sha256: str            # lower-case hex; empty if GitHub named none


@dataclass(frozen=True)
class Release:
    version: str
    notes: str
    page: str
    assets: tuple[Asset, ...] = field(default_factory=tuple)
    highlights: str = ""      # whats-new.md of the release: what users see; notes is the changelog


def parse_version(text: str) -> tuple[int, ...] | None:
    """``"v1.2.0"`` → ``(1, 2, 0)``. Anything else, also ``1.3.0-beta``, is no version."""
    m = re.fullmatch(r"v?(\d+(?:\.\d+){0,3})", (text or "").strip())
    return tuple(int(p) for p in m.group(1).split(".")) if m else None


def is_newer(offered: str, current: str = __version__) -> bool:
    new, old = parse_version(offered), parse_version(current)
    if new is None or old is None:
        return False
    width = max(len(new), len(old))
    return new + (0,) * (width - len(new)) > old + (0,) * (width - len(old))


def digest_of(asset: dict) -> str:
    """GitHub writes ``sha256:<64 hex>``; anything else yields an empty string."""
    algo, _, value = str(asset.get("digest") or "").partition(":")
    value = value.strip().lower()
    return value if algo.lower() == "sha256" and re.fullmatch(r"[0-9a-f]{64}", value) else ""


def parse_release(data: dict) -> Release | None:
    """None for a draft, a prerelease or a tag that is no version."""
    if not isinstance(data, dict) or data.get("draft") or data.get("prerelease"):
        return None
    version = parse_version(str(data.get("tag_name", "")))
    if version is None:
        return None
    assets = tuple(Asset(str(a.get("name", "")), str(a.get("browser_download_url", "")),
                         int(a.get("size") or 0), digest_of(a))
                   for a in data.get("assets") or () if isinstance(a, dict))
    return Release(".".join(map(str, version)), str(data.get("body") or ""),
                   str(data.get("html_url") or RELEASES), assets)


def install_kind(system: str | None = None, executable: str | None = None,
                 frozen: bool | None = None, env: dict | None = None) -> str:
    """Measured from the running program, never guessed from settings."""
    system = system or platform.system()
    executable = executable or sys.executable
    frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    env = os.environ if env is None else env
    if not frozen:
        return PACKAGE
    if system == "Windows":
        # the setup leaves its uninstaller next to the program; a test or portable folder has none
        folder = os.path.dirname(executable)
        return WINDOWS if os.path.isfile(os.path.join(folder, "unins000.exe")) else PACKAGE
    if system == "Darwin":
        return MACOS if app_bundle(executable) else PACKAGE
    if system == "Linux" and env.get("APPIMAGE"):
        return APPIMAGE
    return PACKAGE


def app_bundle(executable: str | None = None) -> str:
    """The ``….app`` folder around the running program, or an empty string."""
    path = os.path.abspath(executable or sys.executable)
    while path and os.path.dirname(path) != path:
        if path.endswith(".app"):
            return path
        path = os.path.dirname(path)
    return ""


def asset_name(kind: str, version: str, machine: str | None = None) -> str:
    """The file names the release workflow gives its packages."""
    machine = (machine or platform.machine()).lower()
    if kind == WINDOWS:
        return f"PsyTags-Setup-{version}.exe"
    if kind == MACOS:
        arch = "arm64" if machine in ("arm64", "aarch64") else "x86_64"
        return f"PsyTags-{version}-macOS-{arch}.dmg"
    if kind == APPIMAGE:
        return f"PsyTags-{version}-x86_64.AppImage"
    return ""


def pick_asset(release: Release, kind: str, machine: str | None = None) -> Asset | None:
    """The file to install, only with a checksum: without one nothing is installed."""
    name = asset_name(kind, release.version, machine)
    return next((a for a in release.assets if name and a.name == name and a.sha256 and a.url), None)


def fetch_latest(timeout: float = 20) -> Release | None:
    """Asks GitHub each time (``http.fetch`` would keep the answer for the whole session)."""
    req = urllib.request.Request(LATEST, headers={
        "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": http.USER_AGENT})
    data = http._download(req, LATEST, timeout, lambda r: r.read())
    found = parse_release(json.loads(data.decode("utf-8")))
    return with_highlights(found) if found else None


def with_highlights(found: Release, fetch=None) -> Release:
    """Adds the highlights attached to the release; without them the dialog shows the changelog."""
    from ..whatsnew import notes
    asset = next((a for a in found.assets if a.name == notes.ASSET and a.url), None)
    if asset is None:
        return found
    try:
        return replace(found, highlights=(fetch or notes.fetch_text)(asset.url))
    except Exception:                       # noqa: BLE001 - the changelog is shown instead
        return found
