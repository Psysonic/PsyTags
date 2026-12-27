"""Paste the track list of an album that no tag source knows."""
from __future__ import annotations

from collections import Counter

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QDialog, QGridLayout, QHeaderView, QLabel, QLineEdit, QPlainTextEdit, QSplitter,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from ... import tracklist
from ...i18n import tr
from ...websources.base import Album
from ..controls import dialog_heading
from ..persist import remember
from .tagsources import _as_list, _buttons, _roomy


def _common(tracks: list, *names: str) -> str:
    """What most of the files say, so that one wrong tag does not end up in all of them."""
    for name in names:
        values = Counter(v[0].strip() for t in tracks if (v := t.field(name)) and v[0].strip())
        if values:
            return values.most_common(1)[0][0]
    return ""


class PasteListDialog(QDialog):
    """The copied text on the left, what PsyTags reads from it on the right."""

    def __init__(self, tracks: list, parent=None):
        super().__init__(parent)
        self.n_files = len(tracks)
        self.lines: list[tracklist.Line] = []
        self.setWindowTitle(tr("Titelliste einfügen"))
        self.resize(900, 600)
        lay = QVBoxLayout(self)
        _roomy(lay)
        lay.addWidget(dialog_heading(tr("Titelliste einfügen"), tr(
            "Markieren Sie auf der Webseite alles vom Titel des Albums oder Songs bis zur Zeile „released …“ "
            "und fügen Sie es hier ein. Die Titelliste allein geht auch. PsyTags ruft die Seite nicht selbst ab. "
            "Geschrieben wird erst nach dem nächsten Fenster."))[0])
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        self.album_edit = self._field(grid, 0, tr("Album"), _common(tracks, "ALBUM"))
        self.artist_edit = self._field(grid, 1, tr("Album-Interpret"), _common(tracks, "ALBUMARTIST", "ARTIST"))
        self.date_edit = self._field(grid, 2, tr("Jahr"), _common(tracks, "YEAR"))
        self.label_edit = self._field(grid, 3, tr("Label/Verlag"), _common(tracks, "PUBLISHER"))
        for column, stretch in enumerate((3, 3, 1, 2)):
            grid.setColumnStretch(column, stretch)
        self._from_tags = {e: e.text() for e in (self.album_edit, self.artist_edit, self.date_edit)}
        lay.addLayout(grid)
        split = QSplitter()
        split.setHandleWidth(14)
        self.text = QPlainTextEdit()
        self.text.setAccessibleName(tr("Kopierte Titelliste"))
        self.text.setPlaceholderText("1. Low Latency 06:36\n2. Varanasi Streets 06:27")
        split.addWidget(self.text)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(8)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([tr("Track"), tr("Interpret"), tr("Titel"), tr("Länge")])
        self.tree.setRootIsDecorated(False)
        self.tree.setSelectionMode(QTreeWidget.SelectionMode.NoSelection)
        self.tree.setAccessibleName(tr("Erkannte Titel"))
        _as_list(self.tree)
        header = self.tree.header()
        header.setStretchLastSection(False)
        for column, mode in enumerate((QHeaderView.ResizeMode.ResizeToContents, QHeaderView.ResizeMode.ResizeToContents,
                                       QHeaderView.ResizeMode.Stretch, QHeaderView.ResizeMode.ResizeToContents)):
            header.setSectionResizeMode(column, mode)
        rl.addWidget(self.tree, 1)
        self.split_box = QCheckBox(tr("Zeilen lauten „Interpret - Titel“"))
        rl.addWidget(self.split_box)
        self.count = QLabel()
        self.count.setObjectName("DialogSubtitle")
        rl.addWidget(self.count)
        split.addWidget(right)
        split.setSizes([400, 460])
        lay.addWidget(split, 1)
        box = _buttons(self)
        self.ok = next(b for b in box.buttons() if b.objectName() == "DialogPrimary")
        lay.addWidget(box)
        self.text.textChanged.connect(self._read)
        self.split_box.toggled.connect(self._show)
        self._read()
        self.text.setFocus()
        remember(self, "paste_list")

    @staticmethod
    def _field(grid: QGridLayout, column: int, name: str, value: str) -> QLineEdit:
        edit = QLineEdit(value)
        label = QLabel(name)
        label.setObjectName("FieldLabel")
        label.setBuddy(edit)
        grid.addWidget(label, 0, column)
        grid.addWidget(edit, 1, column)
        return edit

    def _read(self) -> None:
        """The text changed: read it anew and guess whether the lines name artists."""
        page = tracklist.read(self.text.toPlainText())
        self.lines = page.lines
        # A single often is no album in the tags; then it is named after its song
        album = page.album or (page.single if not self._from_tags[self.album_edit] else "")
        for edit, value in ((self.album_edit, album), (self.artist_edit, page.artist), (self.date_edit, page.date)):
            if not edit.isModified():               # what the user typed stays
                edit.setText(value or self._from_tags[edit])
        self.split_box.blockSignals(True)
        self.split_box.setChecked(tracklist.names_artists(self.lines))
        self.split_box.blockSignals(False)
        self._show()

    def tracks_read(self) -> list[tracklist.Line]:
        return tracklist.split_artists(self.lines) if self.split_box.isChecked() else self.lines

    def _show(self) -> None:
        self.tree.clear()
        lines = self.tracks_read()
        for i, line in enumerate(lines, 1):
            item = QTreeWidgetItem([str(line.number or i), line.artist, line.title, line.length])
            item.setTextAlignment(3, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.tree.addTopLevelItem(item)
        self.count.setText(tr("{1} Titel erkannt, {2} Dateien markiert", len(lines), self.n_files))
        self.ok.setEnabled(bool(lines))

    def album(self) -> Album:
        return tracklist.to_album(self.tracks_read(), self.album_edit.text(), self.artist_edit.text(),
                                  self.date_edit.text(), self.label_edit.text())
