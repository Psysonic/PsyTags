"""What's new as cards: one framed card per section, short lists two to a row."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QGridLayout, QLabel, QScrollArea, QVBoxLayout, QWidget

from ..whatsnew import cards


def _text_label(rich: str, name: str = "") -> QLabel:
    label = QLabel(rich)
    label.setTextFormat(Qt.TextFormat.RichText)
    label.setWordWrap(True)
    label.setOpenExternalLinks(True)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
    label.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
    if name:
        label.setObjectName(name)
    return label


class NewsCards(QScrollArea):
    """Shows Markdown of WHATS_NEW.md or CHANGELOG.md. ``lead`` is the text before the first
    heading; with ``show_lead`` it stands above the cards, else the dialog shows it itself."""

    def __init__(self, parent=None, show_lead: bool = False):
        super().__init__(parent)
        self.show_lead = show_lead
        self.lead = ""
        self.cards: list[QFrame] = []
        self._plain = ""
        self.setObjectName("NewsCards")
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self._fill([], "")

    def _fill(self, sections: list[cards.Section], top: str) -> None:
        inner = QWidget()
        inner.setObjectName("NewsCardsInner")
        column = QVBoxLayout(inner)
        column.setContentsMargins(0, 0, 4, 0)
        column.setSpacing(10)
        self.cards = []
        if top:
            column.addWidget(_text_label(cards.html(top), "NewsLead"))
        for row in cards.rows(sections):
            grid = QGridLayout()
            grid.setSpacing(10)
            for i, section in enumerate(row):
                grid.addWidget(self._card(section, len(row) > 1 and i == 1), 0, i)
                grid.setColumnStretch(i, 1)
            column.addLayout(grid)
        column.addStretch(1)
        self.setWidget(inner)

    def _card(self, section: cards.Section, second: bool) -> QFrame:
        card = QFrame()
        card.setObjectName("NewsCard")
        card.setAccessibleName(section.title)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(4)
        if section.title:
            title = QLabel(section.title)
            title.setObjectName("NewsCardTitleSecond" if second else "NewsCardTitle")
            title.setWordWrap(True)
            lay.addWidget(title)
        lay.addWidget(_text_label(cards.html(section.body)))
        lay.addStretch(1)                       # beside a longer card the text stays at the top
        self.cards.append(card)
        return card

    def setMarkdown(self, text: str) -> None:
        self.lead, sections = cards.split(text)
        self._fill(sections, self.lead if self.show_lead or not sections else "")
        parts = [self.lead] if self.lead else []
        for s in sections:
            body = "\n".join(cards.BULLET.sub("", line) for line in s.body.splitlines())
            parts += [p for p in (s.title, body) if p]
        self._plain = "\n".join(parts)

    def setPlainText(self, text: str) -> None:
        self.lead = ""
        self._fill([], "")
        self.widget().layout().insertWidget(0, QLabel(text))
        self._plain = text

    def toPlainText(self) -> str:
        return self._plain
