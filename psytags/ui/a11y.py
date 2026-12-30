"""Workarounds for the accessibility layer of Qt."""
from __future__ import annotations

import contextlib
import sys

from PySide6.QtGui import QAccessible


@contextlib.contextmanager
def paused():
    """Qt on macOS can crash when a list is sorted while an assistive program (a screen reader,
    a window manager or another tool that reads the screen) looks at it: sorting makes Qt drop
    its accessible elements of the list, and the Cocoa layer then removes one it cannot find
    (``objectAtIndexedSubscript: index 18446744073709551615`` in QAccessibleCache::deleteInterface).
    While paused, Qt sends no accessibility updates; the cells it gave out keep following
    their items."""
    pause = sys.platform == "darwin" and QAccessible.isActive()
    if pause:
        QAccessible.setActive(False)
    try:
        yield
    finally:
        if pause:
            QAccessible.setActive(True)
