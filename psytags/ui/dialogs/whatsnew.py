"""The window "What's new": the highlights of this version and its changelog, in two tabs."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from ... import __version__
from ...i18n import tr
from ...whatsnew import notes
from ..controls import Segmented, announce, dialog_heading
from ..newscards import NewsCards
from . import update

HIGHLIGHTS, CHANGELOG = "highlights", "changelog"


def local_date(iso: str) -> str:
    """2026-12-12 in the date format of the chosen language; other text stays as it is."""
    from PySide6.QtCore import QDate, QLocale
    from ...i18n import language
    day = QDate.fromString(iso.strip(), "yyyy-MM-dd")
    return QLocale(language()).toString(day, QLocale.FormatType.LongFormat) if day.isValid() else iso


class WhatsNewDialog(QDialog):
    def __init__(self, parent=None, version: str = __version__, fetch=notes.fetch_text):
        super().__init__(parent)
        self.version = version
        self.texts = {HIGHLIGHTS: None, CHANGELOG: notes.changelog(version)}
        self.setWindowTitle(tr("Was ist neu"))
        self.setMinimumSize(560, 520)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)
        head_row = QHBoxLayout()
        date = local_date(notes.date_of(version))
        self.released = tr("Erschienen am {1}", date) if date else ""
        head, _, self.lead = dialog_heading(tr("Was ist neu in PsyTags {1}", version))
        self.lead.hide()
        head_row.addWidget(head, 1)
        self.tabs = Segmented()
        self.tabs.addItem(tr("Highlights"), HIGHLIGHTS)
        self.tabs.addItem(tr("Changelog"), CHANGELOG)
        self.tabs.setAccessibleName(tr("Ansicht der Neuerungen"))
        self.tabs.currentIndexChanged.connect(lambda _i: self._show())
        head_row.addWidget(self.tabs, 0, Qt.AlignmentFlag.AlignTop)
        lay.addLayout(head_row)
        self.body = NewsCards()
        self.body.setAccessibleName(tr("Neuerungen"))
        lay.addWidget(self.body, 1)
        foot = QHBoxLayout()
        self.source = QLabel()
        self.source.setObjectName("SmallPrint")
        self.source.setWordWrap(True)
        foot.addWidget(self.source, 1)
        close = QPushButton(tr("Schließen"))
        close.setObjectName("DialogPrimary")
        close.setDefault(True)
        close.clicked.connect(self.accept)
        foot.addWidget(close)
        lay.addLayout(foot)
        self.body.setPlainText(tr("Wird geladen…"))
        self._show()
        # the release's own text may be newer than the built-in one: load it in the background
        self._job = update.start(lambda _p: notes.highlights(version, fetch), self._loaded)

    def _loaded(self, text, error) -> None:
        self.texts[HIGHLIGHTS] = text if error is None else notes.highlights(self.version, None)
        self._show()

    def _show(self) -> None:
        which = self.tabs.currentData()
        text = self.texts[which]
        if text is None:
            return
        self.body.setMarkdown(text or tr("Zu dieser Version gibt es noch keinen Eintrag."))
        lead = self.body.lead if self.body.cards else ""
        self.lead.setText(lead)
        self.lead.setVisible(bool(lead))
        source = (tr("Technischer Teil, englisch, wie auf GitHub") if which == CHANGELOG
                  else tr("Text vom Release auf GitHub, ohne Internet der eingebaute Stand"))
        self.source.setText(" · ".join(p for p in (self.released, source) if p))
        announce(self, self.tabs.buttons[self.tabs.currentIndex()].text())
