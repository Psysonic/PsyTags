"""Tag source dialogs: search, result list, adjust tag information."""
from __future__ import annotations

from PySide6.QtCore import QItemSelectionModel, QObject, QRunnable, QThreadPool, QTimer, QUrl, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QDesktopServices, QImage, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog,
                               QDialogButtonBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QPushButton, QSplitter, QStyledItemDelegate,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from .. import theme

from ... import config
from ...i18n import tr
from ...websources import albumauto
from ...websources.albummatch import seconds as _seconds
from ..controls import announce, dialog_heading
from ..persist import remember


class _Sig(QObject):
    done = Signal(object)


class _Job(QRunnable):
    def __init__(self, fn):
        super().__init__()
        self.fn, self.sig = fn, _Sig()

    def run(self):
        try:
            result = self.fn()
        except Exception:
            result = None
        try:
            self.sig.done.emit(result)
        except RuntimeError:                # PsyTags was closed meanwhile, nobody waits for it
            pass


def run_async(fn, cb):
    job = _Job(fn)
    job.sig.done.connect(cb)
    QThreadPool.globalInstance().start(job)
    return job


def _buttons(dlg, back=False, ok_text=None):
    """[< Back] [Next >] [Cancel]: Back sits directly left of Next/Save. Both get the
    accept role only for their place in the layout (the first accept button comes
    first); each is wired to its own result instead of the box's accepted().
    The box needs the dialog as parent right away: setDefault() only registers Next as
    the dialog's default button then; otherwise Qt picks e.g. "Vorschau" on show."""
    bb = QDialogButtonBox(dlg)
    if back:
        b = bb.addButton(tr("&Zurück").replace("&", ""), QDialogButtonBox.ButtonRole.AcceptRole)
        b.setAutoDefault(False)
        b.clicked.connect(lambda: dlg.done(2))
    ok = QPushButton((ok_text or tr("&Weiter")).replace("&", ""))
    ok.setObjectName("DialogPrimary")             # before the box lays it out: the style is cached then
    bb.addButton(ok, QDialogButtonBox.ButtonRole.AcceptRole)
    ok.setDefault(True)
    ok.clicked.connect(dlg.accept)
    bb.addButton(tr("Abbrechen"), QDialogButtonBox.ButtonRole.RejectRole)
    bb.rejected.connect(dlg.reject)
    return bb


def _source_name(source) -> str:
    return source.name.replace("&", "").replace("#", " - ")


def _roomy(layout: QVBoxLayout) -> None:
    layout.setContentsMargins(22, 20, 22, 18)
    layout.setSpacing(14)


_heading = dialog_heading


def _as_list(view) -> None:
    """Lists in these dialogs look like the file list: calm rows, no stripes."""
    view.setObjectName("DialogList")
    view.setAlternatingRowColors(False)


class SearchDialog(QDialog):
    def __init__(self, source, values: list[str], parent=None):
        super().__init__(parent)
        self.source = source
        self.setWindowTitle(_source_name(source))
        self.setMinimumWidth(480)
        lay = QVBoxLayout(self)
        _roomy(lay)
        lay.addWidget(_heading(_source_name(source), tr("Welches Album soll gesucht werden?"))[0])
        self.inputs: list[QComboBox] = []
        s = config.settings()
        for name, value in zip(source.search_fields, values):
            c = QComboBox()
            c.setEditable(True)
            c.addItems(config.string_list(s, f"tagsources/history/{name}"))
            c.setEditText(value)
            field = QVBoxLayout()
            field.setSpacing(4)
            label = QLabel(tr(name))
            label.setObjectName("FieldLabel")
            field.addWidget(label)
            field.addWidget(c)
            lay.addLayout(field)
            self.inputs.append(c)
        self.address: QLineEdit | None = None
        address = getattr(source, "address_field", "")
        if address:                                 # or straight to one release by its page
            self.address = QLineEdit()
            self.address.setPlaceholderText(getattr(source, "address_example", "https://www.discogs.com/release/…"))
            self.address.setClearButtonEnabled(True)
            self.address.setToolTip(tr(getattr(source, "address_tip", "") or
                                       "Release- oder Master-Seite einfügen, dann lädt PsyTags genau diese Ausgabe."))
            either = QLabel(tr("oder"))
            either.setObjectName("FieldLabel")
            either.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lay.addWidget(either)
            field = QVBoxLayout()
            field.setSpacing(4)
            label = QLabel(tr(address))
            label.setObjectName("FieldLabel")
            label.setBuddy(self.address)
            field.addWidget(label)
            field.addWidget(self.address)
            lay.addLayout(field)
        lay.addWidget(_buttons(self, ok_text=tr("&Suchen")))
        remember(self, "ts_search")

    def values(self) -> list[str]:
        s = config.settings()
        out = []
        for name, c in zip(self.source.search_fields, self.inputs):
            v = c.currentText()
            hist = [x for x in config.string_list(s, f"tagsources/history/{name}") if x != v]
            s.setValue(f"tagsources/history/{name}", [v] + hist[:19])
            out.append(v)
        if self.address is not None and self.address.text().strip():
            out.append(self.address.text().strip())
        return out


# the result columns of the sources, as the list heads them
_COLUMN_TEXT = {"Score": "Wertung", "Type": "Art", "Artist": "Interpret", "Album": "Album", "Tracks": "Tracks",
                "Year": "Jahr", "Country": "Land", "Format": "Format", "Publisher": "Label", "CatNo": "Katalognr."}


def column_text(key: str) -> str:
    """The heading of a result column in the language of the app; an unknown key stays as it is."""
    return tr(_COLUMN_TEXT[key]) if key in _COLUMN_TEXT else key


class ResultsDialog(QDialog):
    """List of index results (one row per release)."""

    def __init__(self, source, rows: list[dict[str, str]], parent=None):
        super().__init__(parent)
        self.rows = rows
        self.setWindowTitle(f"{tr('Suchergebnisse')} - {_source_name(source)}")
        self.resize(1040, 560)
        cols = [c for c in source.index_columns if not c.startswith("_")]
        self.cols = cols
        self._hits = tr("{1} Treffer", len(rows))
        self._lead = _source_name(source)
        self._note = ""
        lay = QVBoxLayout(self)
        _roomy(lay)
        box, self.title_label, self.subtitle_label = _heading(tr("Suchergebnisse"))
        lay.addWidget(box)
        self._show_subtitle()
        split = QSplitter()
        split.setHandleWidth(14)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([column_text(c) for c in cols])
        self.tree.setRootIsDecorated(False)
        self.tree.setUniformRowHeights(True)
        _as_list(self.tree)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        for i, r in enumerate(rows):
            it = QTreeWidgetItem([r.get(c, "") for c in cols])
            it.setData(0, Qt.ItemDataRole.UserRole, i)
            self.tree.addTopLevelItem(it)
        for i in range(len(cols)):
            self.tree.resizeColumnToContents(i)
            self.tree.setColumnWidth(i, min(self.tree.columnWidth(i), 260))
        self.tree.itemDoubleClicked.connect(lambda *_: self.accept())
        self.tree.currentItemChanged.connect(self._current)
        split.addWidget(self.tree)
        side = QWidget()
        sl = QVBoxLayout(side)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(10)
        self.cover = QLabel()
        self.cover.setObjectName("CoverBox")
        self.cover.setFixedSize(220, 220)
        self.cover.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sl.addWidget(self.cover)
        self.preview_btn = QPushButton(tr("&Vorschau").replace("&", ""))
        self.preview_btn.clicked.connect(self._preview)
        sl.addWidget(self.preview_btn)
        sl.addStretch(1)
        split.addWidget(side)
        split.setStretchFactor(0, 1)
        lay.addWidget(split, 1)
        lay.addWidget(_buttons(self, back=True))
        self._jobs = []
        remember(self, "ts_results/" + source.name.replace("/", "_"))
        # Only now: the search order (best edition on top) must survive the filling and a remembered sorting.
        # A click on a heading sorts here and not inside Qt, where macOS can crash (see a11y.paused).
        header = self.tree.header()
        header.setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
        header.setSectionsClickable(True)
        header.setSortIndicatorShown(True)
        header.sortIndicatorChanged.connect(self._sort)
        if rows:
            self.tree.setCurrentItem(self.tree.topLevelItem(0))

    def _sort(self, column: int, order: Qt.SortOrder) -> None:
        if column < 0:
            return
        from ..a11y import paused
        with paused():
            self.tree.sortItems(column, order)

    def _show_subtitle(self) -> None:
        self.subtitle_label.setText(" · ".join(p for p in (self._lead, self._hits, self._note) if p))

    def set_heading(self, title: str, lead: str) -> None:
        self.setWindowTitle(title)
        self.title_label.setText(title)
        self._lead = lead
        self._show_subtitle()

    def add_note(self, note: str) -> None:
        self._note = note
        self._show_subtitle()

    def selected(self) -> dict[str, str] | None:
        it = self.tree.currentItem()
        return self.rows[it.data(0, Qt.ItemDataRole.UserRole)] if it else None

    def _preview(self):
        r = self.selected()
        if r and r.get("_preview"):
            QDesktopServices.openUrl(QUrl(r["_preview"]))

    def _current(self, *_):
        r = self.selected()
        self.preview_btn.setEnabled(bool(r and r.get("_preview")))
        self.cover.clear()
        url = (r or {}).get("_coverurl", "")
        if not url:
            return
        from ...websources.http import fetch_bytes

        def done(data, want=url):
            cur = self.selected()
            if data and cur and cur.get("_coverurl") == want:
                img = QImage.fromData(data)
                if not img.isNull():
                    self.cover.setPixmap(QPixmap.fromImage(img).scaled(
                        218, 218, Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation))
        browser = bool((r or {}).get("_browser"))
        self._jobs.append(run_async(lambda: fetch_bytes(url, browser=browser), done))


class AdjustDialog(QDialog):
    """Adjust a tag source result: choose fields, align tracks with files."""

    def __init__(self, album, tracks, cover: bytes | None = None, parent=None, whole=None):
        super().__init__(parent)
        self.album = album
        self.slim = album                  # without the DVD; ``whole`` is the release with it
        self.whole = whole
        self.cover = cover
        # Fewer files than tracks: empty slots ("(ohne Datei)") fill the rest. They
        # can be moved like files, e.g. to the top when the first song is missing.
        # Files are placed by their lengths when all of them fit, else by their titles;
        # what has no track stands behind the last one, under a heading of its own.
        self.files = albumauto.initial_align(list(tracks), album)
        # Tags that name a larger edition ("4/18"): a hint when the chosen release is another one
        self.tag_total = albumauto.tag_total(list(tracks))
        self.setWindowTitle(tr("Zuordnung prüfen"))
        self.resize(1180, 660)
        lay = QVBoxLayout(self)
        _roomy(lay)
        about = " · ".join(v for v in (album.value("ALBUM", 0), album.value("ALBUMARTIST", 0),
                                       album.value("YEAR", 0)[:4]) if v)
        lay.addWidget(_heading(tr("Zuordnung prüfen"), about)[0])
        split = QSplitter()
        split.setHandleWidth(14)
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(8)
        fields_label = QLabel(tr("Felder:"))
        fields_label.setObjectName("FieldLabel")
        ll.addWidget(fields_label)
        self.fields = QListWidget()
        _as_list(self.fields)
        s = config.settings()
        disabled = set(config.string_list(s, "tagsources/disabled_fields"))
        for name in album.fields:
            shown = tr("(je Track verschieden)") if name in album.per_track else album.value(name, 0)
            it = QListWidgetItem(f"{name}: {shown}")
            it.setData(Qt.ItemDataRole.UserRole, name)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Unchecked if name in disabled else Qt.CheckState.Checked)
            self.fields.addItem(it)
        ll.addWidget(self.fields, 1)
        self.cover_box = QCheckBox(tr("Cover"))
        self.cover_lbl = QLabel()
        self.cover_lbl.setObjectName("CoverBox")
        self.cover_lbl.setFixedSize(160, 160)
        self.cover_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if cover:
            img = QImage.fromData(cover)
            if not img.isNull():
                self.cover_lbl.setPixmap(QPixmap.fromImage(img).scaled(
                    158, 158, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        self.cover_box.setChecked(bool(cover))      # always on; unchecking applies to this import only
        self.cover_box.setEnabled(bool(cover))
        ll.addWidget(self.cover_box)
        ll.addWidget(self.cover_lbl)
        split.addWidget(left)

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(8)
        explain = QLabel(tr("Links die Tracks der Quelle, rechts Ihre Dateien. Dateien per "
                            "Drag & Drop oder Alt+↑/↓ in die passende Zeile schieben:"))
        explain.setObjectName("DialogSubtitle")
        explain.setWordWrap(True)
        rl.addWidget(explain)
        pair = QSplitter()
        pair.setHandleWidth(14)
        self.source_table = _TrackTable([tr("Track"), tr("Titel (Quelle)"), tr("Länge")], 1)
        self.source_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table = _TrackTable([tr("Länge"), tr("Datei")], 1)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.table.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.table.dropped.connect(self._place)
        pair.addWidget(self.source_table)
        pair.addWidget(self.table)
        pair.setSizes([500, 500])
        # Same row, same scroll position on both sides.
        for a, b in ((self.source_table, self.table), (self.table, self.source_table)):
            a.verticalScrollBar().valueChanged.connect(b.verticalScrollBar().setValue)
            a.currentItemChanged.connect(lambda cur, _p, a=a, b=b: self._sync_current(a, b, cur))
        rl.addWidget(pair, 1)
        row = QHBoxLayout()
        for text, d, key in ((tr("Nach &oben"), -1, "Alt+Up"), (tr("Nach &unten"), 1, "Alt+Down")):
            b = QPushButton(text.replace("&", ""))
            b.clicked.connect(lambda _=False, d=d: self._move(d))
            row.addWidget(b)
            QShortcut(QKeySequence(key), self, lambda d=d: self._move(d))
        # Files whose names do not fit their sound: the playing time places them instead.
        for text, tip, by_length in (
                (tr("Nach Länge zuordnen"), tr("Ordnet die Dateien nach ihrer Spieldauer den Tracks zu"), True),
                (tr("Nach Titel zuordnen"), tr("Ordnet die Dateien wieder nach ihren Titeln zu"), False)):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False, v=by_length: self._realign(v))
            row.addWidget(b)
        # A release with a DVD whose files may be on the list: its tracks can be shown
        self.dvd_box = QCheckBox(tr("DVD-Spuren anzeigen"))
        self.dvd_box.setToolTip(tr("Zeigt auch die Tracks der DVD, damit Sie übrige Dateien zuordnen können"))
        n_files = sum(1 for t in self.files if t is not None)
        offered = whole is not None and whole is not album and album.tracks < n_files
        self.dvd_box.setVisible(offered)
        if offered and albumauto.with_video_tracks(whole, list(tracks)) is not None:
            self.dvd_box.setChecked(True)          # files fit tracks of the DVD
            self._show_dvd(True)
        self.dvd_box.toggled.connect(self._show_dvd)
        row.addWidget(self.dvd_box)
        row.addStretch(1)
        self.hint = QLabel()
        self.hint.setStyleSheet(f"color: {theme.WARNING_TEXT};")
        row.addWidget(self.hint)
        rl.addLayout(row)
        self.result = QLabel()                     # what the last click on one of the two did
        rl.addWidget(self.result)
        split.addWidget(right)
        split.setStretchFactor(1, 3)
        split.setSizes([300, 860])
        lay.addWidget(split, 1)
        lay.addWidget(_buttons(self, back=True, ok_text=tr("&Speichern")))
        self._fill()
        remember(self, "ts_adjust")
        for table in (self.source_table, self.table):
            table.set_modes()

    def _fill(self, selected=()):
        warn = QBrush(QColor(theme.WARNING_BACKGROUND))
        scrolled = self.table.verticalScrollBar().value()
        self.source_table.clear()
        self.table.clear()
        self.result.clear()                        # files moved since: no longer true
        n_src = self._track_count()
        self.files = self.files[:n_src] + [t for t in self.files[n_src:] if t is not None]
        mismatches = 0
        for i in range(max(n_src, len(self.files))):
            if i == n_src:
                self._add_aside_heading()
            src_len = _seconds(self.album.lengths[i]) if i < len(self.album.lengths) else None
            if i < n_src:
                self.source_table.addTopLevelItem(QTreeWidgetItem([
                    self.album.value("TRACK", i) or str(i + 1), self.album.value("TITLE", i),
                    _fmt_len(self.album.lengths[i]) if i < len(self.album.lengths) else ""]))
            else:                                  # more files than tracks: empty source row
                self.source_table.addTopLevelItem(QTreeWidgetItem(["", "", ""]))
            if i < len(self.files):
                t = self.files[i]
                file_len = t.data.info.length if t is not None else 0
                it = QTreeWidgetItem([_fmt_secs(file_len) if file_len else "",
                                      t.filename if t is not None else tr("(ohne Datei)")])
                if t is None:
                    it.setForeground(1, QBrush(self.palette().color(self.palette().ColorRole.PlaceholderText)))
                it.setData(0, Qt.ItemDataRole.UserRole, i)
                it.setData(0, _EMPTY, t is None)
                it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsDropEnabled)
                self.table.addTopLevelItem(it)
                # Lengths more than 3 s apart: this file probably belongs to another track.
                if src_len is not None and file_len and abs(src_len - file_len) > 3:
                    mismatches += 1
                    for tbl, item in ((self.source_table, self.source_table.topLevelItem(i)),
                                      (self.table, it)):
                        for c in range(tbl.columnCount()):
                            item.setBackground(c, warn)
        hints = []
        n_files = sum(1 for t in self.files if t is not None)
        if self.album.tracks and self.album.tracks != n_files:
            hints.append(tr("{1} Tracks / {2} Dateien", n_src, n_files))
        if self.tag_total and self.tag_total != self.album.tracks:
            hints.append(tr("Tracks laut Tags: {1}", self.tag_total))
        if mismatches:
            hints.append(tr("{1} Längen passen nicht", mismatches))
        self.hint.setText(" · ".join(hints))
        self.source_table.fit_once()
        self.table.verticalScrollBar().setValue(scrolled)
        rows = [r for r in selected if 0 <= r < len(self.files)]
        for n, r in enumerate(rows):               # the whole block stays marked
            item = self.table.topLevelItem(self._row(r))
            if n == 0:
                self.table.setCurrentItem(item, 0, QItemSelectionModel.SelectionFlag.NoUpdate)
            item.setSelected(True)
        if rows:
            self.table.scrollToItem(self.table.topLevelItem(self._row(rows[0])))

    def _track_count(self) -> int:
        return max(1, self.album.tracks)

    def _row(self, i: int) -> int:
        """The table row of file ``i``: the heading stands before the files without a track."""
        return i + 1 if i >= self._track_count() else i

    def _file_indexes(self, rows: list[int]) -> list[int]:
        """The files of table ``rows``, without the heading."""
        n = self._track_count()
        found = (r - 1 if r > n else r for r in rows if r != n)
        return [i for i in found if 0 <= i < len(self.files)]

    def _add_aside_heading(self) -> None:
        """The row between the tracks and the files that have none; the source gets an empty one,
        so that both sides keep the same rows."""
        blank, heading = QTreeWidgetItem(["", "", ""]), QTreeWidgetItem(
            [tr("Ohne passenden Titel, bleiben unverändert")])
        for item in (blank, heading):
            item.setFlags(Qt.ItemFlag.ItemIsEnabled)          # cannot be marked, dragged or dropped on
        font = heading.font(0)
        font.setBold(True)
        heading.setFont(0, font)
        heading.setForeground(0, QBrush(QColor(theme.WARNING_TEXT)))
        self.source_table.addTopLevelItem(blank)
        self.table.addTopLevelItem(heading)
        heading.setFirstColumnSpanned(True)

    def _show_dvd(self, on: bool) -> None:
        """Switch between the CD tracks alone and the whole release; the files are placed anew."""
        self.album = self.whole if on and self.whole is not None else self.slim
        self.files = albumauto.initial_align([t for t in self.files if t is not None], self.album)
        if hasattr(self, "hint"):
            self._fill()

    def _realign(self, by_length: bool) -> None:
        before = self.files
        files = [t for t in before if t is not None]
        self.files = (albumauto.align_by_length if by_length else albumauto.prealign)(files, self.album)
        self._fill()
        same = len(before) == len(self.files) and all(a is b for a, b in zip(before, self.files))
        if by_length:
            counts = self._length_fits(), len(files)
            done = (tr("Nach Länge: {1} von {2} Dateien passen, Reihenfolge unverändert", *counts) if same
                    else tr("Nach Länge: {1} von {2} Dateien passen", *counts))
        else:
            counts = albumauto.title_fits(files, self.album), len(files)
            done = (tr("Nach Titel: {1} von {2} Dateien passen, Reihenfolge unverändert", *counts) if same
                    else tr("Nach Titel: {1} von {2} Dateien passen", *counts))
        self.result.setText(done)
        announce(self.result, done)

    def _length_fits(self) -> int:
        """How many files are on a track of their length."""
        pairs = zip(self.files, (_seconds(v) for v in self.album.lengths))
        return sum(1 for t, secs in pairs if t is not None and secs is not None and t.data.info.length
                   and abs(secs - t.data.info.length) <= 3)

    def _sync_current(self, src, dst, cur):
        r = src.indexOfTopLevelItem(cur) if cur is not None else -1
        if 0 <= r < dst.topLevelItemCount() and dst.indexOfTopLevelItem(dst.currentItem()) != r:
            dst.blockSignals(True)
            dst.setCurrentItem(dst.topLevelItem(r))
            dst.blockSignals(False)

    def _place(self, rows: list, target: int) -> None:
        """Put the files of ``rows`` together in front of row ``target``, in their order. A file
        dropped on an empty track fills it, and one from below the tracks takes the next empty
        track as its room: the files beside the right titles stay where they are."""
        n = self._track_count()
        aside = target > n
        target = target - 1 if aside else target
        rows = self._file_indexes(rows)
        if not rows:
            return
        moving = [self.files[r] for r in rows]
        on_gap = target < min(n, len(self.files)) and self.files[target] is None
        from_below = any(r >= n for r in rows)
        if None not in moving and (aside or on_gap or from_below):
            left = [None if i in rows and i < n else f for i, f in enumerate(self.files)
                    if i < n or i not in rows]
            if aside:
                at = max(n, min(target, len(self.files)) - sum(1 for r in rows if n <= r < target))
                left[at:at] = moving
            else:
                at = min(target, n)
                for i, f in enumerate(moving, at):
                    if i < n and left[i] is None:
                        left[i] = f
                        continue
                    left.insert(i, f)
                    gap = next((g for g in range(i + 1, n + 1) if g < len(left) and left[g] is None), None)
                    if gap is not None:
                        del left[gap]
            self.files = left
            self._fill(range(at, at + len(moving)))
            return
        staying = [f for i, f in enumerate(self.files) if i not in set(rows)]
        at = max(0, min(target, len(self.files)) - sum(1 for r in rows if r < target))
        self.files = staying[:at] + moving + staying[at:]
        self._fill(range(at, at + len(moving)))

    def _move(self, d):
        """All marked files one row up or down; a file at the edge holds the ones behind it."""
        rows = self._file_indexes(self.table.selected_rows())
        n_src = self._track_count()
        gaps = [i for i, f in enumerate(self.files[:n_src]) if f is None]
        if d < 0 and rows and rows[0] >= n_src and len(gaps) >= len(rows):
            into = gaps[-len(rows):]               # from below the tracks: into the nearest empty ones
            for r, gap in zip(rows, into):
                self.files[gap], self.files[r] = self.files[r], None
            self._fill(into)
            return
        marked = set(rows)
        for r in (rows if d < 0 else reversed(rows)):
            n = r + d
            if 0 <= n < len(self.files) and n not in marked:
                self.files[r], self.files[n] = self.files[n], self.files[r]
                marked.remove(r)
                marked.add(n)
        if rows:
            self._fill(sorted(marked))

    def enabled_fields(self) -> list[str]:
        out, off = [], []
        for i in range(self.fields.count()):
            it = self.fields.item(i)
            (out if it.checkState() == Qt.CheckState.Checked else off).append(
                it.data(Qt.ItemDataRole.UserRole))
        s = config.settings()
        s.setValue("tagsources/disabled_fields", off)
        return out

    def plan(self) -> list[tuple[object, dict[str, str]]]:
        """(file, {field: value}) in the aligned order. Files beyond the number of
        tracks get nothing; empty per-track entries leave the field untouched."""
        names = self.enabled_fields()
        out = []
        n = self.album.tracks or len(self.files)
        for i, t in enumerate(self.files[:n]):
            if t is None:                          # "(ohne Datei)": track without file
                continue
            vals = {k: self.album.value(k, i) for k in names}
            out.append((t, {k: v for k, v in vals.items() if v != "" or k not in self.album.per_track}))
        return out

    def leftovers(self) -> list:
        """Files behind the last track: they get no tags and are offered for the recycle bin.
        None as long as a track has no file, since it may be the one of such a file."""
        n = self.album.tracks or len(self.files)
        if any(t is None for t in self.files[:n]):
            return []
        placed = [t for t in self.files[:n] if t is not None]
        folders = {t.folder for t in placed}
        albums = {tuple(t.get("ALBUM")) for t in placed}
        return [t for t in self.files[n:]           # other albums in the selection are no leftovers
                if t is not None and t.folder in folders and tuple(t.get("ALBUM")) in albums]

    def use_cover(self) -> bool:
        return bool(self.cover) and self.cover_box.isChecked()


_EMPTY = Qt.ItemDataRole.UserRole + 1       # on a row of the files: the track has no file


class _TrackTable(QTreeWidget):
    """Flat track list for the adjust dialog; ``dropped`` names the marked rows and the row
    they were dropped in front of. The list itself moves nothing: its owner rebuilds it."""
    dropped = Signal(list, int)

    def __init__(self, headers: list[str], stretch: int):
        super().__init__()
        self.setHeaderLabels(headers)
        self.setRootIsDecorated(False)
        _as_list(self)
        self.setUniformRowHeights(True)
        self._stretch = stretch
        self._fit = None if stretch == len(headers) - 1 else stretch
        self.set_modes()

    def set_modes(self) -> None:
        """Only a last column stretches; a stretched middle column would leave no edge to drag.
        Called again after a saved header state, which brings back the modes it was saved with."""
        header = self.header()
        for column in range(header.count()):
            mode = QHeaderView.ResizeMode.Stretch if column == self._stretch == header.count() - 1 \
                else QHeaderView.ResizeMode.Interactive
            header.setSectionResizeMode(column, mode)

    def fit_once(self) -> None:
        """The middle column as wide as its longest text, once; after that it is the user's."""
        if self._fit is not None:
            self.resizeColumnToContents(self._fit)
            self._fit = None
        self.invisibleRootItem().setFlags(self.invisibleRootItem().flags()
                                          | Qt.ItemFlag.ItemIsDropEnabled)

    def selected_rows(self) -> list[int]:
        rows = sorted(self.indexOfTopLevelItem(item) for item in self.selectedItems())
        current = self.indexOfTopLevelItem(self.currentItem())
        return rows or ([current] if current >= 0 else [])

    def dropEvent(self, e):
        if e.source() is not self:
            e.ignore()
            return
        over = self.itemAt(e.position().toPoint())
        target = self.topLevelItemCount() if over is None else self.indexOfTopLevelItem(over)
        heading = over is not None and not over.flags() & Qt.ItemFlag.ItemIsSelectable
        below = self.dropIndicatorPosition() == QAbstractItemView.DropIndicatorPosition.BelowItem
        if heading or (over is not None and below and not over.data(0, _EMPTY)):
            target += 1                            # an empty track is filled wherever it is hit
        rows = self.selected_rows()
        e.setDropAction(Qt.DropAction.IgnoreAction)     # Qt must not remove the rows itself
        e.accept()
        # Qt's own drop would end the scrolling at the edge; left running, it keeps going wherever
        # it thinks the pointer is, on Wayland often above the list: up to the first row
        self.stopAutoScroll()
        self.dropped.emit(rows, target)


def _fmt_secs(secs: float) -> str:
    return f"{int(secs) // 60}:{int(secs) % 60:02d}"


def _fmt_len(v: str) -> str:
    v = v.strip()
    if v.isdecimal():
        secs = int(v) / 1000 if int(v) >= 6000 else int(v)
        return f"{int(secs) // 60}:{int(secs) % 60:02d}"
    return v


def outcome_mark(value: str | None) -> tuple[str, str | None]:
    """(mark, color) of a step: crossed box worked, empty box failed, dash did not run."""
    if value is None:
        return "–", None
    return ("☒", theme.OK_TEXT) if value == "" else ("☐", theme.ERROR)


def first_source() -> str:
    """The tag source the automatic run asks first."""
    from ...websources import tagorder
    ready = tagorder.ready()
    return ready[0] if ready else tagorder.MUSICBRAINZ


def from_second_source(entry) -> bool:
    """Done, but by a source that stepped in when the first one left the album open."""
    return entry.ok and entry.source not in ("", first_source())


def summary_rank(entry) -> int:
    """Order in the summary: everything that still needs a hand on top, whatever it is (open,
    from the second source, cover or genres missing), the finished albums below."""
    if not entry.ok:
        return 0
    if entry.leftovers:
        return 1
    if from_second_source(entry):
        return 2
    if entry.cover or entry.genres:
        return 3
    return 4


def summary_action(entry, column: int | None) -> str:
    """What opening a summary row does: "show" (the album in the main window), "manual", "cover",
    "genres", "first" (the first source once more) or "" for nothing. The album name leads to the
    album; a click on the cover or genre box only concerns that step."""
    if column == 0:
        return "show"
    if not entry.ok:
        return "manual"
    if column == 4 and from_second_source(entry):
        return "first"
    if column == 2:
        return "cover" if entry.cover else ""
    if column == 3:
        return "genres" if entry.genres else ""
    return "cover" if entry.cover else "genres" if entry.genres else ""


class _RowButton(QPushButton):
    """A button in a summary cell; the column is as wide as this hint, the cell 8 px narrower."""

    def sizeHint(self):
        size = super().sizeHint()
        size.setWidth(size.width() + 8)
        return size


class _EvenRows(QStyledItemDelegate):
    """Every row of the summary is as high as one with a button."""

    def sizeHint(self, option, index):
        size = super().sizeHint(option, index)
        size.setHeight(30)
        return size


_LEFTOVER = Qt.ItemDataRole.UserRole + 1     # a file row under an album: its track, or _ALL
_ALL = "all"


class BatchSummaryDialog(QDialog):
    """Result of "all albums automatically": open albums and files without a track."""

    def __init__(self, entries, trash, parent=None, sound: bool = False):
        super().__init__(parent)
        self.entries = entries
        self.sound = sound                 # AcoustID can be asked: offer it for the open albums
        self.trash = trash                 # callable(tracks) -> tracks still on disk
        self.chosen = None
        self.action = ""
        self.show_tracks, self.show_current = [], None     # for "show": what to select in the main window
        self._ticking = False
        self._just_ticked = None
        self.setWindowTitle(tr("Ergebnis des automatischen Laufs"))
        self.resize(900, 600)
        lay = QVBoxLayout(self)
        self.counts = QLabel()
        lay.addWidget(self.counts)
        self.table = QTreeWidget()
        self.table.setRootIsDecorated(False)
        self.table.setItemDelegate(_EvenRows(self.table))
        self.table.setHeaderLabels([tr("Album"), tr("Ergebnis"), tr("Cover"), tr("Genres"), tr("Details")])
        for column in range(4):
            self.table.header().setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        self.table.header().setStretchLastSection(True)
        for e in sorted(entries, key=summary_rank):
            it = QTreeWidgetItem([e.title, "", "", "", e.detail])
            it.setData(0, Qt.ItemDataRole.UserRole, e)
            self._show_result(it, e)
            for column, value in ((2, e.cover), (3, e.genres)):
                mark, color = outcome_mark(value)
                it.setText(column, mark)
                it.setTextAlignment(column, Qt.AlignmentFlag.AlignCenter)
                if color:
                    it.setForeground(column, QBrush(QColor(color)))
                if value:
                    it.setToolTip(column, value)
            self.table.addTopLevelItem(it)
            self._add_buttons(it, e)
            self._add_leftovers(it, e)
        self.table.itemDoubleClicked.connect(lambda _it, column: self._open(column))
        self.table.itemClicked.connect(self._jump)
        self.table.itemChanged.connect(self._tick)
        lay.addWidget(self.table, 1)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, self)
        bb.button(QDialogButtonBox.StandardButton.Close).setText(tr("Schließen"))
        self.trash_btn = bb.addButton(tr("In den Papierkorb"), QDialogButtonBox.ButtonRole.ActionRole)
        self.trash_btn.setAutoDefault(False)
        self.trash_btn.clicked.connect(self._trash_checked)
        to_hear = len(albumauto.open_to_hear(entries))
        self.sound_btn = bb.addButton(tr("Offene per Fingerabdruck erkennen ({1})", to_hear),
                                      QDialogButtonBox.ButtonRole.ActionRole)
        self.sound_btn.setToolTip(tr("Erkennt die offenen Alben an ihrem Klang über AcoustID."))
        self.sound_btn.setAutoDefault(False)
        self.sound_btn.setVisible(sound and to_hear > 0)
        self.sound_btn.clicked.connect(self._hear_open)
        help_btn = bb.addButton(tr("Hilfe zur Übersicht"), QDialogButtonBox.ButtonRole.HelpRole)
        help_btn.setAutoDefault(False)
        help_btn.clicked.connect(self._open_help)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._update()
        remember(self, "ts_batch_summary2")

    def _show_result(self, item, entry) -> None:
        """Result column and highlight: an album with files left over is not done yet."""
        check = albumauto.needs_check(entry)
        if check:
            text = tr("Prüfen · {1} übrig", len(entry.leftovers))
        elif from_second_source(entry):
            text = tr("Erledigt · {1}", entry.source)
        else:
            text = tr("Erledigt") if entry.ok else tr("Offen")
        if getattr(entry, "by_sound", False):
            text += " · " + tr("Fingerabdruck")
        item.setText(1, text)
        marked = check or from_second_source(entry)     # stands out: work left, or not from the first source
        warning = QBrush(QColor(theme.WARNING_TEXT)) if marked else None
        background = QBrush(QColor(theme.WARNING_BACKGROUND)) if marked else None
        item.setData(1, Qt.ItemDataRole.ForegroundRole, warning)
        item.setData(4, Qt.ItemDataRole.ForegroundRole, warning if check else None)
        for column in range(5):
            item.setData(column, Qt.ItemDataRole.BackgroundRole, background)

    def _add_leftovers(self, item, entry) -> None:
        """The files without a track hang under their album, ticked, with one box for all of them."""
        if not entry.leftovers:
            return
        rows = [(tr("Alle anhaken"), _ALL)] + [(t.filename, t) for t in entry.leftovers]
        for text, data in rows:
            child = QTreeWidgetItem([text])
            child.setData(0, _LEFTOVER, data)
            child.setFlags(child.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            child.setCheckState(0, Qt.CheckState.Checked)
            item.addChild(child)
            child.setFirstColumnSpanned(True)
        item.setExpanded(True)

    def _jump(self, item, column: int) -> None:
        """A click on an album name or on a file left over leads to it in the main window;
        a click on a check box only ticks it (Qt ticks before it reports the click)."""
        if column != 0 or item is self._just_ticked:
            self._just_ticked = None
            return
        album = item.parent() or item
        entry = album.data(0, Qt.ItemDataRole.UserRole)
        if entry is None:
            return
        file = item.data(0, _LEFTOVER) if item is not album else None
        if file is not None and file != _ALL:
            self.show_tracks, self.show_current = [file], file
        else:
            self.show_tracks, self.show_current = list(entry.tracks), None
        self.chosen, self.action = entry, "show"
        self.accept()

    def _forget_tick(self) -> None:
        self._just_ticked = None

    def _tick(self, item, column: int) -> None:
        if column == 0 and item.parent() is not None and not self._ticking:
            self._just_ticked = item
            QTimer.singleShot(0, self._forget_tick)
        if self._ticking or column != 0 or item.parent() is None:
            return
        self._ticking = True
        parent = item.parent()
        every, files = parent.child(0), [parent.child(i) for i in range(1, parent.childCount())]
        if item is every:
            state = every.checkState(0)
            if state == Qt.CheckState.PartiallyChecked:
                state = Qt.CheckState.Checked
            for f in files:
                f.setCheckState(0, state)
            every.setCheckState(0, state)
        else:
            ticked = sum(1 for f in files if f.checkState(0) == Qt.CheckState.Checked)
            every.setCheckState(0, Qt.CheckState.Checked if ticked == len(files) else
                                Qt.CheckState.Unchecked if not ticked else Qt.CheckState.PartiallyChecked)
        self._ticking = False
        self._update()

    def _update(self) -> None:
        done, check, still_open = albumauto.run_counts(self.entries)
        counts = (tr("{1} erledigt, {2} zu prüfen, {3} offen", done, check, still_open) if check
                  else tr("{1} erledigt, {2} offen", done, still_open))
        heard = albumauto.by_sound_count(self.entries)
        self.counts.setText(counts + (" · " + tr("{1} am Klang erkannt", heard) if heard else ""))
        ticked = len(self._checked())
        self.trash_btn.setText(tr("In den Papierkorb ({1})", ticked) if ticked else tr("In den Papierkorb"))
        self.trash_btn.setEnabled(ticked > 0)

    def _hear_open(self) -> None:
        self.chosen, self.action = None, "sound"
        self.accept()

    def _open_help(self) -> None:
        from .. import help as uihelp
        uihelp.HelpDialog(self, "summary").exec()

    def _add_buttons(self, item, entry) -> None:
        """What can still be done is a button in its own cell."""
        if not entry.ok:
            self._row_button(item, 1, tr("Bearbeiten"), tr("Manuell bearbeiten"))
            return
        for column, failed in ((2, entry.cover), (3, entry.genres)):
            if failed:
                self._row_button(item, column, tr("Nachholen"), failed)
        if from_second_source(entry):
            first = first_source()
            self._row_button(item, 4, tr("{1} erneut versuchen", first),
                             tr("Dieses Album noch einmal bei {1} suchen", first))

    def _row_button(self, item, column: int, text: str, tip: str) -> None:
        button = _RowButton(text)
        button.setObjectName("RowAction")
        button.setAutoDefault(False)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setToolTip(tip)
        button.clicked.connect(lambda _=False: self._press(item, column))
        item.setText(column, "")
        self.table.setItemWidget(item, column, button)

    def _press(self, item, column: int) -> None:
        self.table.setCurrentItem(item)
        self._open(column)

    def _open(self, column=None):
        it = self.table.currentItem()
        e = it.data(0, Qt.ItemDataRole.UserRole) if it is not None else None
        action = summary_action(e, column) if e is not None else ""
        if action:
            self.chosen, self.action = e, action
            self.accept()

    def _checked(self) -> list:
        """The ticked file rows under the albums."""
        rows = []
        for i in range(self.table.topLevelItemCount()):
            album = self.table.topLevelItem(i)
            rows += [album.child(n) for n in range(1, album.childCount())
                     if album.child(n).checkState(0) == Qt.CheckState.Checked]
        return rows

    def _trash_checked(self):
        rows = self._checked()
        kept = self.trash([row.data(0, _LEFTOVER) for row in rows])
        kept_ids = {id(t) for t in kept}
        self._ticking = True
        for row in rows:
            t = row.data(0, _LEFTOVER)
            if id(t) not in kept_ids:
                for e in self.entries:
                    e.leftovers[:] = [x for x in e.leftovers if x is not t]
                row.parent().removeChild(row)
        for i in range(self.table.topLevelItemCount()):
            album = self.table.topLevelItem(i)
            entry = album.data(0, Qt.ItemDataRole.UserRole)
            if album.childCount() and not entry.leftovers:
                album.takeChildren()                # only "tick all" was left
            if entry.ok:
                self._show_result(album, entry)
        self._ticking = False
        self._update()
