"""Every dialog stays fully on a screen: when it appears and whenever it grows."""
from __future__ import annotations

import logging

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QMainWindow, QWidget

log = logging.getLogger(__name__)
# menus, combo box lists and tooltips place themselves; the main window is the user's
_LEFT_OUT = {Qt.WindowType.Popup, Qt.WindowType.ToolTip, Qt.WindowType.SplashScreen,
             Qt.WindowType.Desktop, Qt.WindowType.Drawer}
SETTLE_MS = 200                             # macOS may place a new window once more after showing it


def _is_dialog(w) -> bool:
    """Every window but the main window, menus and tooltips: dialogs, message boxes and the
    progress and summary windows alike, whatever window type they were given."""
    return (isinstance(w, QWidget) and w.isWindow() and not isinstance(w, QMainWindow)
            and w.windowType() not in _LEFT_OUT)


def _screen_of(w: QWidget):
    screen = QGuiApplication.screenAt(w.frameGeometry().center())
    if screen is None and w.parentWidget() is not None:
        screen = w.parentWidget().window().screen()
    return screen or w.screen() or QGuiApplication.primaryScreen()


def placed(frame: QRect, area: QRect) -> QPoint:
    """Top left of ``frame`` moved the least so that it lies inside ``area``; a frame taller
    or wider than the area keeps its top and left edge (title bar) visible."""
    x = max(area.left(), min(frame.left(), area.right() - frame.width() + 1))
    y = max(area.top(), min(frame.top(), area.bottom() - frame.height() + 1))
    return QPoint(x, y)


def fit(w: QWidget) -> None:
    """Shrink ``w`` to the free area of its screen if it is larger, then move it inside."""
    if not w.isVisible() or w.isMaximized() or w.isFullScreen():
        return
    screen = _screen_of(w)
    if screen is None:
        return
    area = screen.availableGeometry()
    frame, inner = w.frameGeometry(), w.geometry()
    extra_w, extra_h = frame.width() - inner.width(), frame.height() - inner.height()
    width = min(inner.width(), area.width() - extra_w)
    height = min(inner.height(), area.height() - extra_h)
    if (width, height) != (inner.width(), inner.height()):
        w.resize(width, height)                    # never below its minimum size
    frame = QRect(frame.topLeft(), w.size() + frame.size() - inner.size())
    target = placed(frame, area)
    if target != frame.topLeft():
        w.move(target)
    if (width, height) != (inner.width(), inner.height()) or target != frame.topLeft():
        log.info("Window %r kept on screen %s: %d,%d %dx%d -> %d,%d %dx%d", w.windowTitle(), screen.name(),
                 inner.x(), inner.y(), inner.width(), inner.height(), target.x(), target.y(), width, height)


class KeepOnScreen(QObject):
    """Installed once on the application."""

    def eventFilter(self, watched, event) -> bool:
        kind = event.type()
        if kind in (QEvent.Type.Show, QEvent.Type.Resize) and _is_dialog(watched):
            # after the window system has placed it and drawn its frame
            QTimer.singleShot(0, watched, lambda w=watched: fit(w))
            if kind == QEvent.Type.Show:
                # and once more: on macOS a new window can still be moved after it appeared
                QTimer.singleShot(SETTLE_MS, watched, lambda w=watched: fit(w))
        return False
