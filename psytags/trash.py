"""Recycle bin with a fallback for network shares, which often have none (macOS over NFS)."""
from __future__ import annotations

import logging
import os
import time

FALLBACK = "_psytags_trash"                 # on the share itself, beside its top folders
_SYSTEM = {".ds_store", "thumbs.db"}        # not desktop.ini: it marks folders such as Music and sets icons
log = logging.getLogger(__name__)
used_fallback: list[str] = []               # fallback folders used, newest last; the UI reports them
_stamp = time.strftime("%Y-%m-%d_%H%M%S")   # one folder per start of the program


def is_system_file(name: str) -> bool:
    """Files the system writes by itself and writes again when needed."""
    name = os.path.basename(name)
    return name.lower() in _SYSTEM or name.startswith("._")


def only_system_files(folder: str) -> bool:
    """True if nothing but system files lies below ``folder`` (an empty folder too). Raises
    OSError when a folder cannot be listed: what is in there is unknown, so it may not go."""
    def unknown(error: OSError) -> None:
        raise error
    for _root, _dirs, names in os.walk(folder, onerror=unknown):
        if any(not is_system_file(n) for n in names):
            return False
    return True


def drop_if_only_system_files(folder: str) -> None:
    """Delete the system files of ``folder`` when they are all it holds, so it can go as empty.
    A subfolder, even an empty one, keeps the folder as it is."""
    if not os.path.isdir(folder):
        return                              # moved away or removed already
    try:
        entries = [os.path.join(folder, n) for n in os.listdir(folder)]
        if entries and all(os.path.isfile(p) and is_system_file(p) for p in entries):
            for p in entries:
                os.remove(p)
    except OSError as e:
        log.warning("Cannot remove system files in %s: %s", folder, e)


def _remove_system_tree(folder: str) -> None:
    """Delete the system files below ``folder``, then the folders. Only empty folders go, so
    anything else that turns up in the meantime stays and raises OSError."""
    for root, _dirs, names in os.walk(folder, topdown=False):
        for name in names:
            if is_system_file(name):
                os.remove(os.path.join(root, name))
        os.rmdir(root)


def _system_root() -> str:
    """The top of the disk the system runs from."""
    return os.path.abspath(os.environ.get("SystemDrive", "C:") + os.sep if os.name == "nt" else os.sep)


def _mount_point(path: str) -> str:
    current = os.path.abspath(path)
    while not os.path.ismount(current):
        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent
    return current


def _to_fallback(path: str) -> bool:
    root = _mount_point(path)
    rel = os.path.relpath(path, root)
    if (rel in (".", "") or rel.split(os.sep)[0] == FALLBACK
            or os.path.normcase(root) == os.path.normcase(_system_root())):
        return False                        # never the share itself, never the system disk's root
    folder = os.path.join(root, FALLBACK, _stamp)
    target = os.path.join(folder, rel)
    stem, ext = os.path.splitext(target)
    n = 1
    while os.path.lexists(target):
        n += 1
        target = f"{stem} ({n}){ext}"
    try:
        os.makedirs(os.path.dirname(target), exist_ok=True)
        os.rename(path, target)             # same share: a rename, nothing is copied
    except OSError as e:
        log.warning("Cannot move %s to %s: %s", path, folder, e)
        return False
    log.info("No recycle bin: moved %s to %s", path, target)
    if folder not in used_fallback:
        used_fallback.append(folder)
    return True


def discard(path: str) -> bool:
    """System files go for good; everything else to the recycle bin, or, where the drive has
    none, to ``_psytags_trash`` on the same drive. True if ``path`` is gone."""
    from PySide6.QtCore import QFile
    try:
        if os.path.isdir(path) and not os.path.islink(path) and only_system_files(path):
            _remove_system_tree(path)
            return True
        if os.path.isfile(path) and is_system_file(path):
            os.remove(path)
            return True
    except OSError as e:
        log.warning("Cannot remove %s as system files: %s", path, e)
    if QFile.moveToTrash(path) or not os.path.lexists(path):
        return True
    return _to_fallback(path)
