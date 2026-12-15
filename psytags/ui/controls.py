"""Small controls of the settings pages: a switch, a row of exclusive buttons, the number format."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy,
                               QToolTip, QVBoxLayout, QWidget)

from .. import config, i18n, numbering
from ..i18n import tr
from . import theme


def announce(widget: QWidget, text: str) -> None:
    """Tell a screen reader politely, without moving the focus; without one nothing happens."""
    from PySide6.QtGui import QAccessible, QAccessibleAnnouncementEvent
    if QAccessible.isActive():
        QAccessible.updateAccessibility(QAccessibleAnnouncementEvent(widget, text))


class ElidedLabel(QLabel):
    """One line of plain text that ends in "…" where the room ends; the tooltip then has all of it.
    ``text()`` stays whole, so a screen reader reads the full text."""

    def __init__(self, text: str = "", parent: QWidget | None = None):
        super().__init__(text, parent)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

    def shown_text(self) -> str:
        return self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight, self.contentsRect().width())

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        self.style().drawItemText(painter, self.contentsRect(), int(self.alignment()), self.palette(),
                                  self.isEnabled(), self.shown_text(), self.foregroundRole())

    def event(self, event) -> bool:
        if event.type() == QEvent.Type.ToolTip:
            if self.shown_text() != self.text():
                QToolTip.showText(event.globalPos(), self.text(), self)
            return True
        return super().event(event)


SWITCH_SIZE = QSize(38, 22)


def dialog_heading(title: str, subtitle: str = "") -> tuple[QWidget, QLabel, QLabel]:
    """Title and a line below it, as every dialog of PsyTags opens."""
    box = QWidget()
    column = QVBoxLayout(box)
    column.setContentsMargins(0, 0, 0, 0)
    column.setSpacing(2)
    head = QLabel(title)
    head.setObjectName("DialogTitle")
    head.setWordWrap(True)
    sub = QLabel(subtitle)
    sub.setObjectName("DialogSubtitle")
    sub.setWordWrap(True)
    column.addWidget(head)
    column.addWidget(sub)
    return box, head, sub


def row_button(button: QPushButton) -> QPushButton:
    """A button beside the OK/Cancel box gets the box's height (theme.py: row="true")."""
    button.setProperty("row", True)
    button.style().unpolish(button)
    button.style().polish(button)
    return button


def primary(button: QPushButton) -> QPushButton:
    """The main action of a dialog: filled in the accent, like Save in the options."""
    button.setObjectName("DialogPrimary")
    button.style().unpolish(button)                 # the style was taken when the button was made
    button.style().polish(button)
    return button


def language_box(chosen: str) -> QComboBox:
    """The languages by their own names; the first entry follows the system ("")."""
    box = QComboBox()
    box.addItem(tr("Systemsprache ({1})", i18n.native_name(config.system_language())), "")
    for code, name in i18n.LANGUAGES:
        box.addItem(name, code)
    box.setCurrentIndex(max(0, box.findData(chosen)))
    return box


def paint_switch(painter: QPainter, rect: QRect, on: bool, focus: bool = False, enabled: bool = True) -> None:
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setOpacity(1.0 if enabled else 0.45)
    radius = rect.height() / 2
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(theme.ACCENT if on else theme.HOVER))
    painter.drawRoundedRect(QRectF(rect), radius, radius)
    knob = rect.height() - 6
    x = rect.right() - knob - 2 if on else rect.left() + 3
    painter.setBrush(QColor(theme.ACCENT_TEXT if on else theme.TEXT))
    painter.drawEllipse(QRectF(x, rect.top() + 3, knob, knob))
    if focus:
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(theme.TEXT), 1.5))
        painter.drawRoundedRect(QRectF(rect).adjusted(1, 1, -1, -1), radius - 1, radius - 1)
    painter.restore()


class Switch(QCheckBox):
    """On or off, drawn as a switch; everything else works like a check box."""

    def __init__(self, parent=None):
        super().__init__("", parent)
        self.setFixedSize(SWITCH_SIZE)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)    # the ring shows for the keyboard only

    def hitButton(self, _pos) -> bool:
        return True

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        paint_switch(painter, self.rect(), self.isChecked(), self.hasFocus(), self.isEnabled())


class _RowLabel(QLabel):
    """The text of a settings row; a click on it works the row's switch."""
    clicked = Signal()

    def mouseReleaseEvent(self, event) -> None:
        super().mouseReleaseEvent(event)
        self.clicked.emit()


def add_row(area: QVBoxLayout, text: str, control: QWidget) -> None:
    """A settings row: the text on the left, the control on the right."""
    row = QHBoxLayout()
    row.setSpacing(20)
    label = _RowLabel(text)
    if isinstance(control, Switch):
        label.clicked.connect(control.toggle)
        control.setAccessibleName(text)
    row.addWidget(label)
    row.addStretch(1)
    row.addWidget(control)
    area.addLayout(row)


def add_switch(area: QVBoxLayout, text: str, on: bool) -> Switch:
    switch = Switch()
    switch.setChecked(on)
    add_row(area, text, switch)
    return switch


class NumberFormatEditor(QWidget):
    """The format of track and disc numbers with a live example."""

    def __init__(self, parent=None):
        super().__init__(parent)
        area = QVBoxLayout(self)
        area.setContentsMargins(0, 0, 0, 0)
        area.setSpacing(12)
        fmt = numbering.NumberFormat.load()
        self.boxes: dict[str, Switch] = {}
        for name, text in (("track_zeros", "Track mit führender Null"), ("track_total", "Track mit Gesamtzahl"),
                           ("disc_on", "Discnummer schreiben"), ("disc_zeros", "Disc mit führender Null"),
                           ("disc_total", "Disc mit Gesamtzahl")):
            box = add_switch(area, tr(text), getattr(fmt, name))
            box.toggled.connect(self._show_example)
            self.boxes[name] = box
        self.sample = QLabel()
        self.sample.setObjectName("NumberSample")
        area.addWidget(self.sample, 0, Qt.AlignmentFlag.AlignLeft)
        self._show_example()

    def format(self) -> numbering.NumberFormat:
        return numbering.NumberFormat(**{name: box.isChecked() for name, box in self.boxes.items()})

    def _show_example(self, *_args) -> None:
        track, disc = numbering.example(self.format())
        self.sample.setText(tr("Beispiel: Track {1}, Disc {2}", track, disc) if disc else tr("Beispiel: Track {1}", track))


class Segmented(QFrame):
    """Exclusive buttons in a row, read like a combo box."""
    currentIndexChanged = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Segmented")
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(2, 2, 2, 2)
        self._layout.setSpacing(0)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._group.idToggled.connect(lambda index, on: on and self.currentIndexChanged.emit(index))
        self.buttons: list[QPushButton] = []
        self._data: list = []

    def addItem(self, text: str, data=None) -> None:
        button = QPushButton(text)
        button.setObjectName("SegmentButton")
        button.setCheckable(True)
        button.setAutoDefault(False)
        button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._group.addButton(button, len(self.buttons))
        self._layout.addWidget(button)
        self.buttons.append(button)
        self._data.append(data)
        if len(self.buttons) == 1:
            button.setChecked(True)

    def count(self) -> int:
        return len(self.buttons)

    def findData(self, data) -> int:
        return self._data.index(data) if data in self._data else -1

    def currentIndex(self) -> int:
        return self._group.checkedId()

    def currentData(self):
        return self._data[self.currentIndex()]

    def setCurrentIndex(self, index: int) -> None:
        if 0 <= index < len(self.buttons):
            self.buttons[index].setChecked(True)

    def select(self, data, fallback=None) -> None:
        """Select the item with this data, else the one with ``fallback``."""
        index = self.findData(data)
        self.setCurrentIndex(index if index >= 0 else self.findData(fallback))

    def as_swatches(self, colors: list[dict]) -> None:
        """Show the buttons as small previews of a theme, one colors dict per button."""
        self.setObjectName("Swatches")
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(10)
        for button, c in zip(self.buttons, colors):
            button.setObjectName("")
            button.setFixedSize(128, 62)
            button.setStyleSheet(
                f"QPushButton {{ background: {c['BACKGROUND']}; color: {c['TEXT']}; border: 2px solid {c['BORDER']};"
                f" border-radius: 8px; text-align: left; padding: 8px; }}"
                f" QPushButton:checked {{ border-color: {theme.ACCENT}; }}"
                f" QPushButton:focus {{ border-color: {theme.ACCENT_HOVER}; }}")
