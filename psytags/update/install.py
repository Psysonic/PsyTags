"""Putting a checked update in place. Every way ends with PsyTags quitting; the new
version starts by itself once the old process is gone."""
from __future__ import annotations

import os
import shutil
import stat
import subprocess
import sys
import tempfile

from ..i18n import tr
from . import release


class CannotInstall(Exception):
    """In words for the user; the release page is the way out."""


def windows_command(setup: str) -> list[str]:
    # /RELAUNCH: the [Run] entry of the setup starts PsyTags again after a silent install
    return [setup, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/RELAUNCH"]


def _detached(args: list[str]) -> None:
    if sys.platform == "win32":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        subprocess.Popen(args, creationflags=flags, close_fds=True)
    else:
        subprocess.Popen(args, start_new_session=True, close_fds=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


# Waits until PsyTags has quit, then swaps the bundle and opens the new one. The copy goes
# next to the old bundle first, so a failed copy leaves the old PsyTags untouched.
MAC_SCRIPT = """#!/bin/sh
pid="$1"; mnt="$2"; target="$3"
while kill -0 "$pid" 2>/dev/null; do sleep 0.3; done
new="$target.update"
rm -rf "$new"
if ditto "$mnt/PsyTags.app" "$new"; then
  rm -rf "$target" && mv "$new" "$target"
fi
hdiutil detach "$mnt" -quiet
open "$target"
"""

APPIMAGE_SCRIPT = """#!/bin/sh
pid="$1"; target="$2"
while kill -0 "$pid" 2>/dev/null; do sleep 0.3; done
exec "$target"
"""


def _script(text: str) -> str:
    fd, path = tempfile.mkstemp(prefix="psytags-update-", suffix=".sh")
    with os.fdopen(fd, "w", newline="\n") as f:
        f.write(text)
    os.chmod(path, 0o755)
    return path


def writable(folder: str) -> bool:
    return os.access(folder, os.W_OK)


def install_windows(setup: str) -> None:
    _detached(windows_command(setup))


def install_macos(dmg: str, bundle: str | None = None, run=subprocess.run) -> None:
    bundle = bundle or release.app_bundle()
    if not bundle or not writable(os.path.dirname(bundle)):
        raise CannotInstall(tr("PsyTags darf seinen Programmordner nicht ändern. "
                               "Das Update wird geöffnet: PsyTags beenden und in den Programme-Ordner ziehen."))
    mnt = tempfile.mkdtemp(prefix="psytags-update-")
    if run(["hdiutil", "attach", "-nobrowse", "-readonly", "-mountpoint", mnt, dmg],
           capture_output=True).returncode != 0:
        raise CannotInstall(tr("Das Update ließ sich nicht öffnen."))
    app = os.path.join(mnt, "PsyTags.app")
    # the DMG's checksum is already right; this also refuses a bundle without Apple's signature
    if run(["codesign", "--verify", "--deep", "--strict", app], capture_output=True).returncode != 0:
        run(["hdiutil", "detach", mnt, "-quiet"], capture_output=True)
        raise CannotInstall(tr("Die Signatur des Updates ist nicht gültig. Es wurde nichts installiert."))
    _detached(["/bin/sh", _script(MAC_SCRIPT), str(os.getpid()), mnt, bundle])


def open_dmg(dmg: str) -> None:
    _detached(["open", dmg])


def install_appimage(new_file: str, target: str | None = None) -> None:
    target = target or os.environ.get("APPIMAGE", "")
    if not target or not writable(os.path.dirname(target)):
        raise CannotInstall(tr("PsyTags darf den Ordner seines AppImage nicht ändern."))
    staged = target + ".update"
    shutil.copyfile(new_file, staged)
    os.chmod(staged, os.stat(staged).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    os.replace(staged, target)          # the running program keeps its old file open
    _detached(["/bin/sh", _script(APPIMAGE_SCRIPT), str(os.getpid()), target])


def install(kind: str, path: str) -> None:
    """Starts the update; the caller quits PsyTags right after."""
    if kind == release.WINDOWS:
        install_windows(path)
    elif kind == release.MACOS:
        install_macos(path)
    elif kind == release.APPIMAGE:
        install_appimage(path)
    else:
        raise CannotInstall(tr("Diese Installation wird über die Paketverwaltung aktualisiert."))
