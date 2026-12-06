"""Status messages at the left of the status bar: what runs now with its progress; a click shows the
last few messages in a box above it."""
from __future__ import annotations

import time

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from ..i18n import tr
from .controls import announce

HISTORY = 3
POPUP_WIDTH = 380


class StatusBox(QFrame):
    """Mirrors the status messages and the progress of the main window."""

    def __init__(self, progress: QProgressBar, parent=None):
        super().__init__(parent)
        self.setObjectName("StatusBox")
        self._source = progress
        self.now_changed = None                 # the status button shows the running message too
        self._current = ""
        self._since = ""
        self.history: list[tuple[str, str]] = []
        box = QVBoxLayout(self)
        box.setContentsMargins(12, 10, 12, 12)
        box.setSpacing(6)
        head = QLabel(tr("Aktivität"))
        head.setObjectName("FieldLabel")
        box.addWidget(head)
        self.now = QLabel(tr("Bereit"))
        self.now.setObjectName("StatusNow")
        self.now.setWordWrap(True)
        box.addWidget(self.now)
        self.detail = QLabel()
        self.detail.setObjectName("StatusOld")
        self.detail.setWordWrap(True)
        self.detail.hide()
        box.addWidget(self.detail)
        self.bar = QProgressBar()
        self.bar.setObjectName("StatusBar")
        self.bar.setTextVisible(False)
        self.bar.hide()
        box.addWidget(self.bar)
        self.rule = QFrame()
        self.rule.setObjectName("SectionRule")
        self.rule.hide()
        box.addWidget(self.rule)
        # fixed rows whose text changes: widgets made and dropped per message would pile up
        # while a long job runs, because deleteLater waits for the event loop
        self.rows: list[tuple[QLabel, QLabel]] = []
        for _ in range(HISTORY):
            row = QHBoxLayout()
            row.setSpacing(8)
            stamp = QLabel()
            stamp.setObjectName("StatusTime")
            row.addWidget(stamp, 0, Qt.AlignmentFlag.AlignTop)
            line = QLabel()
            line.setObjectName("StatusOld")
            line.setWordWrap(True)
            row.addWidget(line, 1)
            box.addLayout(row)
            stamp.hide()
            line.hide()
            self.rows.append((stamp, line))
        self.timer = QTimer(self)
        self.timer.setInterval(250)
        self.timer.timeout.connect(self.follow)
        self.timer.start()

    def show_message(self, text: str) -> None:
        """A new message; the one before goes into the list below."""
        text = text or ""
        if text == self._current:
            return
        if self._current and self._current != tr("Bereit"):
            self.history.insert(0, (self._since, self._current))
            del self.history[HISTORY:]
            self._fill_history()
        self._current, self._since = text, time.strftime("%H:%M")
        self.now.setText(text or tr("Bereit"))
        if self.now_changed:
            self.now_changed(text or tr("Bereit"))

    def take_over(self, old: "StatusBox") -> None:
        """The messages of the box of a window that is being replaced."""
        self.history = list(old.history)
        self._current, self._since = old._current, old._since
        self.now.setText(old._current or tr("Bereit"))
        self._fill_history()
        if self.now_changed:
            self.now_changed(old._current or tr("Bereit"))

    def follow(self) -> None:
        """Progress and running requests of the main window."""
        from ..websources import http as wshttp
        src = self._source
        self.bar.setRange(src.minimum(), src.maximum())
        self.bar.setValue(src.value())
        self.bar.setVisible(not src.isHidden())
        running = wshttp.running()
        self.detail.setText(" · ".join(running))
        self.detail.setVisible(bool(running))

    def _fill_history(self) -> None:
        for i, (stamp, line) in enumerate(self.rows):
            when, text = self.history[i] if i < len(self.history) else ("", "")
            stamp.setText(when)
            line.setText(text)
            stamp.setVisible(bool(text))
            line.setVisible(bool(text))
        self.rule.setVisible(bool(self.history))



class _Popup(QFrame):
    """The box above the status bar; it closes on a click outside or Escape like a menu."""

    def __init__(self, button: "StatusButton"):
        super().__init__(button, Qt.WindowType.Popup)
        self.setObjectName("StatusPopup")
        self._button = button
        self.closed_at = 0.0
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)

    def hideEvent(self, event) -> None:
        # the click that closes the popup also reaches the button: it must not open it again
        self.closed_at = time.monotonic()
        self._button.setChecked(False)
        super().hideEvent(event)


class StatusButton(QPushButton):
    """The running message and its progress in the status bar. A click opens the last messages."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("StatusButton")
        self.setCheckable(True)                 # a screen reader hears whether the box is open
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setToolTip(tr("Letzte Meldungen zeigen"))
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 0, 10, 0)
        lay.setSpacing(10)
        self.text = QLabel(tr("Bereit"))
        self.text.setObjectName("StatusButtonText")
        self.text.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.bar = QProgressBar()
        self.bar.setObjectName("StatusBar")
        self.bar.setTextVisible(False)
        self.bar.setFixedWidth(160)
        self.bar.hide()
        for w in (self.text, self.bar):
            w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        lay.addWidget(self.text, 1)
        lay.addWidget(self.bar, 0, Qt.AlignmentFlag.AlignVCenter)
        self.popup = _Popup(self)
        self.box = StatusBox(self.bar)
        self.box.now_changed = self._message
        self.popup.layout().addWidget(self.box)
        self.clicked.connect(self.toggle_popup)
        self._message(tr("Bereit"))

    def _message(self, text: str) -> None:
        self.text.setText(text)
        self.setAccessibleName(tr("Aktivität: {1}", text))
        if text != tr("Bereit"):
            announce(self, text)

    def toggle_popup(self) -> None:
        if self.popup.isVisible() or time.monotonic() - self.popup.closed_at < 0.25:
            self.popup.hide()
            self.setChecked(False)
            return
        self.box.follow()
        self.popup.setFixedWidth(max(POPUP_WIDTH, min(self.width(), 520)))
        self.popup.adjustSize()
        top = self.mapToGlobal(QPoint(0, 0))
        self.popup.move(top.x(), top.y() - self.popup.height() - 4)
        self.setChecked(True)
        self.popup.show()
        self.box.setFocus()
