"""Is the Windows setup of PsyTags running right now?

While it copies files, a start of PsyTags finds half a program and fails with a technical
error. The setup holds a named mutex while it runs (``SetupMutex`` in packaging/psytags.iss);
the frozen program asks for it before it loads Qt and then quietly does not start. After an
update the setup starts PsyTags itself once it is done. Uses only the standard library."""
from __future__ import annotations

import sys

MUTEX = "PsyTagsSetupRunning"
_SYNCHRONIZE = 0x00100000


def _open(name: str) -> int:
    import ctypes
    return ctypes.windll.kernel32.OpenMutexW(_SYNCHRONIZE, False, name) or 0


def _close(handle: int) -> None:
    import ctypes
    ctypes.windll.kernel32.CloseHandle(handle)


def setup_running(open_mutex=_open, close=_close, platform: str = sys.platform) -> bool:
    if platform != "win32":
        return False
    for name in (MUTEX, "Global\\" + MUTEX):
        handle = open_mutex(name)
        if handle:
            close(handle)
            return True
    return False
