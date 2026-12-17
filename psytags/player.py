"""Plays files in the player the system has set for them."""
from __future__ import annotations

import os
import sys
import tempfile

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices


def play(paths: list[str]) -> None:
    """One file opens as it is, several as a playlist in the player of the first one."""
    if not paths:
        return
    if len(paths) == 1:
        _open(paths[0])
        return
    playlist = _write_playlist(paths)
    if not _open_like(playlist, os.path.splitext(paths[0])[1]):
        _open(playlist)


def _open(path: str) -> None:
    QDesktopServices.openUrl(QUrl.fromLocalFile(path))


def _write_playlist(paths: list[str]) -> str:
    fd, path = tempfile.mkstemp(suffix=".m3u8", prefix="psytags-")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write("#EXTM3U\n" + "\n".join(paths) + "\n")
    return path


def _open_like(path: str, ext: str) -> bool:
    """Open ``path`` with the program set for files ending in ``ext``; False if that is not
    possible. Windows often has another program for playlists than for music files."""
    if sys.platform != "win32" or not ext:
        return False
    kind = _file_class(ext)
    return bool(kind) and _open_as(path, kind)


def _file_class(ext: str) -> str:
    """The registry class Windows opens ``ext`` with, with the user's choice; empty if none is set."""
    import ctypes
    from ctypes import wintypes
    progid = 20                                         # ASSOCSTR_PROGID
    query = ctypes.WinDLL("shlwapi").AssocQueryStringW
    query.argtypes = [wintypes.DWORD, ctypes.c_int, wintypes.LPCWSTR, wintypes.LPCWSTR,
                      wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    query.restype = ctypes.c_long
    size = wintypes.DWORD(1024)
    text = ctypes.create_unicode_buffer(size.value)
    if query(0, progid, ext, None, text, ctypes.byref(size)) != 0 or text.value == "Unknown":
        return ""
    return text.value


def _open_as(path: str, kind: str) -> bool:
    """Open ``path`` as if it were a file of the registry class ``kind``. The class goes in as a
    key: by name, Windows refuses programs chosen through "Open with" (Applications\\player.exe)."""
    import ctypes
    import winreg
    from ctypes import wintypes

    class Info(ctypes.Structure):                       # SHELLEXECUTEINFOW
        _fields_ = [("cbSize", wintypes.DWORD), ("fMask", wintypes.ULONG), ("hwnd", wintypes.HWND),
                    ("lpVerb", wintypes.LPCWSTR), ("lpFile", wintypes.LPCWSTR),
                    ("lpParameters", wintypes.LPCWSTR), ("lpDirectory", wintypes.LPCWSTR),
                    ("nShow", ctypes.c_int), ("hInstApp", wintypes.HINSTANCE),
                    ("lpIDList", ctypes.c_void_p), ("lpClass", wintypes.LPCWSTR),
                    ("hkeyClass", wintypes.HKEY), ("dwHotKey", wintypes.DWORD),
                    ("hIcon", wintypes.HANDLE), ("hProcess", wintypes.HANDLE)]

    class_key, no_ui, show_normal = 0x3, 0x400, 1       # SEE_MASK_CLASSKEY, SEE_MASK_FLAG_NO_UI, SW_SHOWNORMAL
    execute = ctypes.WinDLL("shell32").ShellExecuteExW
    execute.argtypes = [ctypes.POINTER(Info)]
    execute.restype = wintypes.BOOL
    try:
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, kind) as key:
            info = Info(cbSize=ctypes.sizeof(Info), fMask=class_key | no_ui, lpFile=path,
                        hkeyClass=int(key), nShow=show_normal)
            return bool(execute(ctypes.byref(info)))
    except OSError:
        return False
