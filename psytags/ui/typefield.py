"""The album type in the tag panel: types are picked from a list and shown as chips."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QPoint, QSize, Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QFrame, QHBoxLayout, QLabel, QPushButton, QRadioButton, QScrollArea,
                               QSizePolicy, QToolButton, QVBoxLayout, QWidget)

from .. import releasetypes
from ..i18n import tr
from .controls import announce
from .icons import icon

CHIP_HEIGHT = 20
GAP = 4
ARROW_ROOM = 22


class TypeChip(QFrame):
    """One type with a cross that takes it away; an unknown one also has a warning sign."""

    def __init__(self, type_: str, parent: QWidget):
        super().__init__(parent)
        self.type = type_
        self.mark: QLabel | None = None
        known = releasetypes.known(type_)
        self.setObjectName("TypeChip")
        self.setProperty("unknown", not known)
        self.setProperty("current", False)
        line = QHBoxLayout(self)
        line.setContentsMargins(7, 0, 1, 0)
        line.setSpacing(4)
        if not known:
            self.mark = QLabel()
            self.mark.setPixmap(icon("chip-warning").pixmap(QSize(12, 12)))
            line.addWidget(self.mark)
            self.setToolTip(f"{type_}\n{tr('Kein Typ von MusicBrainz')}")
        self.text = QLabel(type_)
        self.text.setTextFormat(Qt.TextFormat.PlainText)
        line.addWidget(self.text)
        self.cross = QToolButton()
        self.cross.setObjectName("ChipCross")
        self.cross.setIcon(icon("chip-remove"))
        self.cross.setIconSize(QSize(10, 10))
        self.cross.setFixedSize(CHIP_HEIGHT - 2, CHIP_HEIGHT - 2)
        self.cross.setFocusPolicy(Qt.FocusPolicy.NoFocus)        # the field has keys for it
        self.cross.setToolTip(tr("{1} entfernen", type_))
        self.cross.setAccessibleName(tr("{1} entfernen", type_))
        line.addWidget(self.cross)

    def fit(self, room: int) -> int:
        """Shorten the text to ``room`` and return the width of the chip."""
        self.ensurePolished()
        self.text.ensurePolished()
        metrics = self.text.fontMetrics()
        self.text.setText(self.type)
        rest = self.sizeHint().width() - metrics.horizontalAdvance(self.type)
        if self.sizeHint().width() > room:
            self.text.setText(metrics.elidedText(self.type, Qt.TextElideMode.ElideRight, max(room - rest - 2, 0)))
        return min(self.sizeHint().width(), room)

    def set_current(self, current: bool) -> None:
        self.setProperty("current", current)
        self.style().unpolish(self)
        self.style().polish(self)


class TypeList(QFrame):
    """The open list: one main type, any number of extra ones. It stays open while types are picked."""

    def __init__(self, field: "TypeField", several: bool):
        super().__init__(field, Qt.WindowType.Popup)
        self.setObjectName("TypeList")
        self.setAttribute(Qt.WidgetAttribute.WA_NoMouseReplay)   # a click on the field only closes it
        self.setAccessibleName(field.label)
        self.field = field
        self.boxes: dict[str, QRadioButton | QCheckBox] = {}
        self.keep: QPushButton | None = None
        self.blank: QPushButton | None = None
        inner = QWidget()
        inner.setObjectName("TypeListInner")
        self.column = QVBoxLayout(inner)
        self.column.setContentsMargins(5, 5, 5, 5)
        self.column.setSpacing(0)
        if several:
            self.keep = self._action(field.keep_text, field.keep)
            self.blank = self._action(field.blank_text, field.blank)
            self._line()
        self._group(tr("Haupttyp"), releasetypes.PRIMARY, QRadioButton)
        self._line()
        self._group(tr("Zusätze"), releasetypes.SECONDARY, QCheckBox)
        self.scroll = QScrollArea()
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.scroll.setWidget(inner)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(1, 1, 1, 1)
        outer.addWidget(self.scroll)
        self.sync()

    def _action(self, text: str, run) -> QPushButton:
        button = QPushButton(text)
        button.setObjectName("TypeAction")
        button.clicked.connect(run)
        button.installEventFilter(self)
        self.column.addWidget(button)
        return button

    def _line(self) -> None:
        line = QFrame()
        line.setObjectName("TypeLine")
        line.setFixedHeight(1)
        self.column.addSpacing(4)
        self.column.addWidget(line)
        self.column.addSpacing(4)

    def _group(self, title: str, names: tuple[str, ...], kind: type) -> None:
        heading = QLabel(title)
        heading.setObjectName("TypeHeading")
        self.column.addWidget(heading)
        for name in names:
            box = kind(name)
            box.setAccessibleDescription(title)
            if kind is QRadioButton:
                box.setAutoExclusive(False)              # the main type can be taken away again
            box.clicked.connect(lambda _on=False, n=name: self.field.toggle(n))
            box.installEventFilter(self)
            self.column.addWidget(box)
            self.boxes[name] = box

    def sync(self) -> None:
        for name, box in self.boxes.items():
            box.setChecked(name in self.field.types)

    def eventFilter(self, obj, e) -> bool:
        if e.type() == QEvent.Type.KeyPress:
            if e.key() in (Qt.Key.Key_Down, Qt.Key.Key_Up):
                rows = [b for b in (self.keep, self.blank, *self.boxes.values()) if b is not None]
                at = rows.index(obj) + (1 if e.key() == Qt.Key.Key_Down else -1)
                if 0 <= at < len(rows):
                    rows[at].setFocus(Qt.FocusReason.TabFocusReason)
                    self.scroll.ensureWidgetVisible(rows[at])
                return True
            if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and obj not in (self.keep, self.blank):
                self.close()
                return True
        return super().eventFilter(obj, e)

    def show_below(self) -> None:
        """Under the field, above it where there is more room, and never higher than the screen."""
        top = self.field.mapToGlobal(QPoint(0, 0))
        screen = self.field.screen().availableGeometry()
        for part in (self, self.scroll, *self.scroll.widget().findChildren(QWidget)):
            part.ensurePolished()                        # the style sheet changes the sizes
        self.column.invalidate()
        margins = self.layout().contentsMargins()
        frame = margins.top() + margins.bottom() + 2
        height = self.scroll.widget().sizeHint().height() + frame
        below = screen.bottom() - (top.y() + self.field.height() + 2)
        above = top.y() - 2 - screen.top()
        down = height <= below or below >= above
        height = min(height, below if down else above)
        width = max(self.field.width(), self.scroll.widget().sizeHint().width() + frame)
        x = max(screen.left(), min(top.x(), screen.right() - width + 1))
        self.setFixedSize(width, height)
        self.move(x, top.y() + self.field.height() + 2 if down else top.y() - 2 - height)
        self.show()
        first = next((b for b in self.boxes.values() if b.isChecked()), self.boxes["Album"])
        first.setFocus(Qt.FocusReason.PopupFocusReason)


class TypeField(QFrame):
    """Stands in for the combo box of a panel field: ``dirty``, ``currentText`` and ``set_values``."""
    user_edited = Signal()
    returnPressed = Signal()

    def __init__(self, label: str, keep_text: str, blank_text: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("TypeField")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMinimumWidth(60)
        self.label, self.keep_text, self.blank_text = label, keep_text, blank_text
        self.types: list[str] = []
        self.chips: list[TypeChip] = []
        self.popup: TypeList | None = None
        self.dirty = False
        self.respelled = False          # the files hold these types with another separator
        self._several = False           # files with different types are selected
        self._current = -1
        self.note = QLabel(self)
        self.note.setObjectName("TypeNote")
        self.arrow = QLabel(self)
        self.arrow.setObjectName("TypeArrow")
        self.arrow.setFixedSize(10, 6)
        self._show()

    def currentText(self) -> str:
        if self._several and not self.dirty:
            return self.keep_text
        return releasetypes.join(self.types)

    def set_values(self, current: str, _choices: list[str]) -> None:
        if self.popup is not None:
            self.popup.close()
            self.popup.deleteLater()
            self.popup = None
        self._several = current == self.keep_text
        self.types = [] if self._several else releasetypes.parse(current)
        self.dirty = self.respelled = False
        self._current = -1
        self._show()

    def toggle(self, name: str) -> None:
        self._change(releasetypes.toggle(self.types, name))

    def remove(self, name: str) -> None:
        self._change([t for t in self.types if t != name])

    def blank(self) -> None:
        self._change([])

    def keep(self) -> None:
        """Back to the types each file has."""
        self._change([], dirty=False)

    def _change(self, types: list[str], dirty: bool = True) -> None:
        self.types, self.dirty = types, dirty
        self._current = min(self._current, len(types) - 1)
        self._show()
        if self.popup is not None:
            self.popup.sync()
        announce(self, self.accessibleName())
        self.user_edited.emit()

    def _show(self) -> None:
        for chip in self.chips:
            chip.hide()
            chip.deleteLater()               # its cross may be the sender
        self.chips = []
        for name in self.types:
            chip = TypeChip(name, self)
            chip.cross.clicked.connect(lambda _on=False, n=name: self.remove(n))
            chip.show()
            self.chips.append(chip)
        note = ""
        if self._several and not self.types:
            note = self.blank_text if self.dirty else self.keep_text
        self.note.setText(note)
        self.note.setVisible(bool(note))
        self.setAccessibleName(f"{self.label}: {note or releasetypes.join(self.types)}".rstrip(": "))
        self._mark_current()
        self._arrange()

    def _mark_current(self) -> None:
        for i, chip in enumerate(self.chips):
            chip.set_current(i == self._current)

    def _arrange(self) -> None:
        """Place the chips in rows; the field grows with them."""
        room = max(self.width() - GAP - ARROW_ROOM, 40)
        x, y = GAP, GAP
        for chip in self.chips:
            width = chip.fit(room)
            if x > GAP and x + width > GAP + room:
                x, y = GAP, y + CHIP_HEIGHT + GAP
            chip.setGeometry(x, y, width, CHIP_HEIGHT)
            x += width + GAP
        self.setFixedHeight(y + CHIP_HEIGHT + GAP)
        self.note.setGeometry(7, 0, room, self.height())
        self.arrow.move(self.width() - 15, (CHIP_HEIGHT + 2 * GAP - self.arrow.height()) // 2)

    def open_list(self) -> None:
        if not self.isEnabled() or (self.popup is not None and self.popup.isVisible()):
            return
        if self.popup is not None:
            self.popup.deleteLater()
        self.popup = TypeList(self, self._several)
        self.popup.show_below()

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        if e.size().width() != e.oldSize().width():
            self._arrange()

    def changeEvent(self, e) -> None:
        super().changeEvent(e)
        if e.type() == QEvent.Type.EnabledChange:
            self.arrow.setVisible(self.isEnabled())

    def focusOutEvent(self, e) -> None:
        super().focusOutEvent(e)
        if e.reason() != Qt.FocusReason.PopupFocusReason:
            self._current = -1
            self._mark_current()

    def mousePressEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.LeftButton:
            self.setFocus(Qt.FocusReason.MouseFocusReason)
            self.open_list()

    _OPEN = (Qt.Key.Key_Down, Qt.Key.Key_Space, Qt.Key.Key_F4)
    _REMOVE = (Qt.Key.Key_Delete, Qt.Key.Key_Backspace)
    _MOVE = (Qt.Key.Key_Left, Qt.Key.Key_Right)

    def event(self, e) -> bool:
        # the window has shortcuts on some of these keys
        if e.type() == QEvent.Type.ShortcutOverride and e.key() in self._REMOVE + self._MOVE + self._OPEN \
                and e.modifiers() in (Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.KeypadModifier):
            e.accept()
            return True
        return super().event(e)

    def keyPressEvent(self, e) -> None:
        key = e.key()
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.returnPressed.emit()
        elif key in self._OPEN:
            self.open_list()
        elif key in self._REMOVE:
            if self.types:
                self.remove(self.types[self._current])       # without a marked one the last
        elif key in self._MOVE:
            if self.types:
                step = -1 if key == Qt.Key.Key_Left else 1
                start = self._current if self._current >= 0 else len(self.types)
                self._current = max(0, min(start + step, len(self.types) - 1))
                self._mark_current()
                announce(self, self.types[self._current])
        else:
            super().keyPressEvent(e)
