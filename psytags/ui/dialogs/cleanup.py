"""Bibliothek aufräumen: albums spread over several folders, found from the tags and brought
together in three steps (folder, check, done). Independent of the steps of the main window."""
from __future__ import annotations

import os
import threading

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QProgressBar,
                               QPushButton, QStackedWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from ... import librarycleanup as lc
from ...i18n import tr
from ...survey import audio_files
from ...track import Track
from .. import theme
from ..persist import remember
from .update import start

def field_names() -> dict[str, str]:
    return {"ALBUM": tr("Album"), "ALBUMARTIST": tr("Album-Interpret"), "YEAR": tr("Jahr"),
            "MUSICBRAINZ_ALBUMID": tr("MusicBrainz-Release"), "TRACK": tr("Titelnummern doppelt")}


def scan(folder: str, progress=None, stop: threading.Event | None = None) -> tuple[int, list[lc.Split]]:
    """Reads the tags below ``folder`` (nothing else) and finds the albums lying in several folders."""
    files = audio_files(folder)
    tracks = []
    for i, path in enumerate(files, 1):
        if stop is not None and stop.is_set():
            return 0, []
        try:
            tracks.append(Track(path).load())
        except Exception:                   # noqa: BLE001 - an unreadable file is left out
            pass
        if progress and (i % 25 == 0 or i == len(files)):
            progress(i, len(files))
    found = lc.find(tracks)
    from ...websources.albumauto import group_albums
    return len(group_albums(tracks)), found


def differences_text(split: lc.Split) -> str:
    names = field_names()
    return ", ".join(names.get(name, name) for name in split.differences)


class CleanupDialog(QDialog):
    """``host`` brings the files together (``bring_together``) and loads albums into the list
    (``load_for_tagging``); the main window is the host."""

    STEPS = 3

    def __init__(self, host, folder: str = "", parent=None):
        super().__init__(parent)
        self.host = host
        self.splits: list[lc.Split] = []
        self.albums = 0
        self.result_text = ""
        self._job = None
        self._stop = threading.Event()
        self.setWindowTitle(tr("Bibliothek aufräumen"))
        self.setMinimumSize(760, 560)
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        column.addWidget(self._header())
        self.stack = QStackedWidget()
        self.stack.setObjectName("OptionsPage")
        for build in (self._folder_page, self._check_page, self._done_page):
            page = QWidget()
            page.setObjectName("OptionsPage")
            area = QVBoxLayout(page)
            area.setContentsMargins(30, 24, 30, 24)
            area.setSpacing(12)
            build(area)
            self.stack.addWidget(page)
        column.addWidget(self.stack, 1)
        column.addWidget(self._footer())
        self.folder.setText(folder)
        self._show(0)
        remember(self, "cleanup")

    # ------------------------------------------------------------------ frame
    def _header(self) -> QWidget:
        head = QWidget()
        head.setObjectName("OptionsHeader")
        row = QHBoxLayout(head)
        row.setContentsMargins(30, 18, 30, 14)
        title = QLabel(tr("Bibliothek aufräumen"))
        title.setObjectName("DialogTitle")
        row.addWidget(title)
        row.addStretch(1)
        self.step_label = QLabel()
        self.step_label.setObjectName("DialogSubtitle")
        row.addWidget(self.step_label)
        return head

    def _footer(self) -> QWidget:
        foot = QWidget()
        foot.setObjectName("OptionsFooter")
        row = QHBoxLayout(foot)
        row.setContentsMargins(18, 12, 18, 12)
        row.setSpacing(8)
        self.hint = QLabel()
        self.hint.setObjectName("DialogSubtitle")
        self.hint.setWordWrap(True)
        row.addWidget(self.hint, 1)
        self.back_button = QPushButton(tr("&Zurück").replace("&", ""))
        self.back_button.setAutoDefault(False)
        self.back_button.clicked.connect(self.back)
        row.addWidget(self.back_button)
        self.next_button = QPushButton()
        self.next_button.setObjectName("DialogPrimary")
        self.next_button.setDefault(True)
        self.next_button.clicked.connect(self.next)
        row.addWidget(self.next_button)
        return foot

    @staticmethod
    def _text(area: QVBoxLayout, text: str = "", name: str = "") -> QLabel:
        label = QLabel(text)
        label.setWordWrap(True)
        if name:
            label.setObjectName(name)
        area.addWidget(label)
        return label

    # ------------------------------------------------------------------ pages
    def _folder_page(self, area: QVBoxLayout) -> None:
        self._text(area, tr("PsyTags liest nur die Tags, ohne Internet, und sucht Alben, deren Titel in mehreren "
                            "Ordnern liegen, etwa unter „Band“, „Band feat. Gast“ und „Band with Gast“."))
        label = QLabel(tr("Bibliotheksordner"))
        label.setObjectName("FieldLabel")
        area.addWidget(label)
        row = QHBoxLayout()
        self.folder = QLineEdit()
        self.folder.setAccessibleName(tr("Bibliotheksordner"))
        self.folder.textChanged.connect(lambda _t: self._update_buttons())
        label.setBuddy(self.folder)
        row.addWidget(self.folder, 1)
        choose = QPushButton(tr("Auswählen…"))
        choose.setAutoDefault(False)
        choose.clicked.connect(self.choose_folder)
        row.addWidget(choose)
        area.addLayout(row)
        self.similar_box = QCheckBox(tr("Auch Alben mit leicht abweichenden Tags zeigen"))
        self.similar_box.setChecked(True)
        area.addWidget(self.similar_box)
        area.addSpacing(8)
        self.bar = QProgressBar()
        self.bar.hide()
        area.addWidget(self.bar)
        self.scan_state = self._text(area, "", "DialogSubtitle")
        area.addStretch(1)

    def _check_page(self, area: QVBoxLayout) -> None:
        self.summary = self._text(area, "", "DialogSubtitle")
        self.same_title = self._text(area, tr("Tags gleich, nur verteilt"), "SectionTitle")
        self.same_tree = self._tree(tr("Tags gleich, nur verteilt"))
        self.same_tree.itemChanged.connect(lambda *_: self._update_buttons())
        area.addWidget(self.same_tree, 3)
        self.similar_title = self._text(area, tr("Ähnlich, Tags weichen ab"), "SectionTitle")
        self.similar_note = self._text(area, tr("Erst prüfen: „In die Liste laden“ legt die Teile dort als ein "
                                                "Album zusammen. Dann wie gewohnt „Tags“ und „Rename“."),
                                       "DialogSubtitle")
        self.similar_tree = self._tree(tr("Ähnlich, Tags weichen ab"))
        self.similar_tree.itemChanged.connect(lambda *_: self._update_buttons())
        area.addWidget(self.similar_tree, 2)
        row = QHBoxLayout()
        row.addStretch(1)
        self.load_button = QPushButton()
        self.load_button.setAutoDefault(False)
        self.load_button.clicked.connect(self.load_similar)
        row.addWidget(self.load_button)
        area.addLayout(row)

    def _done_page(self, area: QVBoxLayout) -> None:
        self.done_title = self._text(area, "", "DialogTitle")
        self.done_text = self._text(area)
        self.done_note = self._text(area, "", "SetupWarning")
        area.addStretch(1)

    def _tree(self, name: str) -> QTreeWidget:
        tree = QTreeWidget()
        tree.setAccessibleName(name)
        tree.setObjectName("DialogList")
        tree.setHeaderHidden(True)
        tree.setColumnCount(1)
        tree.setUniformRowHeights(True)
        return tree

    # ------------------------------------------------------------------ steps
    def _show(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        self.step_label.setText(tr("Schritt {1} von {2}", index + 1, self.STEPS))
        self.back_button.setVisible(index == 1)           # after moving, the old results are gone
        self.hint.setText(tr("Ziel ist der Ordner mit den meisten Titeln. Leere Ordner gehen in den Papierkorb.")
                          if index == 1 else "")
        self._update_buttons()

    def _update_buttons(self) -> None:
        index = self.stack.currentIndex()
        if index == 0:
            self.next_button.setText(tr("Suchen"))
            self.next_button.setEnabled(self._job is None and os.path.isdir(self.folder.text().strip()))
        elif index == 1:
            n = len(self.checked(self.same_tree))
            self.next_button.setText(tr("{1} Alben zusammenführen", n) if n else tr("Schließen"))
            self.next_button.setEnabled(True)
            k = len(self.checked(self.similar_tree))
            self.load_button.setText(tr("{1} Alben in die Liste laden", k) if k else tr("In die Liste laden"))
            self.load_button.setEnabled(k > 0)
        else:
            self.next_button.setText(tr("Schließen"))

    def next(self) -> None:
        index = self.stack.currentIndex()
        if index == 0:
            self.start_scan()
        elif index == 1:
            chosen = self.checked(self.same_tree)
            if chosen:
                self.bring_together(chosen)
            else:
                self.accept()
        else:
            self.accept()

    def back(self) -> None:
        self._show(0 if self.stack.currentIndex() == 1 else 1 if self.splits else 0)

    def choose_folder(self) -> None:
        d = QFileDialog.getExistingDirectory(self, tr("Bibliotheksordner"), self.folder.text() or os.path.expanduser("~"))
        if d:
            self.folder.setText(os.path.normpath(d))

    # ------------------------------------------------------------------ scan
    def start_scan(self) -> None:
        self.bar.setRange(0, 0)
        self.bar.show()
        self.scan_state.setText(tr("Tags werden gelesen …"))
        self._stop.clear()
        folder = self.folder.text().strip()
        self._job = start(lambda p: scan(folder, p, self._stop), self._scanned, self._progress)
        self._update_buttons()

    def _progress(self, i: int, n: int) -> None:
        self.bar.setRange(0, n)
        self.bar.setValue(i)
        self.scan_state.setText(tr("Tags werden gelesen … {1} von {2}", i, n))

    def _scanned(self, result, error) -> None:
        self._job = None
        self.bar.hide()
        if error is not None:
            self.scan_state.setText(tr("Der Ordner ließ sich nicht lesen: {1}", error))
            self._update_buttons()
            return
        if self._stop.is_set():
            return
        self.scan_state.setText("")
        self.albums, splits = result
        if not self.similar_box.isChecked():
            splits = [s for s in splits if s.same]
        self.show_results(splits)

    def show_results(self, splits: list[lc.Split]) -> None:
        self.splits = splits
        same = [s for s in splits if s.same]
        similar = [s for s in splits if not s.same]
        if splits:
            self.summary.setText(tr("{1} Alben geprüft · {2} liegen verteilt", self.albums, len(splits)))
        else:
            self.summary.setText(tr("{1} Alben geprüft · keines liegt verteilt. Alles in Ordnung.", self.albums))
        self._fill(self.same_tree, same, checked=True)
        self._fill(self.similar_tree, similar, checked=False)
        for widget in (self.same_title, self.same_tree):
            widget.setVisible(bool(same))
        for widget in (self.similar_title, self.similar_note, self.similar_tree, self.load_button):
            widget.setVisible(bool(similar))
        self._show(1)

    def _fill(self, tree: QTreeWidget, splits: list[lc.Split], checked: bool) -> None:
        tree.blockSignals(True)
        tree.clear()
        for split in splits:
            clash = lc.clashes(split) if split.same else []
            item = QTreeWidgetItem([tr("{1}  ·  {2} Titel in {3} Ordnern", split.title, len(split.tracks),
                                       len(split.parts))])
            item.setData(0, Qt.ItemDataRole.UserRole, split)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(0, Qt.CheckState.Checked if checked and not clash else Qt.CheckState.Unchecked)
            for part in split.parts:
                line = tr("{1}  ·  {2} Titel", self.shown(part.folder), len(part.tracks))
                values = lc.part_values(part, split.differences)
                self._detail(item, f"{line}  ·  {values}" if values else line)
            if clash:
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEnabled)
                self._detail(item, tr("Wartet: im Zielordner gibt es schon {1}", os.path.basename(clash[0])), theme.WARNING)
            elif split.same:
                self._detail(item, tr("Ziel: {1}", self.shown(split.target)), theme.ACCENT_INK)
            else:
                self._detail(item, tr("Abweichend: {1}", differences_text(split)), theme.WARNING)
            tree.addTopLevelItem(item)
        if tree.topLevelItemCount():
            tree.topLevelItem(0).setExpanded(True)
        tree.blockSignals(False)

    @staticmethod
    def _detail(parent: QTreeWidgetItem, text: str, color: str | None = None) -> None:
        """A line under an album: quieter than the album itself, a target or a warning in its color."""
        child = QTreeWidgetItem(parent, [text])
        child.setForeground(0, QColor(color or theme.SECONDARY))
        child.setFlags(child.flags() & ~Qt.ItemFlag.ItemIsSelectable)

    def shown(self, folder: str) -> str:
        """A folder as the list shows it: below the library folder, without the library itself."""
        library = os.path.normpath(self.folder.text().strip())
        try:
            rel = os.path.relpath(folder, library) if library else folder
        except ValueError:                  # another drive
            return folder
        return folder if rel.startswith("..") or os.path.isabs(rel) else rel

    @staticmethod
    def checked(tree: QTreeWidget) -> list[lc.Split]:
        out = []
        for i in range(tree.topLevelItemCount()):
            item = tree.topLevelItem(i)
            if item.checkState(0) == Qt.CheckState.Checked and item.flags() & Qt.ItemFlag.ItemIsEnabled:
                out.append(item.data(0, Qt.ItemDataRole.UserRole))
        return out

    # ------------------------------------------------------------------ actions
    def bring_together(self, splits: list[lc.Split]) -> None:
        moved, removed, errors = self.host.bring_together(splits, self.folder.text().strip())
        waiting = sum(1 for s in self.splits if not s.same)
        self.done_title.setText(tr("{1} Alben zusammengeführt", len(splits)))
        lines = [tr("{1} Dateien verschoben, {2} leere Ordner entfernt.", moved, removed),
                 tr("Die Alben stehen jetzt markiert im Hauptfenster: dort prüfen. Strg+Z nimmt das Verschieben zurück.")]
        if errors:
            lines.append(tr("Nicht verschoben:") + "\n" + "\n".join(errors[:20]))
        self.done_text.setText("\n".join(lines))
        self.done_note.setText(tr("{1} ähnliche Alben warten noch: in die Liste laden und dort taggen.", waiting))
        self.done_note.setVisible(waiting > 0)
        self._show(2)

    def load_similar(self) -> None:
        chosen = self.checked(self.similar_tree)
        if not chosen:
            return
        self.host.load_for_tagging(chosen)
        tree = self.similar_tree
        tree.blockSignals(True)
        for i in range(tree.topLevelItemCount()):
            item = tree.topLevelItem(i)
            if any(item.data(0, Qt.ItemDataRole.UserRole) is s for s in chosen):
                item.setCheckState(0, Qt.CheckState.Unchecked)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEnabled)
                item.setText(0, tr("{1}  ·  in der Liste", item.data(0, Qt.ItemDataRole.UserRole).title))
        tree.blockSignals(False)
        self._update_buttons()

    def done(self, result: int) -> None:
        self._stop.set()
        super().done(result)
