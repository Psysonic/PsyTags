"""Rename: the naming scheme is put together from building blocks, nothing has to be typed.
Built like the chip editor and the "Saved as" field of PsyAudio, so the suite reads the same."""
from __future__ import annotations

import html
import os

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QFrame,
                               QHBoxLayout, QLabel, QLineEdit, QListView, QListWidget, QListWidgetItem, QPushButton,
                               QSizePolicy, QStyle, QStyledItemDelegate, QVBoxLayout, QWidget)

from ... import convert, namescheme
from ...i18n import tr
from ...websources import albumauto
from .. import theme
from ..controls import Segmented, dialog_heading, primary, row_button
from ..persist import remember

ROLE = Qt.ItemDataRole.UserRole
CHIP_HEIGHT = 28
ICON = 14


def _kind(token: str) -> str:
    if token == namescheme.FOLDER:
        return "dir"
    return "sep" if token in namescheme.SEPARATORS else "data"


def _folder_path(r: QRectF) -> QPainterPath:
    """The outline of a folder (as the Lucide icon) inside ``r``."""
    x, y, w, h = r.x(), r.y(), r.width(), r.height()
    path = QPainterPath()
    path.moveTo(x, y + h * 0.12)
    path.lineTo(x + w * 0.38, y + h * 0.12)
    path.lineTo(x + w * 0.5, y + h * 0.27)
    path.lineTo(x + w, y + h * 0.27)
    path.lineTo(x + w, y + h * 0.9)
    path.lineTo(x, y + h * 0.9)
    path.closeSubpath()
    return path


def _draw_icon(painter: QPainter, r: QRectF, color: str, which: str) -> None:
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor(color), 1.3)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    inner = r.adjusted(1, 1, -1, -1)
    if which == "folder":
        painter.drawPath(_folder_path(inner))
    else:                                                  # plus
        c = inner.center()
        half = inner.width() * 0.4
        painter.drawLine(QPointF(c.x() - half, c.y()), QPointF(c.x() + half, c.y()))
        painter.drawLine(QPointF(c.x(), c.y() - half), QPointF(c.x(), c.y() + half))
    painter.restore()


def _icon(which: str, color: str) -> QIcon:
    pixmap = QPixmap(ICON * 2, ICON * 2)
    pixmap.setDevicePixelRatio(2)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    _draw_icon(painter, QRectF(0, 0, ICON, ICON), color, which)
    painter.end()
    return QIcon(pixmap)


class _ChipDelegate(QStyledItemDelegate):
    """Paints a building block like PsyAudio's chips: values plain, separators quiet, the new
    folder in the accent with a folder icon."""

    def sizeHint(self, option, index) -> QSize:
        token = index.data(ROLE)
        width = option.fontMetrics.horizontalAdvance(index.data()) + 20
        if _kind(token) == "dir":
            width += ICON + 6
        if _kind(token) == "sep":
            width = max(width - 4, CHIP_HEIGHT)
        return QSize(width, CHIP_HEIGHT)

    def paint(self, painter, option, index) -> None:
        kind = _kind(index.data(ROLE))
        hover = bool(option.state & QStyle.StateFlag.State_MouseOver)
        focus = bool(option.state & QStyle.StateFlag.State_HasFocus)
        background, border, ink = theme.BUTTON, theme.BORDER, theme.TEXT
        if kind == "sep":
            ink = theme.SECONDARY
        if kind == "dir":
            background, border, ink = theme.SELECTION, theme.ACCENT, theme.ACCENT_INK
        elif hover:
            background = theme.HOVER
        if focus and option.widget is not None and option.widget.hasFocus():
            border = theme.ACCENT
        r = QRectF(option.rect).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(border), 1))
        painter.setBrush(QColor(background))
        painter.drawRoundedRect(r, 6, 6)
        text = r.adjusted(10, 0, -10, 0)
        if kind == "dir":
            _draw_icon(painter, QRectF(text.x(), r.center().y() - ICON / 2, ICON, ICON), ink, "folder")
            text.setLeft(text.left() + ICON + 6)
        painter.setPen(QColor(ink))
        painter.setFont(option.font)
        align = Qt.AlignmentFlag.AlignCenter if kind == "sep" else Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft
        painter.drawText(r if kind == "sep" else text, align, index.data())
        painter.restore()


class _ChipList(QListWidget):
    """The building blocks; Alt+arrow keys move the focused one, Delete removes it."""
    remove_requested = Signal(QListWidgetItem)

    def keyPressEvent(self, event) -> None:
        row = self.currentRow()
        alt = event.modifiers() & Qt.KeyboardModifier.AltModifier
        if alt and event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right) and row >= 0:
            to = row - 1 if event.key() == Qt.Key.Key_Left else row + 1
            if 0 <= to < self.count():
                item = self.takeItem(row)
                self.insertItem(to, item)
                self.setCurrentRow(to)
            return
        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace) and row >= 0:
            self.remove_requested.emit(self.item(row))
            return
        super().keyPressEvent(event)

    def fit(self) -> None:
        """As high as its rows of blocks, at least one row."""
        self.doItemsLayout()
        bottom = max((self.visualItemRect(self.item(i)).bottom() for i in range(self.count())), default=0)
        self.setFixedHeight(max(bottom, CHIP_HEIGHT) + 2 * self.spacing() + 2)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            QTimer.singleShot(0, self.fit)


class _FlowRow(QWidget):
    """Buttons in rows of ``per_line``."""

    def __init__(self, buttons: list[QPushButton], per_line: int):
        super().__init__()
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(6)
        for start in range(0, len(buttons), per_line):
            line = QHBoxLayout()
            line.setSpacing(6)
            for b in buttons[start:start + per_line]:
                line.addWidget(b)
            line.addStretch(1)
            column.addLayout(line)


class SchemeEditor(QWidget):
    """The building blocks of the naming scheme and what the first of ``tracks`` is saved as."""
    usable = Signal(bool)

    def __init__(self, tracks: list, parent=None, among: list | None = None):
        super().__init__(parent)
        self.tracks = tracks
        self._kind_of = namescheme.kinds(tracks, among)
        self._discs = albumauto.numbered_discs(list(among or []) + list(tracks))
        # the two schemes: the one shown lives in the chips, the other one here
        self._lists = {namescheme.MULTI: namescheme.load(namescheme.MULTI),
                       namescheme.SINGLE: namescheme.load(namescheme.SINGLE)}
        self._shown = namescheme.MULTI
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(14)
        lay.addWidget(self._blocks_part())
        lay.addWidget(self._saved_part())
        lay.addWidget(self._options_part())
        self.fill(self._lists[namescheme.MULTI])
        self.single_box.setChecked(namescheme.single_enabled())

    # ------------------------------------------------------------------ parts
    def _blocks_part(self) -> QWidget:
        part = QWidget()
        column = QVBoxLayout(part)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(7)
        label = QLabel(tr("Bausteine"))
        label.setObjectName("FieldLabel")
        column.addWidget(label)

        # albums with one CD can be named without the disc number
        self.single_box = QCheckBox(tr("Alben mit einer CD anders benennen"))
        self.single_box.setToolTip(tr("Mehrere CDs: ein Album mit mehreren Disc-Nummern oder einer Angabe wie 1/2."))
        self.kind = Segmented()
        self.kind.setAccessibleName(tr("Bausteine für"))
        self.kind.addItem(tr("Mehrere CDs"), namescheme.MULTI)
        self.kind.addItem(tr("Eine CD"), namescheme.SINGLE)
        self.kind.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.kind.setVisible(False)
        self.kind.currentIndexChanged.connect(lambda _i: self._show_kind(self.kind.currentData()))
        self.single_box.toggled.connect(self._single_toggled)
        top = QHBoxLayout()
        top.addWidget(self.single_box)
        top.addStretch(1)
        top.addWidget(self.kind)
        column.addLayout(top)

        self.chips = _ChipList()
        self.chips.setObjectName("SchemeChips")
        self.chips.setAccessibleName(tr("Bausteine"))
        self.chips.setItemDelegate(_ChipDelegate(self.chips))
        self.chips.setMouseTracking(True)
        self.chips.setFlow(QListView.Flow.LeftToRight)
        self.chips.setWrapping(True)
        self.chips.setResizeMode(QListView.ResizeMode.Adjust)
        self.chips.setSpacing(3)
        self.chips.setFixedHeight(2 * (CHIP_HEIGHT + 6) + 2)
        # Qt only drags selected items; the delegate never paints the selection.
        self.chips.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.chips.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.chips.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.chips.itemClicked.connect(self.remove)
        self.chips.remove_requested.connect(self.remove)
        model = self.chips.model()
        model.rowsInserted.connect(self._changed)
        model.rowsRemoved.connect(self._changed)
        model.rowsMoved.connect(self._changed)
        label.setBuddy(self.chips)
        column.addWidget(self.chips)

        self.add_button = QPushButton(tr("Baustein"))
        self.add_button.setObjectName("AddChip")
        self.add_button.setIcon(_icon("plus", theme.SECONDARY))
        self.add_button.setCheckable(True)
        self.add_button.setAutoDefault(False)
        self.add_button.toggled.connect(self._toggle_pick)
        line = QHBoxLayout()
        line.addWidget(self.add_button)
        line.addStretch(1)
        column.addLayout(line)
        column.addWidget(self._pick_part())

        hint = QLabel(tr("Ziehen sortiert, Klick entfernt. „Neuer Ordner“ trennt den Ordnernamen vom Dateinamen."))
        hint.setObjectName("SmallPrint")
        hint.setWordWrap(True)
        column.addWidget(hint)
        return part

    def _pick_part(self) -> QFrame:
        self.pick = QFrame()
        self.pick.setObjectName("ChipPick")
        column = QVBoxLayout(self.pick)
        column.setContentsMargins(12, 12, 12, 12)
        column.setSpacing(6)
        data = QLabel(tr("Daten"))
        data.setObjectName("FieldLabel")
        column.addWidget(data)
        column.addWidget(_FlowRow([self._chip_button(t) for t in namescheme.DATA], 7))
        signs = QLabel(tr("Trenner"))
        signs.setObjectName("FieldLabel")
        column.addWidget(signs)
        column.addWidget(_FlowRow([self._chip_button(t) for t in namescheme.SEPARATORS]
                                  + [self._chip_button(namescheme.FOLDER)], 10))
        self.pick.setVisible(False)
        return self.pick

    def _chip_button(self, token: str) -> QPushButton:
        b = QPushButton(namescheme.label(token))
        b.setObjectName({"dir": "DirChip", "sep": "SepChip"}.get(_kind(token), "Chip"))
        if _kind(token) == "dir":
            b.setIcon(_icon("folder", theme.ACCENT_INK))
        b.setAutoDefault(False)
        b.clicked.connect(lambda _=False, t=token: self.add(t))
        return b

    def _toggle_pick(self, on: bool) -> None:
        self.pick.setVisible(on)
        self.add_button.setIcon(_icon("plus", theme.ACCENT_INK if on else theme.SECONDARY))

    def _single_toggled(self, on: bool) -> None:
        self.kind.setVisible(on)
        if not on:
            self.kind.select(namescheme.MULTI)          # the scheme for all is the one for several CDs
        self._changed()

    def _show_kind(self, kind: str) -> None:
        if kind == self._shown:
            return
        self._lists[self._shown] = self.tokens()
        self._shown = kind
        self.fill(self._lists[kind])

    def schemes(self) -> tuple[list[str], list[str] | None]:
        """The scheme for several CDs, and the one for one CD or None when there is only one."""
        lists = dict(self._lists)
        lists[self._shown] = self.tokens()
        return lists[namescheme.MULTI], lists[namescheme.SINGLE] if self.single_box.isChecked() else None

    def reset(self) -> None:
        """"Default" for the scheme shown."""
        self.fill(namescheme.default(self._shown))

    def _example(self, kind: str | None):
        """A file of an album of this kind, else the first one."""
        if kind is not None:
            for t in self.tracks:
                if self._kind_of.get(id(t)) == kind:
                    return t
        return self.tracks[0] if self.tracks else None

    def _saved_part(self) -> QWidget:
        part = QWidget()
        column = QVBoxLayout(part)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(7)
        label = QLabel(tr("So wird gespeichert"))
        label.setObjectName("FieldLabel")
        column.addWidget(label)
        self.preview = QLabel()
        self.preview.setObjectName("SavedPath")
        self.preview.setWordWrap(True)
        self.preview.setTextFormat(Qt.TextFormat.RichText)
        self.preview.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.preview.ensurePolished()                  # the mono font of the style sheet
        # a wrapped label claims one line in the minimum size; two keep the rest from being squeezed
        self.preview.setMinimumHeight(self.preview.fontMetrics().lineSpacing() * 2 + 22)
        label.setBuddy(self.preview)
        column.addWidget(self.preview)
        return part

    def _options_part(self) -> QFrame:
        card = QFrame()
        card.setObjectName("OptionsCard")
        outer = QVBoxLayout(card)
        outer.setContentsMargins(14, 12, 14, 12)
        body = QWidget()                     # the card's own children lose their background, the boxes need theirs
        outer.addWidget(body)
        column = QVBoxLayout(body)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(8)
        # two groups: where the album goes, and what goes into its folder besides the music
        column.addWidget(self._group_label(tr("Ordner")))
        column.addWidget(self._target_part())
        self.cleanup_box = QCheckBox(tr("Alte Ordner und Reste wie Bilder in den Papierkorb verschieben"))
        self.cleanup_box.setChecked(namescheme.cleanup_enabled())
        column.addWidget(self.cleanup_box)
        column.addSpacing(10)
        column.addWidget(self._group_label(tr("Dateien im Albumordner")))
        self.cover_box = QCheckBox(tr("Cover als Bilddatei in den Albumordner legen (cover.jpg)"))
        self.cover_box.setChecked(namescheme.cover_file_enabled())
        column.addWidget(self.cover_box)
        self.rip_box = QCheckBox(tr("CUE-Sheets an die neuen Namen anpassen und mit den Logs mitnehmen"))
        self.rip_box.setChecked(namescheme.rip_files_enabled())
        column.addWidget(self.rip_box)
        self.cue_box = QCheckBox(tr("Fehlende CUE-Sheets aus den Tags anlegen"))
        self.cue_box.setChecked(namescheme.new_cue_enabled())
        column.addWidget(self.cue_box)
        return card

    @staticmethod
    def _group_label(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("FieldLabel")
        return label

    def _target_part(self) -> QWidget:
        """Optional: finished albums go to a folder of their own instead of next to the old one."""
        part = QWidget()
        column = QVBoxLayout(part)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(6)
        self.target_box = QCheckBox(tr("Fertige Alben in einen eigenen Ordner verschieben"))
        self.target_box.setChecked(bool(namescheme.target_folder()))
        column.addWidget(self.target_box)
        self.target_row = QWidget()
        rows = QVBoxLayout(self.target_row)
        rows.setContentsMargins(26, 0, 0, 4)            # under the text of the box
        rows.setSpacing(4)
        line = QHBoxLayout()
        self.target_edit = QLineEdit(namescheme.saved_target_folder())
        self.target_edit.setAccessibleName(tr("Zielordner"))
        self.target_edit.setPlaceholderText(tr("Ordner wählen…"))
        line.addWidget(self.target_edit, 1)
        choose = QPushButton(tr("Wählen…"))
        choose.setAutoDefault(False)
        choose.setAccessibleName(tr("Zielordner wählen"))
        choose.clicked.connect(self._choose_target)
        line.addWidget(choose)
        rows.addLayout(line)
        hint = QLabel(tr("Ohne Haken bleibt das Album neben dem alten Ordner. Der Ordner wird gemerkt."))
        hint.setObjectName("SmallPrint")
        hint.setWordWrap(True)
        rows.addWidget(hint)
        column.addWidget(self.target_row)
        self.target_row.setVisible(self.target_box.isChecked())
        self.target_box.toggled.connect(self._target_toggled)
        self.target_edit.textChanged.connect(self._changed)
        return part

    # ------------------------------------------------------------------ target folder
    def _target_toggled(self, on: bool) -> None:
        self.target_row.setVisible(on)
        if on:
            self.target_edit.setFocus()
        self._changed()

    def start_folder(self) -> str:
        """Where choosing a target folder starts: the folder typed in, else the one the albums
        are in, else the home folder."""
        typed = self.target_edit.text().strip()
        if typed:
            return typed
        if self.tracks and getattr(self.tracks[0], "folder", ""):
            return os.path.dirname(convert.album_home(self.tracks[0].folder, discs=self._discs))
        return os.path.expanduser("~")

    def _choose_target(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, tr("Zielordner wählen"), self.start_folder())
        if folder:
            self.target_edit.setText(os.path.normpath(folder))

    def target(self) -> str:
        """The chosen target folder; empty when the box is off or no folder is given."""
        return self.target_edit.text().strip() if self.target_box.isChecked() else ""

    # ------------------------------------------------------------------ chips
    def add(self, token: str) -> None:
        item = QListWidgetItem(namescheme.label(token))
        item.setData(ROLE, token)
        item.setData(Qt.ItemDataRole.AccessibleTextRole, tr("{1} entfernen", namescheme.label(token)))
        item.setToolTip(tr("{1} entfernen", namescheme.label(token)))
        self.chips.addItem(item)

    def fill(self, tokens: list[str]) -> None:
        self.chips.clear()
        for token in tokens:
            self.add(token)
        self._changed()

    def remove(self, item: QListWidgetItem) -> None:
        self.chips.takeItem(self.chips.row(item))

    def _changed(self, *_args) -> None:
        QTimer.singleShot(0, self.update_preview)             # after a drag has settled

    def tokens(self) -> list[str]:
        return [self.chips.item(i).data(ROLE) for i in range(self.chips.count())]

    def cleanup(self) -> bool:
        return self.cleanup_box.isChecked()

    def cover_file(self) -> bool:
        return self.cover_box.isChecked()

    def rip_files(self) -> bool:
        return self.rip_box.isChecked()

    def new_cue(self) -> bool:
        return self.cue_box.isChecked()

    # ------------------------------------------------------------------ result
    def update_preview(self) -> None:
        self.chips.fit()
        two = self.single_box.isChecked()
        t = self._example(self._shown if two else None)
        named = t is not None and bool(namescheme.segments(t, self.tokens()))
        if named and two:                       # the scheme not shown must name its files too
            other = namescheme.SINGLE if self._shown == namescheme.MULTI else namescheme.MULTI
            if any(k == other for k in self._kind_of.values()):
                o = self._example(other)
                named = bool(namescheme.segments(o, self._lists[other]))
        missing = self.target_box.isChecked() and not self.target()
        self.usable.emit(named and not missing)
        if named and not missing:
            self.preview.setText(_saved_as(namescheme.target_path(t, self.tokens(), self.target(), self._discs)))
        else:
            self.preview.setText(html.escape(tr("Zielordner fehlt.") if named else tr("Noch kein Name.")))

    def save(self) -> None:
        self._lists[self._shown] = self.tokens()
        namescheme.save(self._lists[namescheme.MULTI], namescheme.MULTI)
        namescheme.save(self._lists[namescheme.SINGLE], namescheme.SINGLE)
        namescheme.set_single(self.single_box.isChecked())
        namescheme.set_cleanup(self.cleanup())
        namescheme.set_cover_file(self.cover_file())
        namescheme.set_rip_files(self.rip_files())
        namescheme.set_new_cue(self.new_cue())
        namescheme.set_target(self.target_box.isChecked(), self.target_edit.text())


def _saved_as(path: str) -> str:
    """The whole path, the file name in the accent (PsyAudio's "Saved as")."""
    folder, name = os.path.split(path)
    return (f"{html.escape(folder + os.sep)}<span style=\"color:{theme.ACCENT_INK}\">"
            f"{html.escape(name)}</span>")


class RenameDialog(QDialog):
    """``among``: the whole file list when ``tracks`` is only a part of it."""
    def __init__(self, tracks: list, parent=None, among: list | None = None):
        super().__init__(parent)
        self.setWindowTitle(tr("Umbenennen"))
        self.setMinimumWidth(660)
        lay = QVBoxLayout(self)
        lay.setSpacing(14)
        box, _title, _subtitle = dialog_heading(tr("Umbenennen"), tr("{1} Dateien", len(tracks)))
        lay.addWidget(box)
        self.scheme = SchemeEditor(tracks, among=among)
        lay.addWidget(self.scheme)

        row = QHBoxLayout()
        reset = row_button(QPushButton(tr("Vorgabe")))
        reset.setAutoDefault(False)
        reset.clicked.connect(self.scheme.reset)
        row.addWidget(reset)
        row.addStretch(1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        count = len(tracks)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(
            tr("1 Datei umbenennen") if count == 1 else tr("{1} Dateien umbenennen", count))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("Abbrechen"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.ok = primary(buttons.button(QDialogButtonBox.StandardButton.Ok))
        self.scheme.usable.connect(self.ok.setEnabled)
        row.addWidget(buttons)
        lay.addLayout(row)
        remember(self, "rename")

    def tokens(self) -> list[str]:
        return self.scheme.tokens()

    def schemes(self) -> tuple[list[str], list[str] | None]:
        return self.scheme.schemes()

    def target(self) -> str:
        return self.scheme.target()

    def cleanup(self) -> bool:
        return self.scheme.cleanup()

    def cover_file(self) -> bool:
        return self.scheme.cover_file()

    def rip_files(self) -> bool:
        return self.scheme.rip_files()

    def new_cue(self) -> bool:
        return self.scheme.new_cue()

    def accept(self) -> None:
        self.scheme.save()
        super().accept()
