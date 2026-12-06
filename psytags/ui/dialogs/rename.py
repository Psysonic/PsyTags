"""Rename: the naming scheme is put together from chips, nothing has to be typed."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout,
                               QLabel, QLineEdit, QListView, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout,
                               QWidget)

from ... import convert, namescheme
from ...i18n import tr
from .. import theme
from ..controls import dialog_heading, primary, row_button
from ..persist import remember

ROLE = Qt.ItemDataRole.UserRole


class SchemeEditor(QWidget):
    """The chips of the naming scheme with a preview on the first of ``tracks``."""
    usable = Signal(bool)

    def __init__(self, tracks: list, parent=None):
        super().__init__(parent)
        self.tracks = tracks
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        lay.addWidget(QLabel(tr("Zum Anfügen anklicken:")))
        lay.addLayout(self._palette(list(namescheme.DATA)))
        lay.addLayout(self._palette(list(namescheme.SEPARATORS) + [namescheme.FOLDER]))

        lay.addWidget(QLabel(tr("So wird benannt (anklicken entfernt, ziehen sortiert):")))
        self.chips = QListWidget()
        self.chips.setObjectName("SchemeChips")
        self.chips.setFlow(QListView.Flow.LeftToRight)
        self.chips.setWrapping(True)
        self.chips.setResizeMode(QListView.ResizeMode.Adjust)
        self.chips.setSpacing(2)
        self.chips.setFixedHeight(92)
        self.chips.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.chips.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.chips.itemClicked.connect(self.remove)
        model = self.chips.model()
        model.rowsInserted.connect(self._changed)
        model.rowsRemoved.connect(self._changed)
        model.rowsMoved.connect(self._changed)
        lay.addWidget(self.chips)

        self.preview = QLabel()
        self.preview.setWordWrap(True)
        self.preview.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.preview.setMinimumHeight(self.fontMetrics().height() * 3)
        lay.addWidget(self.preview)

        self.cleanup_box = QCheckBox(tr("Alte Ordner und Reste wie Bilder in den Papierkorb verschieben"))
        self.cleanup_box.setChecked(namescheme.cleanup_enabled())
        lay.addWidget(self.cleanup_box)
        lay.addWidget(self._target_part())
        self.fill(namescheme.load())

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
        rows.setContentsMargins(26, 0, 0, 0)            # under the text of the box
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

    def _target_toggled(self, on: bool) -> None:
        self.target_row.setVisible(on)
        if on:
            self.target_edit.setFocus()
        self._changed()

    def _choose_target(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, tr("Zielordner wählen"), self.target_edit.text().strip())
        if folder:
            self.target_edit.setText(os.path.normpath(folder))

    def target(self) -> str:
        """The chosen target folder; empty when the box is off or no folder is given."""
        return self.target_edit.text().strip() if self.target_box.isChecked() else ""

    def _palette(self, tokens: list[str]) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(6)
        for token in tokens:
            b = QPushButton(namescheme.label(token))
            b.setObjectName("ChipButton")
            b.setAutoDefault(False)
            b.clicked.connect(lambda _=False, t=token: self.add(t))
            row.addWidget(b)
        row.addStretch(1)
        return row

    def add(self, token: str) -> None:
        item = QListWidgetItem(namescheme.label(token))
        item.setData(ROLE, token)
        if token == namescheme.FOLDER:
            item.setForeground(QColor(theme.ACCENT_INK))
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

    def update_preview(self) -> None:
        t = self.tracks[0] if self.tracks else None
        target = namescheme.target_path(t, self.tokens(), self.target()) if t is not None else ""
        named = t is not None and bool(namescheme.segments(t, self.tokens()))
        missing = self.target_box.isChecked() and not self.target()
        self.usable.emit(named and not missing)
        if named and not missing:
            self.preview.setText(f"{t.filename}\n→ {convert.display_path(target, t)}")
        else:
            self.preview.setText(tr("Zielordner fehlt.") if named else tr("Noch kein Name."))

    def save(self) -> None:
        namescheme.save(self.tokens())
        namescheme.set_cleanup(self.cleanup())
        namescheme.set_target(self.target_box.isChecked(), self.target_edit.text())


class RenameDialog(QDialog):
    def __init__(self, tracks: list, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Umbenennen"))
        self.setMinimumWidth(660)
        lay = QVBoxLayout(self)
        lay.setSpacing(10)
        box, _title, _subtitle = dialog_heading(tr("Umbenennen"), tr("{1} Dateien", len(tracks)))
        lay.addWidget(box)
        self.scheme = SchemeEditor(tracks)
        lay.addWidget(self.scheme)

        row = QHBoxLayout()
        reset = row_button(QPushButton(tr("Vorgabe")))
        reset.setAutoDefault(False)
        reset.clicked.connect(lambda: self.scheme.fill(namescheme.DEFAULT))
        row.addWidget(reset)
        row.addStretch(1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr("Umbenennen"))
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

    def target(self) -> str:
        return self.scheme.target()

    def cleanup(self) -> bool:
        return self.scheme.cleanup()

    def accept(self) -> None:
        self.scheme.save()
        super().accept()
