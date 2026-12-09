"""Linking the user's AcoustID account: one button, the approval happens in the browser."""
from __future__ import annotations

import socket

from PySide6.QtCore import QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton

from ...i18n import tr
from ...websources import acoustid
from .. import theme
from .tagsources import run_async

POLL_MS = 3000                      # AcoustID asks to check every few seconds


class AcoustIDLink(QFrame):
    """The state of the link and the one action that fits it: connect, wait, disconnect."""

    def __init__(self, parent=None, open_url=None, request=None, state=None):
        super().__init__(parent)
        self.setObjectName("LinkRow")
        self._open = open_url or (lambda url: QDesktopServices.openUrl(QUrl(url)))
        self._request = request or (lambda: acoustid.request_link(socket.gethostname()))
        self._state = state or acoustid.link_state
        self._pending = ""                  # the key waiting for the user's approval
        self._jobs: list = []
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 8, 12, 8)
        row.setSpacing(12)
        self.text = QLabel()
        self.text.setWordWrap(True)
        row.addWidget(self.text, 1)
        self.button = QPushButton()
        self.button.setAutoDefault(False)
        self.button.clicked.connect(self._clicked)
        row.addWidget(self.button)
        self.timer = QTimer(self)
        self.timer.setInterval(POLL_MS)
        self.timer.timeout.connect(self._poll)
        self._show("linked" if acoustid.user_key() else "none")

    # ------------------------------------------------------------------ states
    def _show(self, state: str, note: str = "") -> None:
        self.state = state
        texts = {
            "none": (tr("Für AcoustID braucht PsyTags ein kostenloses Konto. Die Anmeldung läuft im Browser."),
                     tr("Mit AcoustID verbinden"), True, theme.TEXT),
            "asking": (tr("Verbindung wird vorbereitet …"), tr("Abbrechen"), False, theme.SECONDARY),
            "waiting": (tr("Bitte im Browser bestätigen. Code: {1}", note) if note
                        else tr("Bitte im Browser bestätigen."), tr("Abbrechen"), False, theme.SECONDARY),
            "linked": ("✓ " + tr("Verbunden mit AcoustID"), tr("Trennen"), False, theme.OK_TEXT),
            "failed": (note, tr("Erneut verbinden"), True, theme.ERROR),
        }
        text, button, main, color = texts[state]
        self.text.setText(text)
        self.text.setStyleSheet(f"color: {color};")
        self.button.setText(button)
        self.button.setObjectName("DialogPrimary" if main else "")
        self.button.style().unpolish(self.button)     # the object name decides the look
        self.button.style().polish(self.button)
        self.setAccessibleName(text)

    def _clicked(self) -> None:
        if self.state in ("none", "failed"):
            self._connect()
        elif self.state == "linked":
            acoustid.set_user_key("")
            self._show("none")
        else:                               # asking, waiting: give up
            self.timer.stop()
            self._pending = ""
            self._show("none")

    # ------------------------------------------------------------------ linking
    def _connect(self) -> None:
        self._show("asking")
        request = self._request

        def work():
            try:
                return request(), ""
            except Exception as e:
                return None, getattr(e, "plain", "") or str(e)
        self._jobs.append(run_async(work, self._got_link))

    def _got_link(self, result) -> None:
        link, problem = result
        if self.state != "asking":          # canceled meanwhile
            return
        if link is None:
            self._show("failed", tr("AcoustID ist gerade nicht erreichbar. Später noch einmal versuchen.")
                       + (f" ({problem})" if problem else ""))
            return
        self._pending = link.key
        self._open(link.url)
        self._show("waiting", link.code)
        self.timer.start()

    def _poll(self) -> None:
        key, state = self._pending, self._state

        def work():
            try:
                return key, state(key)
            except Exception:
                return key, "pending"      # no answer this time: ask again
        self._jobs.append(run_async(work, self._answered))

    def _answered(self, result) -> None:
        key, state = result
        if key != self._pending or self.state != "waiting":
            return
        if state == "approved":
            self.timer.stop()
            acoustid.set_user_key(key)
            self._pending = ""
            self._show("linked")
        elif state != "pending":
            self.timer.stop()
            self._pending = ""
            self._show("failed", {"declined": tr("Die Verbindung wurde im Browser abgelehnt."),
                                  "expired": tr("Die Zeit für die Bestätigung ist abgelaufen.")}
                       .get(state, tr("AcoustID kennt diese Verbindung nicht mehr.")))

    def done(self) -> None:
        """The dialog closes: no more checks."""
        self.timer.stop()
