"""Main window: top bar with the workflow steps, file list, tag panel and status bar."""
from __future__ import annotations

import contextlib
import copy
import logging
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import (QEvent, QObject, Qt, QThread, QTimer, QUrl, Signal)
from PySide6.QtGui import (QAction, QDesktopServices, QKeySequence, QShortcut)
from PySide6.QtWidgets import (QApplication, QDockWidget, QFileDialog, QHBoxLayout,
                               QLabel, QMainWindow, QMenu, QMessageBox, QProgressBar,
                               QDialog, QPushButton, QStatusBar, QToolButton, QVBoxLayout, QWidget)

from .. import albumorder, config, convert, longpath, namescheme, numbering, player, tags, trash
from ..config import Options
from ..i18n import tr
from ..track import Track, fmt_size
from ..undo import Recorder, UndoStack
from ..websources import tagorder
from . import problems
from .controls import ElidedLabel
from .filelist import FileListModel, FileListView
from .topbar import TopBar
from .icons import icon
from .keys import extra_keys, mac_keys
from .persist import geometry_key
from .tagpanel import TagPanel, image_to_bytes

log = logging.getLogger(__name__)
AUDIO_EXT = set(tags.SUPPORTED_EXTENSIONS)
LOAD_WORKERS = 8                            # files read at once: network shares answer slowly one by one
SAVE_WORKERS = 4                            # files written at once, for the same reason
SAMPLE = 16                                 # files read one by one first, to see how slow the disk is
SLOW_FILE = 0.002                           # seconds per file from which reading in threads pays off
LAYOUT_VERSION = 2                          # a saved window layout from another version is ignored
COVER_STEP_KEY = "covers/step_source"       # the source the Cover step takes; empty: all in order


class _ScrollOnlyGuard(QObject):
    """While a run works on the list, the main window can only be scrolled: without this,
    a click or a shortcut could change the files the run is writing to."""
    BLOCKED = {QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease, QEvent.Type.MouseButtonDblClick,
               QEvent.Type.KeyPress, QEvent.Type.KeyRelease, QEvent.Type.ShortcutOverride, QEvent.Type.ContextMenu,
               QEvent.Type.DragEnter, QEvent.Type.DragMove, QEvent.Type.Drop}

    def __init__(self, window):
        super().__init__(window)
        self.window = window

    def eventFilter(self, obj, event):
        kind = event.type()
        if kind == QEvent.Type.Shortcut:                # the actions of the main window
            return obj.parent() is self.window
        if not isinstance(obj, QWidget) or obj.window() is not self.window:
            return False
        if kind == QEvent.Type.Close and obj is self.window:
            event.ignore()
            return True
        view = self.window.view
        bars = (view.verticalScrollBar(), view.horizontalScrollBar())
        if kind == QEvent.Type.Wheel:
            return obj is not view.viewport() and not any(obj is b for b in bars)
        return kind in self.BLOCKED and not any(obj is b for b in bars)


# Genres and Moods always close the tag panel; setting up the panel leaves them where they are.
_FIXED_PANEL_FIELDS = ("GENRE", "MOOD")


def _front_covers(tracks) -> list:
    return [[hash(c.data) for c in t.data.covers if c.type == 3] for t in tracks]


def songs_by_moods(albums: list, done) -> tuple[list[Track], list[Track]]:
    """The songs of ``albums`` the automatic run has not analyzed yet (``done``, by id): those
    without moods or with moods from another program, and those with moods from the analysis."""
    songs = [t for g in albums for t in g if id(t) not in done]
    try:
        from ..moodanalysis import is_own
    except ImportError:
        return songs, []                    # analyze_moods says what is missing
    own = [t for t in songs if is_own(t.get("MOOD"))]
    kept = {id(t) for t in own}
    return [t for t in songs if id(t) not in kept], own


def musicbrainz_limit_hint() -> str:
    """The note on the limit of musicbrainz.org for the progress window, when MusicBrainz takes
    part (asked first, or when the first source finds nothing) and is not an own server."""
    from ..websources import musicbrainz
    if tagorder.MUSICBRAINZ not in tagorder.ready() or not musicbrainz.uses_official():
        return ""
    return tr("MusicBrainz lässt nur eine Anfrage pro Sekunde zu. Je nach Tageszeit kann der Abruf "
              "deshalb länger dauern.")


def statusbox_setting() -> str:
    from .statusbox import SETTING
    return SETTING


def _from_database(track) -> bool:
    """Tagged from a source or a pasted track list: the mark of it is written into the file."""
    from ..websources.base import MARKS
    return any(track.get(mark) for mark in MARKS)


def duration_text(seconds: float) -> str:
    """12 s, 4 min 05 s, 1 h 02 min."""
    s = int(round(seconds))
    if s < 60:
        return tr("{1} s", s)
    if s < 3600:
        return tr("{1} min {2} s", s // 60, f"{s % 60:02d}")
    return tr("{1} h {2} min", s // 3600, f"{s % 3600 // 60:02d}")


def run_statistics(entries: list, seconds: float) -> str:
    from ..websources import albumauto
    done, check, still_open = albumauto.run_counts(entries)
    files = sum(len(e.tracks) for e in entries)
    if check:
        return tr("{1} Alben ({2} Dateien) in {3}: {4} erledigt, {5} zu prüfen, {6} offen",
                  len(entries), files, duration_text(seconds), done, check, still_open)
    return tr("{1} Alben ({2} Dateien) in {3}: {4} erledigt, {5} offen",
              len(entries), files, duration_text(seconds), done, still_open)


def _genres_of(tracks) -> list:
    return [tuple(t.get("GENRE")) for t in tracks]


def _remember_covers(entry) -> None:
    """After a failed cover or genre step: any later change means it was settled another way."""
    entry.cover_seen = _front_covers(entry.tracks) if entry.cover else None
    entry.genres_seen = _genres_of(entry.tracks) if entry.genres else None


class _Canceled(Exception):
    """The user left a waiting window."""


def _store_front_cover(window, tracks, data: bytes, label: str, ask: bool, keep: bool = False) -> str:
    """Replace the front cover of ``tracks``; with ``keep`` only files without any cover get it.
    Returns "" or why not."""
    if not window._cover_big_enough(data, label, ask=ask):
        from PySide6.QtGui import QImage
        image = QImage.fromData(data)
        return tr("Cover von {1} zu klein ({2}x{3})", label, image.width(), image.height())
    new = tags.Cover(data, "image/png" if data[:4] == b"\x89PNG" else "image/jpeg", 3, label)

    def apply(t):
        if keep and t.data.covers:
            return False
        t.data.covers = [new] + [c for c in t.data.covers if c.type != 3]
    window._write(tr("Cover von {1}", label), tracks, apply)
    window._show_written(tracks)
    return ""


def _quiet_if_inactive(window) -> None:
    """A window that opens while the user works in another program must not take the focus."""
    if QApplication.applicationState() != Qt.ApplicationState.ApplicationActive:
        window.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)


class _StayingProgress(QDialog):
    """Stays open and modal after Cancel until the running step has finished."""
    canceled = Signal()

    def __init__(self, text: str, maximum: int, parent):
        super().__init__(parent)
        self.stop = threading.Event()
        # Only the close button: minimizing or maximizing a progress window makes no sense.
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.CustomizeWindowHint
                            | Qt.WindowType.WindowTitleHint | Qt.WindowType.WindowCloseButtonHint)
        self.setFixedWidth(560)
        column = QVBoxLayout(self)
        column.setContentsMargins(22, 20, 22, 18)
        column.setSpacing(12)
        head = QHBoxLayout()
        self.title_label = ElidedLabel(text)
        self.title_label.setObjectName("ProgressTitle")
        self.count_label = QLabel()
        self.count_label.setObjectName("ProgressCount")
        head.addWidget(self.title_label, 1)
        head.addWidget(self.count_label, 0, Qt.AlignmentFlag.AlignTop)
        column.addLayout(head)
        self.bar = QProgressBar()
        self.bar.setObjectName("ProgressBar")
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(10)
        self.bar.setRange(0, max(1, maximum))
        column.addWidget(self.bar)
        self.activity_label = ElidedLabel()
        self.activity_label.setObjectName("ProgressActivity")
        self.activity_label.hide()
        column.addWidget(self.activity_label)
        self.activity_timer = QTimer(self)
        self.activity_timer.setInterval(150)
        self.activity_timer.timeout.connect(self.show_activity)
        row = QHBoxLayout()
        row.setSpacing(16)
        self.hint_label = QLabel()
        self.hint_label.setObjectName("DialogSubtitle")
        self.hint_label.setWordWrap(True)
        self.hint_label.hide()
        row.addWidget(self.hint_label, 100)
        row.addStretch(1)
        self.cancel_button = QPushButton(tr("Abbrechen"))
        self.cancel_button.clicked.connect(lambda: self.canceled.emit())
        row.addWidget(self.cancel_button)
        column.addLayout(row)
        self.canceled.connect(self.request_stop)
        self.setValue(0)
        self._guard = _ScrollOnlyGuard(parent) if hasattr(parent, "view") else None
        if self._guard is not None:
            QApplication.instance().installEventFilter(self._guard)
        _quiet_if_inactive(self)
        self.show()

    def setValue(self, value: int) -> None:
        total = self.bar.maximum()
        self.bar.setValue(value)
        self.count_label.setText(f"{tr('{1} von {2}', value, total)} · {value * 100 // total} %")

    def setLabelText(self, text: str) -> None:
        self.title_label.setText(text)

    def set_hint(self, text: str) -> None:
        self.hint_label.setText(text)
        self.hint_label.show()
        self.adjustSize()

    def follow_activity(self) -> None:
        """Show in small print which requests are running."""
        self.activity_label.show()
        self.activity_timer.start()

    def show_activity(self) -> None:
        from ..websources import http as wshttp
        now = wshttp.running()
        if now:                                 # between two requests the last one stays
            self.activity_label.setText(" · ".join(dict.fromkeys(now)))     # several at once, named once

    def request_stop(self):
        self.stop.set()
        self.cancel_button.setEnabled(False)
        self.setLabelText(tr("Wird abgebrochen …"))

    def closeEvent(self, event):
        event.ignore()
        self.request_stop()

    def reject(self):
        self.request_stop()

    def finish(self):
        self.activity_timer.stop()
        if self._guard is not None:
            QApplication.instance().removeEventFilter(self._guard)
            self._guard = None
        was_active = self.isActiveWindow()
        self.hide()
        self.deleteLater()
        # tooltips only appear in an active window; but only take back the focus this window had,
        # never from another program the user went to meanwhile
        if was_active and self.parentWidget() is not None:
            self.parentWidget().activateWindow()


# ---------------------------------------------------------------------------
# Background directory reader

class Loader(QObject):
    progress = Signal(int, int)
    finished = Signal(list, bool)

    def __init__(self, paths: list[str], subfolders: bool, add: bool):
        super().__init__()
        self.paths, self.subfolders, self.add = paths, subfolders, add
        self.abort = False

    def run(self):
        files: list[str] = []
        for p in self.paths:
            if os.path.isfile(p):
                if tags.is_audio_name(p):
                    files.append(p)
                continue
            if self.subfolders:
                for root, dirs, names in os.walk(p):
                    dirs[:] = sorted((d for d in dirs if d != trash.FALLBACK), key=str.lower)
                    for n in sorted(names, key=str.lower):
                        if tags.is_audio_name(n):
                            files.append(os.path.join(root, n))
            else:
                try:
                    for n in sorted(os.listdir(p), key=str.lower):
                        full = os.path.join(p, n)
                        if os.path.isfile(full) and tags.is_audio_name(n):
                            files.append(full)
                except OSError:
                    pass
        out = []
        n = len(files)
        for i, track in enumerate(self._read(files), 1):
            out.append(track)
            if i % 25 == 0 or i == n:
                self.progress.emit(i, n)
        self.finished.emit(out, self.add)

    def _read(self, files: list[str]):
        """The tracks in the order of the files, until aborted. A local disk is fastest one
        file after the other (threads only get in each other's way); a network share waits
        for every file, so there several are read at once."""
        started = time.monotonic()
        for f in files[:SAMPLE]:
            if self.abort:
                return
            yield Track(f).load()
        rest = files[SAMPLE:]
        if not rest or time.monotonic() - started < SAMPLE * SLOW_FILE:
            for f in rest:
                if self.abort:
                    return
                yield Track(f).load()
            return
        with ThreadPoolExecutor(LOAD_WORKERS) as ex:
            reading = [ex.submit(lambda path: Track(path).load(), f) for f in rest]
            for job in reading:
                if self.abort:
                    for waiting in reading:
                        waiting.cancel()
                    return
                yield job.result()


# ---------------------------------------------------------------------------

def _import_adjusted(win, name: str, d, cover: bytes | None = None):
    """What the user confirmed in the adjust dialog ``d`` goes into the files."""
    from ..websources import coverart
    plan = d.plan()
    # the cover comes from the cover sources in their order, as in the automatic, unless
    # the user unticked the one shown; that one is taken only when the cover step is off
    declined = bool(cover) and not d.use_cover()
    chain = not declined and win.opts.auto_cover
    return win._finish_source_import(name, plan, cover if d.use_cover() and not chain else None,
                                     d.leftovers(), complete=len(plan) == d.album.tracks,
                                     archive=(coverart.ids_of(d.album) or ("", "")) if chain else ())


class MainWindow(QMainWindow):
    current: "MainWindow | None" = None      # the window of the moment; a change of language or theme replaces it

    def __init__(self, start_paths: list[str] | None = None):
        super().__init__()
        from ..i18n import language
        from . import theme
        self.built_with = (language(), theme.CURRENT)
        self.opts = Options.load()
        self.settings = config.settings()
        self.undo = UndoStack()
        self._group_rec: Recorder | None = None    # one undo step across several writes
        self._group_depth = 0                       # how deep in busy runs the group was opened
        self._group_errors: list[str] = []
        self._auto_done: dict[int, Track] = {}     # finished by the automatic run; holding the
                                                   # tracks keeps their ids from being reused
        self._mood_done: dict[int, Track] = {}     # analyzed in this list, no need to run again
        self._last_batch: list = []
        self._provider_problems: set[str] = set()
        self.current_dir = ""
        # isabs() also drops the single characters older versions stored by mistake.
        self.dir_history: list[str] = [d for d in config.string_list(self.settings, "dirs/history")
                                       if os.path.isabs(d)]
        self.tag_clipboard: list[tuple[dict, list]] = []
        self.last_action = None
        self._loader_thread = None
        self._panel_tracks: list[Track] = []
        self.remote = None                         # live control (ui/remote.py), set by app.main

        self.setWindowTitle("PsyTags")
        self.setWindowIcon(icon("app"))
        self.model = FileListModel(config.load_columns())
        self.view = FileListView(self.model)
        self.setCentralWidget(self.view)
        self.model.edited.connect(self._list_edited)
        self.view.files_dropped.connect(lambda p, add: self.load_paths(p, add))
        self.view.context_menu.connect(self._context_menu)
        self.view.merge_dropped.connect(lambda moving, target: self.merge_albums(target, moving))
        self.view.drop_hint.connect(lambda text: self.message(text))
        self.view.selectionModel().selectionChanged.connect(self._selection_changed)
        self.view.doubleClicked.connect(lambda i: None)
        self._restore_sort()
        self._cols_timer = QTimer(self)
        self._cols_timer.setSingleShot(True)
        self._cols_timer.setInterval(400)
        self._cols_timer.timeout.connect(lambda: config.save_columns(self.model.all_columns))
        self.view.columns_changed.connect(self._cols_timer.start)
        self.view.sort_changed.connect(self._save_sort)

        self._build_panel()
        self._build_actions()
        self._build_app_menu()
        self._build_topbar()
        self._build_statusbar()
        self._restore_state()
        self._update_actions()
        # Also persist while running, so nothing is lost if the session ends abruptly.
        self._autosave = QTimer(self)
        self._autosave.setInterval(20_000)
        self._autosave.timeout.connect(self.save_state)
        self._autosave.start()
        QApplication.instance().aboutToQuit.connect(self.save_state)

        if start_paths:
            QTimer.singleShot(0, lambda: self.load_paths(start_paths, False))

    # ------------------------------------------------------------------ layout
    def _build_panel(self):
        self.panel = TagPanel()
        self.panel.blank_comments = self.opts.drop_comments
        self._rebuild_panel()
        self.panel.changed.connect(self._update_actions)
        self.panel.save_requested.connect(self.save_by_user)
        self.panel.directory_chosen.connect(lambda d: self.load_paths([os.path.expanduser(d)], False))
        self.panel.cover.request.connect(self._cover_command)
        self.panel.cover.fetch_entries = self._cover_fetch_entries
        self.panel.customize_requested.connect(self.customize_panel)
        self.panel.hide_requested.connect(self.hide_panel_field)
        host = QWidget()
        host.setObjectName("PanelHost")
        host.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        column = QVBoxLayout(host)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        head = QHBoxLayout()
        head.setContentsMargins(12, 10, 12, 4)
        self.panel_title = title = QLabel(tr("Tag-Panel"))
        title.setObjectName("PanelTitle")
        self.panel_count = QLabel()
        self.panel_count.setObjectName("PanelCount")
        self.panel_customize = QToolButton()
        self.panel_customize.setObjectName("PanelCustomize")
        self.panel_customize.setIcon(icon("options"))
        self.panel_customize.setAutoRaise(True)
        self.panel_customize.setToolTip(tr("Tag-Panel anpassen…"))
        self.panel_customize.setAccessibleName(tr("Tag-Panel anpassen…").rstrip("…"))
        self.panel_customize.clicked.connect(self.customize_panel)
        head.addWidget(title)
        head.addStretch(1)
        head.addWidget(self.panel_count)
        head.addWidget(self.panel_customize)
        column.addLayout(head)
        column.addWidget(self.panel, 1)
        self._panel_column = column             # the status box joins it with the status bar
        self.panel_dock = QDockWidget(tr("Tag-Panel"), self)
        self.panel_dock.setObjectName("TagPanel")
        self.panel_dock.setWidget(host)
        self.panel_dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable)     # Ctrl+Q hides it
        self.panel_dock.setTitleBarWidget(QWidget())
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.panel_dock)

    def _build_topbar(self):
        self.topbar = TopBar(self)
        self.setMenuWidget(self.topbar)
        self.search = self.topbar.search
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(200)
        self._search_timer.timeout.connect(self.apply_filter)
        self.search.textChanged.connect(lambda _: self._search_timer.start())
        self.refresh_whats_new()

    def _build_app_menu(self):
        m = self.app_menu = QMenu(self)
        for a in (self.act_options, self.act_setup, self.act_ext_tags, self.act_panel):
            m.addAction(a)
        self.columns_menu = m.addMenu(tr("Spalte&n"))
        self.columns_menu.aboutToShow.connect(self._fill_columns_menu)
        self.view.header_menu.connect(lambda position: self.columns_menu.exec(position))
        m.addAction(self.act_customize_panel)
        m.addSeparator()
        self.sources_menu = m.addMenu(tr("&Taggen"))
        self.sources_menu.aboutToShow.connect(self._fill_sources_menu)
        m.addAction(self.act_cleanup)
        m.addSeparator()
        for a in (self.act_open_cfg, self.act_help, self.act_whats_new, self.act_update, self.act_about):
            m.addAction(a)
        m.addSeparator()
        m.addAction(self.act_exit)

    def _build_statusbar(self):
        sb = QStatusBar()
        self.setStatusBar(sb)
        self.status_msg = QLabel(tr("Bereit"))
        self.progress = QProgressBar()
        self.progress.setMaximumWidth(200)
        self.progress.setMaximumHeight(8)
        self.progress.setTextVisible(False)
        self.progress.hide()
        self.status_sel = QLabel()
        self.status_all = QLabel()
        sb.addWidget(self.status_msg, 1)
        sb.addPermanentWidget(self.progress)
        from .busy import Busy
        self.busy = Busy(self, self.progress, self.message, view=self.view, on_change=self._update_actions)
        self.model.locked = self.busy.holds
        sb.addPermanentWidget(self.busy.button)
        sb.addPermanentWidget(self.status_sel)
        sb.addPermanentWidget(self.status_all)
        from .statusbox import StatusBox, holder
        self.status_box = StatusBox(self.progress)
        self._status_holder = holder(self.status_box)
        self._panel_column.addWidget(self._status_holder)
        self.apply_status_box()
        self._update_status()

    def apply_status_box(self) -> None:
        """Messages in the box of the tag panel, or as before in the status bar."""
        from . import statusbox
        on = statusbox.enabled(self.settings)
        self._status_holder.setVisible(on)
        self.status_box.timer.start() if on else self.status_box.timer.stop()
        self.status_msg.setVisible(not on)
        self.progress.setMaximumWidth(0 if on else 200)     # the box shows the progress then

    # ------------------------------------------------------------------ actions
    def _act(self, text, slot=None, shortcut=None, tip="", icon_name=None, checkable=False,
             extra_shortcuts=()) -> QAction:
        a = QAction(tr(text), self)
        if icon_name:
            a.setIcon(icon(icon_name))
        keys = []
        if shortcut:
            keys.append(QKeySequence(mac_keys(shortcut)))
        keys += [QKeySequence(mac_keys(k)) for k in extra_shortcuts]
        keys += [QKeySequence(k) for k in extra_keys(shortcut or "")]
        if keys:
            a.setShortcuts(keys)
            a.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
        if tip:
            a.setStatusTip(tr(tip))
            a.setToolTip(tr(text).replace("&", "").replace("…", ""))
        a.setCheckable(checkable)
        if slot is not None:
            a.triggered.connect(slot)
        self.addAction(a)
        return a

    def _build_actions(self):
        A = self._act
        # File
        self.act_save = A("Tag &speichern", self.save_by_user, "Ctrl+S", "Schreibt die Änderungen in die markierten Dateien.", "save")
        self.act_remove = A("Tag ent&fernen", self.remove_tags, "Ctrl+R", "Löscht alle Tags der markierten Dateien.", "remove")
        self.act_dir = A("Ordner öffnen…", self.choose_directory, "Ctrl+D", "Ersetzt die Liste durch einen anderen Ordner.", "folder-open")
        self.act_add_dir = A("Ordner hinzufügen…", self.add_directory, "Ctrl+H", "Lädt einen weiteren Ordner in die Liste.", "folder-add")
        self.act_options = A("&Optionen…", self.show_options, "Ctrl+O", "Öffnet die Einstellungen.", "options")
        self.act_setup = A("&Einrichtung…", self.show_setup)
        self.act_open_cfg = A("Einstellungsordner öffnen", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(config.config_dir())))
        self.act_exit = A("&Beenden", self.close, "Alt+F4", "Schließt PsyTags.")
        self.act_refresh = A("&Aktualisieren", self.refresh, "F5", "Liest die Dateien der Liste neu ein.", "refresh")
        # Edit
        self.act_undo = A("&Rückgängig", self.do_undo, "Ctrl+Z", "Nimmt den letzten Schritt zurück.", "undo",
                          extra_shortcuts=["Ctrl+Shift+Z"])
        self.act_redo = A("&Wiederholen", self.do_redo, "Ctrl+Y", "Holt den zuletzt zurückgenommenen Schritt zurück.", "redo")
        self.act_copy = A("K&opieren", self.copy, "Ctrl+C", "Legt den markierten Text oder die Tags der Datei in die Zwischenablage.")
        self.act_paste = A("&Einfügen", self.paste, "Ctrl+V", "Fügt den Inhalt der Zwischenablage ein.")
        self.act_find = A("S&uchen…", self.focus_search, "Ctrl+F", "Sucht in allen Spalten der Dateiliste.",
                          extra_shortcuts=["F3"])
        self.act_remove_files = A("E&ntfernen", self.remove_from_list, "Del", "Nimmt die markierten Dateien aus der Liste. Auf der Festplatte bleiben sie.")
        self.act_select_all = A("&Alle Dateien auswählen", self.view.selectAll, "Ctrl+A", "Markiert jede Datei in der Liste.")
        # Cover
        self.act_cover_add = A("Cover hinzu&fügen…", lambda: self._cover_command("add"), "Ctrl+Alt+A")
        self.act_cover_fetch = A("Cover holen", lambda: self.fetch_covers(source=self.cover_step_source()), None,
                                 "Holt die Cover der ausgewählten Alben aus dem Cover Art Archive.")
        self.act_cover_fetch_all = A("Cover aller Alben holen",
                                     lambda: self.fetch_covers(list(self.model.rows), self.cover_step_source()),
                                     None, "Holt die Cover aller Alben der Liste über die Cover-Quellen.")
        # View
        self.act_ext_tags = A("&Alle Felder…", self.extended_tags, "Alt+T", "Zeigt alle Felder der markierten Datei.", "extended")
        self.act_panel = self.panel_dock.toggleViewAction()
        self.act_panel.setText(tr("&Tag-Panel"))
        self.act_panel.setShortcut(QKeySequence(mac_keys("Ctrl+Q")))
        self.addAction(self.act_panel)
        self.act_customize_cols = A("Spalten anpassen…", self.customize_columns)
        self.act_customize_panel = A("Tag-Panel anpassen…", self.customize_panel)
        # Workflow
        self.act_ttf = A("Umbenennen…", self.rename_files, "Alt+1",
                         "Benennt die ausgewählten Dateien nach dem eingestellten Schema um.", "tag-filename")
        self.act_ttf_all = A("Alle Dateien umbenennen…", self.rename_all_files, None,
                             "Benennt alle Dateien der Liste nach dem eingestellten Schema um.", "tag-filename")
        self.act_numbers = A("Nummern schreiben", lambda: self.number_selected(), "Ctrl+K",
                             "Schreibt Track- und Discnummern der ausgewählten Alben.", "numbering")
        self.act_numbers_all = A("Nummern aller Alben schreiben", lambda: self.number_selected(list(self.model.rows)),
                                 None, "Schreibt Track- und Discnummern aller Alben der Liste.", "numbering")
        # Tag sources
        self.act_last_source = A("MusicBrainz durchsuchen", lambda: self.run_source(),
                                 "Ctrl+I", "Sucht bei MusicBrainz und zeigt die Trefferliste.", "web")
        self.act_last_source_quick = A("MusicBrainz durchsuchen (Schnell)",
                                       lambda: self.run_source(quick=True), "Ctrl+Shift+I")
        self.act_lastfm = A("Genres von Last.fm holen",
                            lambda: self.fetch_lastfm(self.view.selected_tracks()), "Ctrl+Shift+L",
                            "Holt Genres für die ausgewählten Dateien, ohne Tag-Quelle.",
                            "genres")
        self.act_lastfm_all = A("Genres aller Alben von Last.fm holen",
                                lambda: self.fetch_lastfm(list(self.model.rows)), None,
                                "Holt Genres für alle Dateien der Liste.", "genres")
        self.act_moods = A("Moods der Auswahl analysieren", self.analyze_selected_moods, "Ctrl+Shift+M",
                           "Ermittelt die Moods der ausgewählten Dateien aus dem Audio.", "moods")
        self.act_moods_all = A("Moods aller Dateien analysieren", self.analyze_all_moods, "Ctrl+Alt+M",
                               "Ermittelt die Moods aller Dateien in der Liste aus dem Audio.", "moods")
        self.act_auto_mb = A("Tags automatisch", self.auto_musicbrainz, "Ctrl+Shift+B",
                             "Taggt das markierte Album, wenn es sicher erkannt wird, sonst öffnet sich die Trefferliste.",
                             "auto-album")
        self.act_by_sound = A("Per Fingerabdruck erkennen", self.recognize_by_sound, None,
                              "Erkennt die markierten Alben an ihrem Klang über AcoustID, auch ohne Tags.",
                              "fingerprint")
        self.act_auto_mb_all = A("Tags für alle Alben", self.musicbrainz_all, None,
                                 "Taggt alle Alben der Liste ohne MusicBrainz-Album-ID, wenn sie sicher erkannt "
                                 "werden; Moods bleiben außen vor.", "auto-album")
        self.act_auto_all = A("Alle Alben automatisch", self.auto_all_albums, "Ctrl+Alt+B",
                              "Analysiert die Moods und taggt alle Alben der Liste; unsichere Alben bleiben unverändert.",
                              "auto-all")
        self.act_batch_summary = A("Übersicht des letzten Laufs…", self.show_batch_summary, None,
                                   "Zeigt das Ergebnis des letzten automatischen Laufs.", "batch-summary")
        self.act_merge = A("Zu einem Album zusammenlegen", lambda: self.merge_selected(), "Ctrl+J",
                           "Legt die markierten Alben zu einem zusammen, etwa zwei CDs in getrennten Ordnern.")
        self.act_split = A("Album trennen", lambda: self.split_selected(), None,
                           "Hebt das Zusammenlegen der markierten Alben auf.")
        self.act_cleanup = A("Bibliothek aufräumen…", lambda: self.cleanup_library(), None,
                             "Sucht Alben, deren Titel in mehreren Ordnern liegen, und führt sie zusammen.")
        # Tools / misc
        self.act_play = A("Abspielen", self.play, "F4", "Öffnet die markierten Dateien im Standard-Player.", extra_shortcuts=["Ctrl+Shift+T"])
        # Help
        self.act_help = A("&Hilfe", self.show_help, "F1", "", "help")
        self.act_about = A("Über PsyTags…", self.about)
        self.act_whats_new = A("Was ist neu…", lambda: self.show_whats_new(), None,
                               "Zeigt, was diese Version von PsyTags mitbringt.")
        self.act_update = A("Nach Updates suchen…", lambda: self.check_updates(True), None,
                            "Fragt bei GitHub nach einer neuen Version von PsyTags.")
        # Focus cycling between panes
        QShortcut(QKeySequence(mac_keys("Ctrl+Tab")), self, lambda: self._cycle_focus(1))
        QShortcut(QKeySequence(mac_keys("Ctrl+Shift+Tab")), self, lambda: self._cycle_focus(-1))

    def _restore_state(self):
        g = self.settings.value(geometry_key("window/geometry"))
        if g is not None:
            self.restoreGeometry(g)
        else:
            self.resize(1400, 850)
        s = self.settings.value("window/state")
        if s is not None:
            self.restoreState(s, LAYOUT_VERSION)
        w = self.settings.value("window/panel_width")
        if w:
            self.resizeDocks([self.panel_dock], [int(w)], Qt.Orientation.Horizontal)
        else:
            self.resizeDocks([self.panel_dock], [355], Qt.Orientation.Horizontal)

    STATUS_TIP_MS = 4000

    def event(self, e):
        # The description of a hovered button or menu entry: Qt keeps it in the status bar until
        # another one comes, so after a run the last one stood there for good. It goes by itself.
        if e.type() == QEvent.Type.StatusTip:
            tip = e.tip()
            if tip:
                self.statusBar().showMessage(tip, self.STATUS_TIP_MS)
            else:
                self.statusBar().clearMessage()
            return True
        return super().event(e)

    def closeEvent(self, e):
        if self.busy.active:
            self.message(tr("Erst wenn die Dateien geschrieben sind"), 5000)
            e.ignore()
            return
        if self.panel.dirty and self.panel.tracks and not self._save_or_drop(self.panel.tracks):
            e.ignore()
            return
        self.save_state()
        super().closeEvent(e)

    def save_state(self) -> None:
        """Persist everything the user arranged; called on close, on quit and periodically."""
        config.save_columns(self.model.all_columns)
        self._save_sort()
        if not self.isMinimized():
            self.settings.setValue(geometry_key("window/geometry"), self.saveGeometry())
            self.settings.setValue("window/state", self.saveState(LAYOUT_VERSION))
            if self.panel_dock.isVisible() and not self.panel_dock.isFloating():
                self.settings.setValue("window/panel_width", self.panel_dock.width())
        self.settings.setValue("dirs/history", self.dir_history[:30])
        self.settings.sync()

    def _save_sort(self) -> None:
        m = self.model
        self.settings.setValue("filelist/sort", [f"{int(d)}\t{m.columns[c - 1].value}"
                                                 for c, d in m.sort_keys if 0 < c <= len(m.columns)])

    def _restore_sort(self) -> None:
        raw = self.settings.value("filelist/sort") or []
        if isinstance(raw, str):
            raw = [raw]
        values = [c.value for c in self.model.columns]
        keys = []
        for item in raw:
            d, _, value = str(item).partition("\t")
            if value in values:
                keys.append((values.index(value) + 1, d == "1"))
        self.model.sort_keys = keys

    # ------------------------------------------------------------------ status
    def _update_status(self):
        sel = self.view.selected_tracks() if hasattr(self, "view") else []
        rows = self.model.rows

        def seg(ts):
            secs = int(round(sum(t.data.info.length for t in ts)))
            h, rem = divmod(secs, 3600)
            return f"{h:02d}:{rem // 60:02d}:{rem % 60:02d} · {fmt_size(sum(t.size for t in ts))}"
        chosen = tr("{1} ausgewählt", len(sel)) if sel else ""
        self.status_sel.setText(f"{chosen} · {seg(sel)}" if sel else "")
        self.panel_count.setText(chosen)
        count = f"{len(rows)}/{len(self.model.all)}" if self.model.filter_text else str(len(rows))
        self.status_all.setText(f"{tr('{1} Dateien', count)} · {seg(rows)}")

    def message(self, text: str, timeout: int = 0):
        """Show ``text``; with ``timeout`` (ms) it goes away again. A newer message ends the
        timeout of an older one, so a message meant to stay is never cleared by it."""
        if getattr(self, "_message_timer", None) is None:
            self._message_timer = QTimer(self)
            self._message_timer.setSingleShot(True)
            self._message_timer.timeout.connect(lambda: self._show_message(""))
        self._message_timer.stop()
        self._show_message(text)
        if timeout:
            self._message_timer.start(timeout)

    def _show_message(self, text: str) -> None:
        self.status_msg.setText(text or tr("Bereit"))
        self.status_box.show_message(text)

    def _update_actions(self):
        has_sel = bool(self.view.selectionModel().hasSelection())
        for a in (self.act_remove, self.act_copy, self.act_remove_files, self.act_ttf,
                  self.act_numbers, self.act_moods, self.act_ext_tags, self.act_play,
                  self.act_cover_add, self.act_cover_fetch, self.act_lastfm,
                  self.act_auto_mb, self.act_by_sound):
            a.setEnabled(has_sel)
        for a in (self.act_auto_all, self.act_moods_all, self.act_ttf_all, self.act_auto_mb_all,
                  self.act_numbers_all, self.act_cover_fetch_all, self.act_lastfm_all):
            a.setEnabled(bool(self.model.rows))
        self.act_batch_summary.setEnabled(bool(self._last_batch))
        self.act_save.setEnabled(has_sel)
        selected = self.view.selected_tracks() if has_sel else []
        from ..websources import albumauto
        self.act_merge.setEnabled(len(albumauto.group_albums(selected)) > 1)
        self.act_split.setEnabled(any(getattr(t, "album_link", None) is not None for t in selected))
        self.act_undo.setEnabled(self.undo.can_undo())
        self.act_redo.setEnabled(self.undo.can_redo() or self.last_action is not None)
        self._hold_busy(selected)

    def _hold_busy(self, selected: list[Track]) -> None:
        """While files are written or renamed, those songs and whatever concerns the whole list
        wait; everything else stays usable (see busy.py)."""
        busy = getattr(self, "busy", None)
        active = busy is not None and busy.active
        # after a click on another song the panel shows the old ones until they are saved
        held = busy is not None and (busy.holds_any(selected) or busy.holds_any(self._panel_tracks))
        for a in (self.act_dir, self.act_add_dir, self.act_refresh, self.act_setup, self.act_cleanup):
            a.setEnabled(not active)
        self.act_paste.setEnabled(not held)
        if active:
            for a in (self.act_undo, self.act_redo, self.act_auto_all, self.act_moods_all, self.act_ttf_all,
                      self.act_auto_mb_all, self.act_numbers_all, self.act_cover_fetch_all, self.act_lastfm_all,
                      self.act_merge):
                a.setEnabled(False)
        if held:
            for a in (self.act_save, self.act_remove, self.act_remove_files, self.act_ttf, self.act_numbers,
                      self.act_moods, self.act_ext_tags, self.act_cover_add, self.act_cover_fetch, self.act_lastfm,
                      self.act_auto_mb, self.act_by_sound, self.act_split):
                a.setEnabled(False)
        for a in (self.act_last_source, self.act_last_source_quick):
            a.setEnabled(not held)
        self.panel.setEnabled(not held)

    def _held(self, tracks) -> bool:
        """True, with a message, if some of ``tracks`` are being written right now."""
        busy = getattr(self, "busy", None)
        if busy is None or not busy.holds_any(tracks):
            return False
        self.message(tr("Diese Songs werden gerade geschrieben – einen Moment"), 6000)
        return True

    # ------------------------------------------------------------------ loading
    def load_paths(self, paths: list[str], add: bool):
        if self.busy.active:
            self.message(tr("Erst wenn die Dateien geschrieben sind"), 5000)
            return
        paths = [os.path.abspath(p) for p in paths if p and os.path.exists(p)]
        if not paths:
            return
        if self.panel.dirty and self.panel.tracks and not self._save_or_drop(self.panel.tracks):
            return
        if not add:
            # Several folders dropped: the first one becomes the working directory.
            d = paths[0] if os.path.isdir(paths[0]) else os.path.dirname(paths[0])
            self._set_current_dir(d)
        if self._loader_thread is not None:
            self._loader.abort = True
            self._loader_thread.quit()
            self._loader_thread.wait()
        self.message(tr("Ordner wird gelesen"))
        self.progress.setValue(0)
        self.progress.show()
        self._loader = Loader(paths, self.opts.subfolders, add)
        th = QThread(self)
        self._loader.moveToThread(th)
        th.started.connect(self._loader.run)
        self._loader.progress.connect(self._load_progress)
        self._loader.finished.connect(self._load_finished)
        self._loader.finished.connect(th.quit)
        self._loader_thread = th
        th.start()

    def _set_current_dir(self, d: str):
        self.current_dir = d
        convert.working_dir = d
        if d in self.dir_history:
            self.dir_history.remove(d)
        self.dir_history.insert(0, d)
        self.panel.set_directories(d, self.dir_history)
        self.setWindowTitle(f"PsyTags  -  {d}")
        self.settings.setValue("dirs/history", self.dir_history[:30])

    def _load_progress(self, i, n):
        self.progress.setMaximum(n)
        self.progress.setValue(i)
        self.message(tr("Dateien laden … {1} von {2}", i, n))

    def _load_finished(self, tracks: list[Track], add: bool):
        self.progress.hide()
        self._loader_thread = None
        tracks = albumorder.loaded_order(tracks, self._loader.paths)
        if not add:
            self._auto_done.clear()
            self._mood_done.clear()
        if add:
            self.model.add_tracks(tracks)
        else:
            self.model.set_tracks(tracks)
        self.view.apply_widths()
        silent = sum(t.error == tags.no_sound_text() for t in tracks)
        self.message(tr("{1} Dateien ohne Ton, in der Liste rot; PsyTags schreibt keine Tags hinein", silent)
                     if silent else "", 15000)
        self._selection_changed()

    def choose_directory(self):
        d = QFileDialog.getExistingDirectory(self, tr("Ordner öffnen"), self.current_dir
                                             or os.path.expanduser("~"))
        if d:
            self.load_paths([d], False)

    def add_directory(self):
        d = QFileDialog.getExistingDirectory(self, tr("Ordner hinzufügen…"), self.current_dir
                                             or os.path.expanduser("~"))
        if d:
            self.load_paths([d], True)

    def refresh(self):
        sel = [t.path for t in self.view.selected_tracks()]
        # F5 reloads the working directory, even when the list is empty right now.
        if self.current_dir and os.path.isdir(self.current_dir):
            self.load_paths([self.current_dir], False)
        else:
            dirs = sorted({os.path.dirname(t.path) for t in self.model.all})
            if not dirs:
                return
            self.load_paths(dirs, False)
        QTimer.singleShot(400, lambda: self.view.select_tracks(
            [t for t in self.model.rows if t.path in sel]))

    # ------------------------------------------------------------------ selection
    def _selection_changed(self, *_):
        new, shown = self.view.selected_tracks(), self._panel_tracks
        same = [id(t) for t in new] == [id(t) for t in shown]
        if self.panel.dirty and shown and same:      # the list was sorted, say: the inputs stay
            self._panel_tracks = new
            self._update_status()
            self._update_actions()
            return
        if self.panel.dirty and shown and self.opts.save_on_selection_change:
            saved = self._save_or_drop(shown)
            if self._panel_tracks is not shown:      # the user went on while the files were written
                return
            if not saved:
                sm = self.view.selectionModel()      # stay where the inputs belong
                blocked = sm.blockSignals(True)
                self.view.select_tracks(shown, scroll=False)
                sm.blockSignals(blocked)
                self.view.viewport().update()
                return
            new = self.view.selected_tracks()
        self._panel_tracks = new
        self.panel.load(new)
        self._update_status()
        self._update_actions()

    def _cycle_focus(self, d: int):
        order = [self.panel, self.search, self.view]
        order = [w for w in order if w.isVisible()]
        fw = QApplication.focusWidget()
        idx = 0
        for i, w in enumerate(order):
            if fw is w or (fw is not None and w.isAncestorOf(fw)):
                idx = i
        nxt = order[(idx + d) % len(order)]
        if nxt is self.panel:
            self.panel.focus_first()
        else:
            nxt.setFocus()

    # ------------------------------------------------------------------ writing
    def _write(self, label: str, tracks: list[Track], mutate) -> int:
        """Apply ``mutate(track)`` to every track, save it, and record undo. The changes are
        made here; the files are written in threads beside the window (see busy.py)."""
        from . import busy
        if self._held(tracks):
            return 0
        # a write started by hand while a grouped run waits must not join its undo step
        grouped = self._group_rec is not None and self.busy.depth == self._group_depth
        rec = self._group_rec if grouped else Recorder(label)
        errors = []
        n = len(tracks)
        changed = []
        for t in tracks:
            rec.before(t)
            try:
                if mutate(t) is not False and t.modified:
                    changed.append(t)
            except Exception as e:
                log.exception("Cannot change %s", t.path)
                t.revert()
                errors.append(f"{t.filename}: {e}")
        opts = self.opts
        stopped = 0
        waiting = {}                            # files left to the drive get an undo step of their own

        def late(t: Track, e: BaseException | None) -> None:
            if e is not None:
                t.revert()
            self._finish_late(t, e, waiting[id(t)])
        for t, e in self.busy.each(tr("Tags schreiben"), changed,
                                   lambda t: t.save(opts.id3_version, opts.write_id3v1, opts.keep_mtime),
                                   workers=SAVE_WORKERS, tracks=tracks, late=late):
            if e is None:
                continue
            if isinstance(e, busy.Stopped):
                t.revert()
                stopped += 1
                continue
            if isinstance(e, busy.NoAnswer):
                log.warning("No answer while writing %s", t.path)          # may still be written
                waiting[id(t)] = rec.split(t)
            else:
                log.error("Cannot write %s", t.path, exc_info=e)
                t.revert()
            errors.append(f"{t.filename}: {e}")
        if not grouped:
            self.undo.push(rec.finish())
        self.model.refresh_tracks(tracks)
        self.message(tr("Abgebrochen: {1} Dateien nicht geschrieben", stopped) if stopped else "", 10000)
        if errors and grouped:
            rec.errors += errors
            self._group_errors = rec.errors
        elif errors:
            QMessageBox.warning(self, tr("Fehler"), "\n".join(errors[:30]))
        self._update_actions()
        return n - len(errors) - stopped

    def _finish_late(self, track: Track, error: BaseException | None, rec: Recorder) -> None:
        """The drive is done with a file that a stopped run had left to it."""
        if error is not None:
            log.warning("Cannot finish %s: %s", track.path, error)
            self.message(f"{track.filename}: {error}", 10000)
        self.undo.push(rec.finish())
        self.model.refresh_tracks([track])

    @contextlib.contextmanager
    def _undo_group(self, label: str):
        """All writes inside form one undo step; write errors are collected, not shown. Afterwards
        ``_group_errors`` holds those of this group. A group started by hand while another one
        waits for its files is a step of its own."""
        outer = self._group_rec, getattr(self, "_group_depth", 0)
        rec = self._group_rec = Recorder(label)
        self._group_errors = rec.errors
        self._group_depth = self.busy.depth if getattr(self, "busy", None) is not None else 0
        try:
            yield
        finally:
            self._group_rec, self._group_depth = outer
            self._group_errors = rec.errors
            self.undo.push(rec.finish())
            self._update_actions()

    def _write_panel(self, tracks: list[Track], with_preset: bool = False) -> bool:
        """Write the panel inputs to ``tracks``. Returns False if a file failed or the run was
        stopped; the inputs then stay dirty so they are not lost. While the files are written
        the panel may move on to other songs and take new inputs."""
        from ..websources import albummatch
        pending = self.panel.pending(with_preset)
        covers = self.panel.cover.covers if self.panel.covers_dirty else None

        def apply(t: Track):
            for name, value in pending.items():
                t.set(name, value or "")
            if pending.get("COMMENT"):
                self.panel.mark_own_comment(t)
            if with_preset and pending.get("COMMENT", "") is None:
                albummatch.drop_comments(t)
            if covers is not None:
                t.data.covers = list(covers)
        shown, taken = self.panel.tracks, self.panel.take_inputs()
        ok = self._write(tr("Tag speichern"), tracks, apply) == len(tracks)
        if not ok and self.panel.tracks is shown:
            self.panel.give_back(taken)
        return ok

    def _show_written(self, tracks: list[Track]) -> None:
        """Load the panel again if it shows one of the songs just written. Words typed meanwhile
        for other songs stay."""
        written = {id(t) for t in tracks}
        selected = self.view.selected_tracks()
        if any(id(t) in written for t in selected):
            self.panel.load(selected)

    def _save_or_drop(self, tracks: list[Track]) -> bool:
        """Save the panel inputs before the panel shows something else. True if it
        may go on: saved, or the user chose to drop the inputs after a failure."""
        with self._undo_group(tr("Tag speichern")):
            ok = self._write_panel(tracks)
        if ok:
            return True
        answer = QMessageBox.question(
            self, tr("Fehler"),
            tr("Die Eingaben ließen sich nicht speichern:") + "\n\n"
            + "\n".join(self._group_errors[:10] or [tr("abgebrochen")]) + "\n\n" + tr("Eingaben verwerfen?"),
            QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel)
        return answer == QMessageBox.StandardButton.Discard

    def save_by_user(self):
        """Ctrl+S or Enter: everything the panel shows, also the comment that starts out blank."""
        self.save_tags(True)

    def save_tags(self, with_preset: bool = False):
        tracks = self.view.selected_tracks()
        if not tracks:
            return
        if self._write_panel(tracks, with_preset):
            self._show_written(tracks)
            self.message(tr("Tag-Informationen gespeichert"), 3000)

    def remove_tags(self):
        tracks = self.view.selected_tracks()
        if not tracks:
            return
        if QMessageBox.question(self, "PsyTags", tr("Alle Tags aus {1} Dateien löschen?",
                                                   len(tracks))) != QMessageBox.StandardButton.Yes:
            return
        rec = Recorder(tr("Tag entfernen"))
        for t in tracks:
            rec.before(t)
            try:
                t.remove_tags()
            except Exception as e:
                QMessageBox.warning(self, tr("Fehler"), f"{t.filename}: {e}")
        self.undo.push(rec.finish())
        self.model.refresh_tracks(tracks)
        self.panel.load(tracks)
        self._update_actions()

    def _list_edited(self, t: Track, name: str, old: str, new: str):
        if name in ("_FILENAME_EXT", "_FILENAME"):
            if name == "_FILENAME":
                new = new + os.path.splitext(t.path)[1]
            self._rename([(t, os.path.join(t.folder, new))], tr("Umbenennen"))
            return
        self._write(tr("Bearbeiten"), [t], lambda tr_: tr_.set(name, new))
        self._show_written([t])

    # ------------------------------------------------------------------ undo
    def _run_undo(self, fn):
        ops = self.undo.undo_ops if fn == self.undo.undo else self.undo.redo_ops
        op = ops[-1] if ops else None
        tracks = [c.track for c in op.changes] if op else []
        if self._held(tracks):
            return
        label = tr("Rückgängig machen") if fn == self.undo.undo else tr("Wiederherstellen")
        try:
            self.busy.call(label, lambda: fn(self.opts), tracks=tracks)
        except Exception as e:
            QMessageBox.warning(self, tr("Fehler"), str(e))
        if op:
            self.model.refresh_tracks(tracks)
            self._show_written(tracks)

    def do_undo(self):
        self._run_undo(self.undo.undo)
        self._update_actions()

    def do_redo(self):
        if self.undo.can_redo():
            self._run_undo(self.undo.redo)
        elif self.last_action is not None:
            self.last_action()
        self._update_actions()

    # ------------------------------------------------------------------ clipboard
    def _text_focus(self):
        fw = QApplication.focusWidget()
        from PySide6.QtWidgets import QLineEdit, QTextEdit, QPlainTextEdit
        if isinstance(fw, (QLineEdit, QTextEdit, QPlainTextEdit)):
            return fw
        return None

    def copy(self):
        w = self._text_focus()
        if w is not None:
            w.copy()
            return
        tracks = self.view.selected_tracks()
        if not tracks:
            return
        self.tag_clipboard = [(copy.deepcopy(t.data.fields), list(t.data.covers)) for t in tracks]
        self.message(tr("Tag von {1} Datei(en) kopiert", len(tracks)), 3000)

    def paste(self):
        w = self._text_focus()
        if w is not None:
            w.paste()
            return
        tracks = self.view.selected_tracks()
        if not tracks or not self.tag_clipboard:
            return
        clip = self.tag_clipboard

        def apply(t, i=[0]):
            fields, covers = clip[min(i[0], len(clip) - 1)] if len(clip) > 1 else clip[0]
            i[0] += 1
            t.data.fields = copy.deepcopy(fields)
            t.data.covers = list(covers)
        self._write(tr("Einfügen"), tracks, apply)
        self._show_written(tracks)

    # ------------------------------------------------------------------ converters
    def _rename(self, pairs: list[tuple[Track, str]], label: str, remove_old_albums: bool = False,
                rip_files: bool = False):
        from ..websources import albumauto
        from . import busy
        if self._held([t for t, _new in pairs]):
            return
        rec = Recorder(label)
        errors = []
        moves = []
        discs = albumauto.numbered_discs(list(self.model.rows) + [t for t, _new in pairs])    # before they move
        for t, _new in pairs:
            rec.before(t)
        olds = {id(t): t.path for t, _new in pairs}
        stopped = 0
        waiting = {}                            # files left to the drive get an undo step of their own
        # one after the other: two songs may want the same name or create the same folder
        for (t, _new), e in self.busy.each(tr("Umbenennen"), pairs, lambda pair: convert.rename(*pair),
                                           name=lambda pair: pair[0].filename, tracks=[t for t, _n in pairs],
                                           track=lambda pair: pair[0],
                                           late=lambda pair, e: self._finish_late(pair[0], e, waiting[id(pair[0])])):
            if e is None:
                moves.append((olds[id(t)], t.path))
            elif isinstance(e, busy.Stopped):
                stopped += 1
            else:
                log.warning("Cannot rename %s: %s", olds[id(t)], e)
                if isinstance(e, busy.NoAnswer):
                    waiting[id(t)] = rec.split(t)
                errors.append(f"{t.filename}: {e}")
        self.undo.push(rec.finish())
        self.model.refresh_tracks([t for t, _ in pairs])
        if stopped:
            self.message(tr("Abgebrochen: {1} Dateien nicht umbenannt", stopped), 10000)
        if errors:
            QMessageBox.warning(self, tr("Fehler"), "\n".join(errors[:30]))
        if waiting:                             # a file is still on its way: the folders stay as they are
            self._update_actions()
            return

        def tidy():
            convert.fix_folder_case(moves)
            if rip_files:                         # before the clean-up, which would take them along
                convert.carry_rip_files(moves)
        self.busy.call(tr("Ordner anpassen"), tidy)
        if remove_old_albums:
            self._trash_old_albums(moves, discs)
        self._update_actions()

    def _trash_old_albums(self, moves: list[tuple[str, str]], discs=frozenset()) -> None:
        """The albums now live in their new folders: the old ones, with whatever is left in them
        (images, cue sheets, ...), go to the recycle bin."""
        stop = getattr(self, "current_dir", "") or ""
        fallbacks = len(trash.used_fallback)

        def clean():
            leftovers = convert.emptied_album_folders(moves, discs) + convert.leftovers_in_renamed_albums(moves, discs)
            removed = convert.remove_empty_folders(leftovers, stop)
            leftovers = [f for f in leftovers if f not in removed and os.path.exists(f)]
            failed = [f for f in leftovers if not trash.discard(f)]
            # trashing a folder's last leftovers can leave it and its parents empty
            parents = {os.path.dirname(f) for f in leftovers if f not in failed}
            parents |= {os.path.dirname(old) for old, _new in moves}
            convert.remove_empty_folders(sorted(parents, key=len, reverse=True), stop)
            return leftovers + removed, failed
        leftovers, failed = self.busy.call(tr("Alte Ordner aufräumen"), clean)
        if len(leftovers) > len(failed):
            text = tr("{1} alte Ordner oder Dateien in den Papierkorb verschoben", len(leftovers) - len(failed))
            if len(trash.used_fallback) > fallbacks:
                text += " · " + tr("Kein Papierkorb auf dem Laufwerk, abgelegt in {1}", trash.used_fallback[-1])
            self.message(text, 12000)
        if failed:
            QMessageBox.warning(self, tr("Fehler"), tr("Diese Ordner konnten nicht entfernt werden:\n{1}", "\n".join(failed)))

    def _write_cue_sheets(self, tracks: list[Track]) -> None:
        """A cue sheet from the tags for every renamed album that has none."""
        from .. import cuesheet
        from ..websources import albumauto
        written = self.busy.call(tr("CUE-Sheets anlegen"), lambda: cuesheet.write_missing(albumauto.group_albums(tracks)))
        if written:
            self.message(tr("{1} CUE-Sheets angelegt", len(written)), 8000)

    def _write_cover_files(self, tracks: list[Track]) -> None:
        """The cover as cover.jpg in every album folder that has no image file yet."""
        from .. import coverfile
        written = self.busy.call(tr("Cover ablegen"), lambda: coverfile.write_album_covers(tracks))
        if written:
            self.message(tr("{1} Cover als Bilddatei abgelegt", len(written)), 8000)

    # ------------------------------------------------------------------ actions
    # ------------------------------------------------------------------ tag sources
    def _fill_sources_menu(self):
        m = self.sources_menu
        m.clear()
        self._add_source_entries(m.addMenu(tr("&Manuell suchen")))
        self._add_cover_entries(m.addMenu(tr("Cover &holen")))
        m.addSeparator()
        for a in (self.act_moods, self.act_moods_all, self.act_auto_mb, self.act_by_sound, self.act_auto_mb_all,
                  self.act_auto_all, self.act_batch_summary):
            m.addAction(a)
        m.addSeparator()
        m.addAction(self.act_lastfm)
        m.addAction(self.act_lastfm_all)

    def _cover_min_size(self) -> int:
        try:
            return int(self.settings.value("tagsources/cover_min_size", 1000))
        except (TypeError, ValueError):
            return 1000

    def _cover_big_enough(self, data: bytes | None, label: str, ask: bool = False) -> bool:
        """False (with a status message) if a downloaded cover is below the minimum size.
        With ``ask`` the user may take it anyway."""
        if not data:
            return False
        from PySide6.QtGui import QImage
        img = QImage.fromData(data)
        n = self._cover_min_size()
        if img.isNull() or (img.width() >= n and img.height() >= n):
            return True
        if ask and QMessageBox.question(
                self, label, tr("Das Cover von {1} ist nur {2}x{3} groß (Mindestgröße {4}). "
                                "Trotzdem übernehmen?", label, img.width(), img.height(), n)) \
                == QMessageBox.StandardButton.Yes:
            return True
        self.message(tr("Cover von {1} zu klein ({2}x{3}, mindestens {4}) – nicht übernommen",
                        label, img.width(), img.height(), n), 8000)
        return False

    def _cover_fetch_entries(self) -> list[tuple[str, str]]:
        """(command, menu text) for the cover context menu."""
        if not self.view.selected_tracks():
            return []
        from ..websources import coverart
        out = [("fetch_mb", tr("Cover von {1} laden", coverart.NAME))]
        out += [(f"provider:{s.name}", tr("Cover von {1} laden", s.name))
                for s in self._cover_sources() if hasattr(s, "name")]
        return out + [("", ""), ("cov", tr("Cover auf COV wählen …"))]

    def cover_step_choices(self) -> list[tuple[str, str]]:
        """(key, text) for the source field of the Cover step: all in their order, or one."""
        from ..websources import coverart
        out = [("", tr("Alle der Reihe nach")), ("fetch_mb", coverart.NAME)]
        return out + [(f"provider:{s.name}", s.name) for s in self._cover_sources() if hasattr(s, "name")]

    def tag_step_choices(self) -> list[tuple[str, str]]:
        """(key, text) for the source field of the Tags step: the sources that are on and set up."""
        return [(n, n) for n in tagorder.ready()] or [(tagorder.MUSICBRAINZ, tagorder.MUSICBRAINZ)]

    def tag_step_key(self) -> str:
        return self.tag_step_choices()[0][0]

    def set_tag_step_key(self, key: str) -> None:
        tagorder.put_first(key)

    def cover_step_key(self) -> str:
        return str(config.settings().value(COVER_STEP_KEY, "") or "")

    def set_cover_step_key(self, key: str) -> None:
        config.settings().setValue(COVER_STEP_KEY, key)

    def cover_step_source(self):
        """The source the Cover step takes: None for all in their order, "fetch_mb" or a
        provider. A provider that is gone or switched off falls back to all."""
        key = self.cover_step_key()
        if key == "fetch_mb":
            return key
        if key.startswith("provider:"):
            return next((s for s in self._cover_sources() if getattr(s, "name", "") == key[9:]), None)
        return None

    def fetch_archive_cover(self, tracks, ask: bool = True,
                            ids: tuple[str, str] | None = None, keep: bool = False) -> str:
        """Front cover of one album from the Cover Art Archive; replaces the front cover.
        ``ask``: the user may take a too small cover anyway. ``ids`` (release, release group)
        default to the tags of the files. Returns "" if it worked, otherwise what went wrong."""
        from ..websources import coverart
        from ..websources import http as wshttp
        first = lambda name: (tracks[0].get(name) or [""])[0]
        release, group = ids or (first("MUSICBRAINZ_ALBUMID"), first("MUSICBRAINZ_RELEASEGROUPID"))
        if not (release or group):
            return tr("Keine MusicBrainz-ID")
        label = coverart.NAME
        try:
            data = self._background(tr("Cover von {1} laden", label), lambda: coverart.fetch_front(release, group))
        except wshttp.ServerError:
            return tr("{1} antwortet gerade nicht", label)
        except wshttp.FetchError as e:
            return problems.plain(e)
        if not data:
            return tr("Kein Cover bei {1} gefunden", label)
        return _store_front_cover(self, tracks, data, label, ask, keep)

    def _cover_sources(self) -> list:
        """The sources that are switched on, in order. Files are read anew, a bad one is reported once."""
        from ..websources import coverprovider
        providers, problems = coverprovider.discover()
        new = [p for p in problems if p not in self._provider_problems]
        if new:
            self._provider_problems.update(new)
            self.message(new[0], 10000)
        return coverprovider.active(providers)

    def fetch_cover_chain(self, tracks, ask: bool = True, ids: tuple[str, str] | None = None,
                          pick: bool = False, keep: bool = False) -> str:
        """The sources in their order until one delivers. ``pick``: a provider without a certain
        match shows its results. ``keep``: files that have a cover keep it.
        Returns "" if a cover was written, otherwise why not."""
        from ..websources import coverprovider
        reasons = []
        for source in self._cover_sources():
            if source == coverprovider.ARCHIVE:
                reason = self.fetch_archive_cover(tracks, ask, ids, keep=keep)
            else:
                reason = self.fetch_provider_cover(source, tracks, ask, pick, keep=keep)
            if not reason or reason == tr("Abgebrochen"):
                return reason
            reasons.append(reason)
        return "; ".join(reasons) or tr("Keine Cover-Quelle eingeschaltet")

    def fetch_provider_cover(self, provider, tracks, ask: bool = True, pick: bool = False, keep: bool = False) -> str:
        """Front cover of one album from a cover provider. Only a certain match is taken
        without asking; with ``pick`` the user chooses from the results otherwise.
        Returns "" if a cover was written, otherwise why not."""
        from types import SimpleNamespace
        from ..websources import coverfetch, coverprovider
        from ..websources import http as wshttp
        from .dialogs.tagsources import ResultsDialog
        first = lambda name: (tracks[0].get(name) or [""])[0]
        album, artist = first("ALBUM"), first("ALBUMARTIST") or first("ARTIST")
        name = provider.name
        wait = self._waiting if ask or pick else self._background
        try:
            rows = wait(tr("Cover-Suche bei {1}", name), lambda: coverprovider.search(provider, artist, album))
            if not rows:
                return tr("Kein Cover bei {1} gefunden", name)
            best = coverfetch.confident(coverfetch.rank(rows, album, artist, len(tracks)))
            row = best.row if best else None
            if row is None:
                if not pick:
                    return tr("Kein sicherer Treffer bei {1}", name)
                d = ResultsDialog(SimpleNamespace(name=name, index_columns=["Album", "Artist", "Tracks"]), rows, self)
                d.set_heading(tr("Cover von {1}", name), tr("Bitte das passende Album wählen"))
                row = d.selected() if d.exec() == 1 else None
                if row is None:
                    return tr("Abgebrochen")
            data = wait(tr("Cover von {1} laden", name), lambda: coverprovider.image(provider, row))
        except _Canceled:
            return tr("Abgebrochen")
        except (wshttp.FetchError, coverprovider.ProviderError) as e:
            return problems.plain(e)
        return _store_front_cover(self, tracks, data, name, ask, keep)

    def _waiting(self, label: str, fn):
        """Like _background, but with a visible window and Cancel; the answer of a call
        that was left behind is dropped. Raises _Canceled."""
        from PySide6.QtCore import QEventLoop
        box: dict = {}

        def work():
            try:
                box["v"] = fn()
            except Exception as e:      # reported in the UI thread
                box["e"] = e
        th = threading.Thread(target=work, daemon=True)
        th.start()
        dlg = _StayingProgress(label, 1, self)
        dlg.setWindowTitle("PsyTags")
        dlg.follow_activity()
        dlg.count_label.hide()
        dlg.bar.setRange(0, 0)                  # no steps to count
        try:
            while th.is_alive() and not dlg.stop.is_set():
                QApplication.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 50)
                th.join(0.02)
            canceled = dlg.stop.is_set()
        finally:
            dlg.finish()
        if canceled:
            raise _Canceled()
        if "e" in box:
            raise box["e"]
        return box.get("v")

    def _fetch_album_cover(self, album, source, several: bool) -> str:
        """The cover of one album: from all sources in their order (``source`` None), from the
        Cover Art Archive ("fetch_mb") or from one provider. Several albums never open a dialog."""
        if source is None:
            return self.fetch_cover_chain(album, ask=not several)
        if source == "fetch_mb":
            return self.fetch_cover_from_source(album, manual=not several, interactive=not several) or ""
        return self.fetch_provider_cover(source, album, not several, not several)

    def fetch_covers(self, tracks=None, source=None) -> None:
        """Cover step: every selected album (or each of ``tracks``) on its own, several ones in a
        progress window. ``source``: only this one (see _fetch_album_cover)."""
        from ..websources import albumauto
        tracks = self.view.selected_tracks() if tracks is None else tracks
        if not tracks:
            return
        albums = albumauto.group_albums(tracks)
        several = len(albums) > 1
        dlg = None
        if several:
            dlg = _StayingProgress(tr("Cover holen …"), len(albums), self)
            dlg.setWindowTitle("PsyTags")
            dlg.follow_activity()
        results = []
        try:
            with self._undo_group(tr("Cover holen")):
                for i, album in enumerate(albums):
                    if dlg:
                        if dlg.stop.is_set():
                            break
                        dlg.setLabelText(albumauto.album_title(album))
                        dlg.setValue(i)
                    results.append(self._fetch_album_cover(album, source, several))
        finally:
            if dlg:
                dlg.finish()
        failed = [r for r in results if r]
        if not several and not failed and source is not None:
            return                      # the source's own message (size of the cover) stays
        if not several and failed:
            self.message(failed[0], 8000)
        elif failed:
            self.message(tr("{1} von {2} Alben ohne Cover", len(failed), len(results)), 8000)
        else:
            self.message(tr("Cover geladen: {1}", len(results)), 6000)

    def fetch_cov_covers(self, tracks=None) -> None:
        """Covers picked by hand on COV, one album after the other. Never part of an automatic
        run: COV only allows a cover the user clicks."""
        from ..websources import albumauto
        tracks = self.view.selected_tracks() if tracks is None else tracks
        if not tracks:
            return
        albums = albumauto.group_albums(tracks)
        taken = []
        with self._undo_group(tr("Cover holen")):
            for i, album in enumerate(albums):
                result = self._pick_on_cov(album, i, len(albums))
                if result is None:
                    break
                taken.append(result)
        if len(albums) > 1:
            self.message(tr("Cover von COV: {1} von {2} Alben", len(taken), len(albums)), 6000)
        elif not taken:
            self.message(tr("Abgebrochen"), 4000)

    def _pick_on_cov(self, album, index: int, total: int) -> str | None:
        """Open COV for one album and take the cover the user clicks there. Returns what was
        taken (for the message), None if the user canceled or closed the tab."""
        import html
        import queue
        from PySide6.QtCore import QEventLoop
        from PySide6.QtGui import QImage
        from ..websources import cov
        first = lambda name: (album[0].get(name) or [""])[0]
        title, artist = first("ALBUM"), first("ALBUMARTIST") or first("ARTIST")
        bridge = cov.Bridge()
        port = bridge.start()
        dlg = _StayingProgress(tr("Cover auf COV wählen"), 1, self)
        dlg.setWindowTitle("PsyTags")
        dlg.bar.setRange(0, 0)                  # waiting for the user, nothing to count
        if total > 1:
            dlg.count_label.setText(tr("{1} von {2}", index + 1, total))
        else:
            dlg.count_label.hide()
        dlg.hint_label.setTextFormat(Qt.TextFormat.RichText)
        dlg.hint_label.setOpenExternalLinks(True)
        site = f'<a href="{cov.SITE}">{cov.SITE.split("//")[1]}</a>'
        dlg.set_hint(html.escape(tr("Der Browser zeigt die Treffer für „{1}“ von {2}. "
                                    "Ein Klick auf ein Cover übernimmt es.", title, artist))
                     + "<br>" + tr("Cover-Suche von COV · {1}", site))
        QDesktopServices.openUrl(QUrl(cov.site_url(
            artist, title, port, tr("PsyTags: Ein Klick auf ein Cover übernimmt es für „{1}“", title))))
        smallest = self._cover_min_size()
        try:
            while not dlg.stop.is_set() and not bridge.tab_closed():
                QApplication.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 50)
                try:
                    pick = bridge.picks.get(timeout=0.03)
                except queue.Empty:
                    continue
                image = QImage.fromData(pick.data)
                if image.isNull():
                    pick.reply(tr("Kein lesbares Bild"))
                    continue
                if image.width() < smallest or image.height() < smallest:
                    pick.reply(tr("Cover zu klein ({1}x{2}, mindestens {3})",
                                  image.width(), image.height(), smallest))
                    continue
                reason = _store_front_cover(self, album, pick.data, cov.NAME, ask=False)
                pick.reply(reason or None)
                if not reason:
                    where = f"{cov.NAME} ({pick.source})" if pick.source else cov.NAME
                    self.message(tr("Cover von {1}: {2}x{3}", where, image.width(), image.height()), 6000)
                    return where
            return None
        finally:
            dlg.finish()
            bridge.stop()

    def fetch_cover_from_source(self, tracks, manual: bool = False,
                                interactive: bool = True) -> str | None:
        """Cover-only fetch from MusicBrainz; replaces the front cover.
        ``manual``: started by the user, so a too small cover may be taken after asking.
        Without ``interactive`` no dialog opens. Returns None if it did not run, "" if it
        worked, otherwise what went wrong."""
        from ..websources import coverart, coverfetch, musicbrainz
        from ..websources import http as wshttp
        from .dialogs.tagsources import ResultsDialog
        if not tracks:
            return None
        src = musicbrainz.Source()
        label = coverart.NAME
        try:
            rows, matches = self._background(tr("Cover-Suche bei {1}", label),
                                             lambda: coverfetch.search(src, tracks))
        except wshttp.FetchError as e:
            if interactive:
                problems.show(self, label, e)
            return problems.plain(e)
        # the release the files were tagged from, then every confident match: one of them may
        # have no artwork (MusicBrainz) while another release of the album has a cover
        exact = coverfetch.release_row(rows, (tracks[0].get("MUSICBRAINZ_ALBUMID") or [""])[0])
        auto = coverfetch.candidates(matches, exact)
        try:
            found = self._background(tr("Cover von {1} laden", label),
                                     lambda: coverfetch.first_cover(src, auto)) if auto else None
        except (wshttp.FetchError, OSError) as e:
            if interactive:
                problems.show(self, label, e)
            return problems.plain(e)
        if found is None and not interactive:
            return tr("Kein sicherer Treffer bei {1}", label)
        if found is None:                           # let the user pick among the other releases
            tried = {id(r) for r in auto}
            ranked = [m.row for m in matches]
            rest = [r for r in ranked + [r for r in rows if r not in ranked] if id(r) not in tried]
            if not rest:
                self.message(tr("Kein Cover bei {1} gefunden", label), 5000)
                return tr("Kein Cover bei {1} gefunden", label)
            d = ResultsDialog(src, rest, self)
            d.set_heading(tr("Cover von {1}", label), tr("Bitte das passende Album wählen"))
            if d.exec() != 1 or d.selected() is None:
                return tr("Abgebrochen")
            row = d.selected()
            try:
                got = self._background(tr("Cover von {1} laden", label),
                                       lambda: coverfetch.fetch_cover(src, row))
            except (wshttp.FetchError, OSError) as e:
                problems.show(self, label, e)
                return problems.plain(e)
            if not got:
                self.message(tr("Kein Cover bei {1} gefunden", label), 5000)
                return tr("Kein Cover bei {1} gefunden", label)
        else:
            got = found[1]
        data, mime = got
        if not self._cover_big_enough(data, label, ask=manual):
            return tr("Cover von {1} zu klein", label)  # the tag source's cover stays as fallback
        new = tags.Cover(data, mime, 3, label)

        def apply(t):
            t.data.covers = [new] + [c for c in t.data.covers if c.type != 3]
        self._write(tr("Cover von {1}", label), tracks, apply)
        self._show_written(tracks)
        from PySide6.QtGui import QImage
        img = QImage.fromData(data)
        self.message(tr("Cover von {1}: {2}x{3}", label, img.width(), img.height()), 6000)
        return ""

    def _add_source_entries(self, m: QMenu) -> None:
        selected = bool(self.view.selected_tracks())
        a = m.addAction("MusicBrainz …", lambda _=False: self.run_source())
        a.setEnabled(selected)
        from ..websources import apple, discogs
        for source, missing in ((discogs.from_settings(), tr("Discogs (kein Token eingetragen)")),):
            if source is None:
                m.addAction(missing).setEnabled(False)
            else:
                m.addAction(f"{source.name} …", lambda _=False, s=source: self.run_source(src=s)).setEnabled(selected)
        # after the others: asked by hand only, for albums they do not know
        m.addAction(f"{apple.NAME} …", lambda _=False: self.run_source(src=apple.Source())).setEnabled(selected)
        m.addSeparator()
        m.addAction(tr("Titelliste einfügen …"), lambda _=False: self.paste_track_list()).setEnabled(selected)

    def _add_cover_entries(self, m: QMenu) -> None:
        """The cover sources: all in their order, or one of them."""
        m.addAction(tr("Alle Quellen der Reihe nach"), lambda: self.fetch_covers()).setEnabled(bool(self.view.selected_tracks()))
        m.addSeparator()
        for cmd, text in self._cover_fetch_entries():
            if not cmd:
                m.addSeparator()
                continue
            m.addAction(text, lambda _=False, cmd=cmd: self._cover_command(cmd))

    def _background(self, label: str, fn):
        """Run fn in a worker thread while keeping the UI responsive."""
        import threading
        from PySide6.QtCore import QEventLoop
        box: dict = {}

        def work():
            try:
                box["v"] = fn()
            except Exception as e:      # reported in the UI thread
                box["e"] = e
        th = threading.Thread(target=work, daemon=True)
        th.start()
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        self.message(label)
        try:
            with self.busy.region(self.view.selected_tracks()):
                while th.is_alive():
                    QApplication.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 50)
                    th.join(0.02)
        finally:
            QApplication.restoreOverrideCursor()
            self.message("")
        if "e" in box:
            raise box["e"]
        return box.get("v")

    def run_source(self, quick: bool = False, note: str = "", src=None):
        """Search a tag source by hand, MusicBrainz unless ``src`` says otherwise:
        search form, result list, adjust dialog."""
        from ..websources import albumauto, musicbrainz
        from ..websources import http as wshttp
        from .dialogs.tagsources import AdjustDialog, ResultsDialog, SearchDialog
        tracks = self.view.selected_tracks()
        if not tracks:
            return
        src = src or musicbrainz.Source()
        name = src.name
        values = src.prefill(tracks)
        rows: list = []
        row = None
        stage = "search"
        while True:
            if stage == "search":
                if not quick:
                    d = SearchDialog(src, values, self)
                    if not d.exec():
                        return
                    values = d.values()
                quick = False
                try:
                    rows = self._background(tr("Suche bei {1}", name),
                                            lambda: src.search(values))
                except wshttp.FetchError as e:
                    if problems.show(self, name, e, retry=True):
                        continue
                    return
                if values == src.prefill(tracks) and albumauto.needs_second_search(rows, tracks):
                    # e.g. "Album (Bonus Tracks Edition)" when the database only knows "Album"
                    for second in albumauto.fallback_searches(src, tracks):
                        try:
                            more = self._background(tr("Suche bei {1}", name),
                                                    lambda: src.search(second))
                        except wshttp.FetchError:
                            more = []
                        if more:
                            rows, values = more, second
                            break
                if not rows:
                    if QMessageBox.information(
                            self, name, tr("Keine Treffer."),
                            QMessageBox.StandardButton.Retry | QMessageBox.StandardButton.Cancel) \
                            == QMessageBox.StandardButton.Retry:
                        continue
                    return
                rows = albumauto.digital_first(rows, len(tracks), self.opts.prefer_digital,
                                               albumauto.tag_total(tracks))
                stage = "results"
            if stage == "results":
                d = ResultsDialog(src, rows, self)
                if note:
                    d.add_note(note)
                r = d.exec()
                if r == 2:
                    stage = "search"
                    continue
                if not r:
                    return
                row = d.selected()
                stage = "album"
            if stage == "album":
                try:
                    whole = self._background(tr("Album von {1} laden", name), lambda: src.album(row))
                    album = albumauto.for_files(whole, len(tracks))
                    cover = None
                    if album.cover_url:
                        try:
                            cover = self._background(tr("Cover laden"), lambda: src.cover(album))
                        except Exception:
                            cover = None
                except wshttp.FetchError as e:
                    if problems.show(self, name, e, retry=True):
                        continue
                    return
                d = AdjustDialog(album, self.view.selected_tracks() or tracks, cover, self, whole=whole)
                r = d.exec()
                if r == 2:
                    stage = "results"
                    continue
                if not r:
                    return
                return _import_adjusted(self, name, d, cover)

    def paste_track_list(self):
        """Tags from a track list the user copied, for albums no source knows; nothing is fetched."""
        from ..websources import albumauto
        from .dialogs.pastelist import PasteListDialog
        from .dialogs.tagsources import AdjustDialog
        tracks = self.view.selected_tracks()
        if not tracks:
            return
        paste = PasteListDialog(tracks, self)
        while paste.exec():
            album = paste.album()
            d = AdjustDialog(albumauto.for_files(album, len(tracks)), self.view.selected_tracks() or tracks, None, self,
                             whole=album)
            r = d.exec()
            if r == 2:                              # back to the text
                continue
            if r:
                _import_adjusted(self, tr("Titelliste"), d)
            return

    # ------------------------------------------------------------------ views
    def _fill_columns_menu(self):
        m = self.columns_menu
        m.clear()
        for c in self.model.all_columns:
            a = m.addAction(tr(c.name).replace("&", ""))
            a.setCheckable(True)
            a.setChecked(c.enabled)
            a.toggled.connect(lambda on, c=c: self._toggle_column(c, on))
        m.addSeparator()
        m.addAction(self.act_customize_cols)

    def _toggle_column(self, c, on):
        self.view.store_widths()
        c.enabled = on
        self.model.set_columns(self.model.all_columns)
        self.view.apply_widths()
        config.save_columns(self.model.all_columns)

    def customize_columns(self):
        from .dialogs.options import ColumnsDialog
        self.view.store_widths()
        d = ColumnsDialog(self.model.all_columns, self)
        if d.exec():
            config.save_columns(d.columns)
            self.model.set_columns(d.columns)
            self.view.apply_widths()

    def _lastfm_enabled(self) -> bool:
        return self.settings.value("lastfm/enabled", "false") in (True, "true")

    def _rebuild_panel(self):
        """Tag Panel from usrfields.ini; Genres and Moods always close it with full-width rows."""
        fields = [f for f in config.load_panel() if f.value.upper() not in _FIXED_PANEL_FIELDS]
        fields += [config.PanelField(tr("Genres"), "GENRE", size=12, version=1),
                   config.PanelField(tr("Moods"), "MOOD", size=12, version=1)]
        self.panel.build(fields, config.load_custom_values())
        self.panel.set_directories(self.current_dir, self.dir_history)

    def lastfm_settings(self):
        self._open_options("lastfm")

    def start_lastfm(self, tracks, interactive: bool = True):
        """Start the Last.fm lookup in the background (one request set per album).
        Returns a job for finish_lastfm(), or None."""
        import concurrent.futures
        from ..websources import lastfm
        key = lastfm.key(self.settings.value("lastfm/api_key", ""))
        if not tracks:
            return None
        if not key:
            if interactive:
                QMessageBox.information(self, "Last.fm", tr("Bitte zuerst einen Last.fm-API-Key eintragen."))
                self.lastfm_settings()
            return None
        albums: dict[tuple[str, str], list[Track]] = {}
        for t in tracks:
            artist = (t.get("ALBUMARTIST") or t.get("ARTIST") or [""])[0]
            albums.setdefault((artist, (t.get("ALBUM") or [""])[0]), []).append(t)
        ex = concurrent.futures.ThreadPoolExecutor(max_workers=1)
        future = ex.submit(lambda: {k: lastfm.album_genres(k[0], k[1], key) for k in albums})
        ex.shutdown(wait=False)
        return list(tracks), albums, future

    def fetch_lastfm(self, tracks) -> None:
        job = self.start_lastfm(tracks)
        if job is not None:
            self.finish_lastfm(job)

    def finish_lastfm(self, job, interactive: bool = True) -> str:
        """Write the genres of a finished lookup. Returns what went wrong, or ""."""
        from ..websources import lastfm
        tracks, albums, future = job
        try:
            found = self._background(tr("Genres von Last.fm abrufen"), future.result)
        except (lastfm.LastfmError, OSError) as e:
            if interactive:
                problems.show(self, "Last.fm", e)
            return problems.plain(e)
        by_track = {id(t): found[k] for k, ts in albums.items() for t in ts}

        def apply(t):
            genres = by_track.get(id(t), [])
            if not genres:
                return False
            t.set("GENRE", genres)
        n = self._write(tr("Genres von Last.fm"), tracks, apply)
        self._show_written(tracks)
        self.message(tr("Last.fm: Genres für {1} von {2} Dateien", n, len(tracks)) if any(found.values())
                     else tr("Last.fm: keine passenden Genres gefunden"), 6000)
        return "" if any(found.values()) else tr("Last.fm: keine passenden Genres gefunden")

    # ------------------------------------------------------------------ moods from the audio
    def analyze_selected_moods(self):
        self.analyze_moods(self.view.selected_tracks())

    def analyze_all_moods(self):
        self.analyze_moods(list(self.model.rows))

    def analyze_moods(self, tracks: list[Track]) -> bool:
        """Moods for each song from its audio; replaces MOOD, one undo step.
        False if the analysis could not run or was canceled."""
        from PySide6.QtCore import QEventLoop
        if not tracks:
            return True
        try:
            from .. import moodanalysis as ma
        except ImportError as e:
            QMessageBox.warning(self, "PsyTags", str(e))
            return False
        folder = os.path.join(config.data_dir(), "models")

        def prepare():
            ma.ensure_models(folder)
            return ma.Analyzer(folder, use_gpu=self.opts.mood_gpu)
        try:
            analyzer = self._background(tr("Mood-Modelle laden"), prepare)
        except (ma.MoodError, ImportError, OSError) as e:
            QMessageBox.warning(self, "PsyTags", str(e))
            return False
        dlg = _StayingProgress(tr("Moods analysieren …"), len(tracks), self)
        dlg.setWindowTitle("PsyTags")
        device = analyzer.device_text()
        dlg.set_hint(device)
        progress, box = [0], {}
        level = self.opts.mood_level

        def work():
            try:
                box["r"] = ma.analyze_files([t.path for t in tracks], lambda path: analyzer.moods(path, level),
                                            on_progress=lambda n, _total: progress.__setitem__(0, n),
                                            should_stop=dlg.stop.is_set,
                                            workers=ma.song_threads(on_gpu=analyzer.on_gpu))
            except Exception as e:                  # reported in the UI thread
                box["e"] = e
        th = threading.Thread(target=work, daemon=True)
        th.start()
        while th.is_alive():
            dlg.setValue(progress[0])
            if (now := analyzer.device_text()) != device:
                device = now
                dlg.set_hint(device)
            QApplication.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 50)
            th.join(0.02)
        canceled = dlg.stop.is_set()
        dlg.finish()
        if "e" in box:
            QMessageBox.warning(self, "PsyTags", str(box["e"]))
            return False
        result = box["r"]
        self._mood_done.update({id(t): t for t in tracks if t.path in result.found or t.path in result.empty})
        hits = [t for t in tracks if t.path in result.found]
        if hits:
            self._write(tr("Moods analysieren"), hits, lambda t: t.set("MOOD", result.found[t.path]))
            self._show_written(hits)
        self.message(tr("Moods: {1} Dateien mit Moods, {2} ohne Ergebnis, {3} nicht lesbar",
                        len(hits), len(result.empty), len(result.failed)), 10000)
        return not canceled

    # ------------------------------------------------------------------ automatic album choice
    def auto_musicbrainz(self) -> None:
        """Tag the selected album without dialogs when it is certain, else show the results."""
        from ..websources import albumauto
        from ..websources import http as wshttp
        tracks = self.view.selected_tracks()
        if not tracks:
            return
        groups = albumauto.group_albums(tracks)
        if len(groups) > 1 and len({albumauto.album_folder(g) for g in groups}) == len(groups):
            # several albums selected: one after the other, like the run over all albums
            self._run_albums(groups, tr("Tags für die Auswahl"), time.monotonic())
            return
        src, second = tagorder.sources()
        if len({(t.get("ALBUM") or [""])[0] for t in tracks}) != 1:
            self.run_source()
            return
        filled = self._fill_gaps(tracks)
        if filled is not None:
            self.message(filled.detail, 10000)
            return
        try:
            used, res = self._background(tr("{1} durchsuchen: {2}", src.name, albumauto.album_title(tracks)),
                                         lambda: albumauto.find_with_fallback(src, second, tracks, self.opts.prefer_digital))
        except (wshttp.FetchError, OSError) as e:
            problems.show(self, src.name, e)
            return
        if res.match is None:
            self.run_source(quick=True, note=tr("Nicht sicher erkannt: {1}", res.reason), src=src)
            return
        self._import_match(used, res.match, interactive=True)
        self._auto_done.update({id(t): t for t in tracks})
        self.message(tr("{1}: {2} ({3}) automatisch gewählt, {4} Dateien", used.name,
                        res.album.value("ALBUM", 0), albumauto.release_year(res.match), len(res.match.mapping)), 10000)

    def _tag_fallback(self, src=None) -> list:
        """The sources for albums ``src`` leaves open, in the order of the options; only those set up."""
        first, rest = tagorder.sources()
        name = getattr(src, "name", first.name)
        return [s for s in [first] + rest if s.name != name]

    def _import_match(self, src, match, interactive: bool) -> tuple[str | None, str | None]:
        """Write a certain match; returns the outcome of the cover and genre steps."""
        from ..websources import albumauto, coverart
        album = match.release.key
        disabled = set(config.string_list(self.settings, "tagsources/disabled_fields"))
        return self._finish_source_import(src.name, albumauto.plan_for(match, disabled),
                                          None, match.leftover_keys, interactive, complete=not album.partial,
                                          archive=coverart.ids_of(album) or ("", ""))   # no IDs: the other cover sources

    def _finish_source_import(self, name: str, plan: list, cover: bytes | None,
                              leftovers: list, interactive: bool = True,
                              complete: bool = False,
                              archive: tuple[str, str] | None = None) -> tuple[str | None, str | None]:
        """Shared end of every tag source import: write, order the album, number it (counted
        when ``complete``, i.e. every track has its file, else the source's numbers in the
        chosen format), ask about files without a track, then
        cover source and genres. Returns (cover, genres): None did not run, "" worked, else why not."""
        from ..websources import albummatch
        written = [t for t, _ in plan]
        # the automatic leaves files that have a cover alone if the user wants so; files without
        # one still get it
        keep = not interactive and not self.opts.replace_covers
        bare = {id(t) for t in written if not t.data.covers}
        use_cover = bool(cover) and (not keep or bool(bare)) and self._cover_big_enough(cover, name)
        mime = "image/png" if cover and cover[:4] == b"\x89PNG" else "image/jpeg"
        values_by_track = {id(t): v for t, v in plan}
        drop_comments = archive is not None and self.opts.drop_comments     # chosen by the automatic or from MusicBrainz

        def apply(t):
            vals = values_by_track.get(id(t))
            if vals is None:
                return False
            if drop_comments and not self.panel.is_own_comment(t):
                albummatch.drop_comments(t)
            for k, v in albummatch.clean_import(vals, bool(t.get("MOOD")), self.opts.year_only).items():
                t.set(k, v)
            if use_cover and (not keep or id(t) in bare):     # the source's cover replaces the existing ones
                t.data.covers = [tags.Cover(cover, mime, 3, name)]
        saved = self._write(name, written, apply)
        self._show_written(written)             # the import replaces what was typed into the panel
        selection = self.view.selected_tracks()
        self.model.sort_album(written, last=leftovers)
        if self.opts.auto_numbers:
            self._renumber(written, counted=complete)
        self.view.select_tracks(selection, scroll=interactive)     # a batch must not move the user's view
        self._show_written(written)
        if interactive and leftovers:
            self._offer_trash(leftovers)
            self.view.select_tracks([t for t in selection if os.path.exists(t.path)])
        # Last.fm runs while the cover is fetched; results are written after.
        job = self.start_lastfm(written, interactive) if self._lastfm_enabled() else None
        # No IDs: not from MusicBrainz. Empty: settled in the adjust dialog.
        run_chain = archive and self.opts.auto_cover and (not keep or bool(bare))
        cover_result = self.fetch_cover_chain(written, False, archive, keep=keep) if run_chain else None
        outcome = cover_result, self.finish_lastfm(job, interactive) if job is not None else None
        if interactive and saved == len(written):      # a file that could not be written leaves it open
            self._note_in_summary(name, written, outcome, leftovers)
        return outcome

    def _note_in_summary(self, name: str, tracks: list, outcome: tuple, leftovers: list = ()) -> None:
        """An album of the last automatic run that was tagged by hand is no longer open, but only
        when the import took every one of its files; files without a track count as taken. Those
        still on disk go to the list of files without a track, as after the automatic."""
        ids = {id(t) for t in tracks} | {id(t) for t in leftovers}
        for entry in self._last_batch:
            if not entry.tracks or not all(id(t) in ids for t in entry.tracks):
                continue
            entry.ok, (entry.cover, entry.genres), entry.source = True, outcome, name
            entry.leftovers = [t for t in leftovers if any(t is e for e in entry.tracks)
                               and os.path.exists(longpath.io(t.path))]
            from .dialogs.tagsources import first_source
            origin = [tr("Von {1}", name)] if name != first_source() else []     # only a source besides the first
            entry.detail = " · ".join([tr("Manuell getaggt")] + origin + [n for n in outcome if n])
            _remember_covers(entry)
            self._auto_done.update({id(t): t for t in entry.tracks})

    def _renumber(self, tracks: list[Track], counted: bool = True) -> None:
        """Write track and disc numbers of one album in the format set in the options. Not
        ``counted``: tracks are missing, the numbers the files have stay and only get the format."""
        ordered = sorted(tracks, key=albumorder.sort_key)
        fmt = numbering.NumberFormat.load()
        plan = numbering.plan(ordered, fmt) if counted else numbering.reformat(ordered, fmt)
        self._write(tr("Nummern schreiben"), ordered,
                    lambda t: [t.set(k, v) for k, v in plan.get(id(t), {}).items()])

    # ------------------------------------------------------------------ merging albums
    def merge_selected(self) -> None:
        """The first selected album takes in the other selected tracks."""
        from ..websources import albumauto
        selected = self.view.selected_tracks()
        if len(albumauto.group_albums(selected)) < 2:
            return
        albums = albumauto.group_albums(list(self.model.rows))
        target = next(a for a in albums if any(t is selected[0] for t in a))
        self.merge_albums(target, selected)

    def merge_albums(self, target: list[Track], moving: list[Track], own_disc: bool | None = None) -> None:
        """Make ``moving`` part of the album ``target``. Whole albums become its next discs;
        for single files the user chooses between a disc of their own and the last disc."""
        from .. import albummerge
        from ..websources import albumauto
        inside = {id(t) for t in target}
        moving = [t for t in moving if id(t) not in inside]
        if not target or not moving:
            return
        if own_disc is None:
            if albummerge.is_whole_album(moving, albumauto.group_albums(list(self.model.rows))):
                own_disc = True
            else:
                own_disc = self._ask_merge(target, moving)
                if own_disc is None:
                    return
        link = next((t.album_link for t in target if t.album_link is not None), None) or albummerge.new_link()
        plan = albummerge.plan(target, moving, own_disc, numbering.NumberFormat.load())
        tracks = list(target) + moving

        def mutate(t):
            for name, values in plan.get(id(t), {}).items():
                t.set(name, values)
            t.album_link = link
        self._write(tr("Alben zusammenlegen"), tracks, mutate)
        self.model.gather_album(tracks)
        first = sorted(tracks, key=albumorder.sort_key)[0]
        self.view.select_tracks(tracks, first)
        self.panel.load(tracks)
        self.message(tr("Zu einem Album zusammengelegt: {1} CDs, Strg+Z macht es rückgängig",
                        len(albummerge.discs(tracks))), 8000)

    def _ask_merge(self, target: list[Track], moving: list[Track]) -> bool | None:
        """True: the files become a disc of their own; False: they join the last disc; None: cancel."""
        from .. import albummerge
        from ..websources.albumauto import album_title
        last = max(albummerge.discs(target))
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(tr("Alben zusammenlegen"))
        box.setText(tr("{1} Dateien zu „{2}“ legen?", len(moving), album_title(target)))
        box.setInformativeText(tr("Als eigene CD behalten sie ihre Nummern. Angehängt werden sie hinter dem letzten Track von CD {1} weiter nummeriert.", last))
        own = box.addButton(tr("Als eigene CD"), QMessageBox.ButtonRole.AcceptRole)
        join = box.addButton(tr("An CD {1} anhängen", last), QMessageBox.ButtonRole.AcceptRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(own)
        box.exec()
        if box.clickedButton() is own:
            return True
        if box.clickedButton() is join:
            return False
        return None

    # ------------------------------------------------------------------ library clean-up
    def cleanup_library(self) -> None:
        from .dialogs.cleanup import CleanupDialog
        CleanupDialog(self, self.current_dir or "", self).exec()

    def _loaded(self, tracks: list[Track]) -> list[Track]:
        """The list's own objects for files it shows already, so it follows moves and undo."""
        rows = {os.path.normcase(t.path): t for t in self.model.rows}
        return [rows.get(os.path.normcase(t.path), t) for t in tracks]

    def bring_together(self, splits: list, library: str) -> tuple[int, int, list[str]]:
        """Moves the songs of each album into its target folder, as one step for Ctrl+Z. The old
        folders, with what is left in them (images, ...), go to the recycle bin; folders left
        empty above them are removed. Returns moved files, removed folders, errors."""
        from .. import librarycleanup
        from ..websources import albumauto
        from . import busy
        rec = Recorder(tr("Bibliothek aufräumen"))
        waiting = {}                            # files left to the drive get an undo step of their own
        moves, errors, touched = [], [], []
        discs = albumauto.numbered_discs([t for split in splits for t in split.tracks])      # before they move
        pairs = []
        for split in splits:
            for t, new in librarycleanup.moves(split):
                [t] = self._loaded([t])
                rec.before(t)
                pairs.append((t, new, t.path))
        for (t, _new, old), e in self.busy.each(tr("Alben zusammenführen"), pairs,
                                                lambda p: convert.rename(p[0], p[1]),
                                                name=lambda p: p[0].filename, tracks=[p[0] for p in pairs],
                                                track=lambda p: p[0],
                                                late=lambda p, e: self._finish_late(p[0], e, waiting[id(p[0])])):
            if e is not None:                       # the file stays where it is
                errors.append(f"{t.filename}: {e}")
                if isinstance(e, busy.NoAnswer):
                    waiting[id(t)] = rec.split(t)
                continue
            moves.append((old, t.path))
            touched.append(t)
        self.undo.push(rec.finish())
        self.model.refresh_tracks(touched)

        def clean():
            convert.carry_rip_files(moves)
            old_folders = convert.emptied_album_folders(moves, discs)
            trashed = [f for f in old_folders if trash.discard(f)]
            parents = [os.path.dirname(f) for f in trashed]
            return len(trashed) + len(librarycleanup.remove_empty_folders(parents, library))
        # while a file is still on its way the old folders stay as they are
        removed = 0 if waiting else self.busy.call(tr("Alte Ordner aufräumen"), clean)
        self._show_for_check([t for split in splits
                              for t in sorted(self._loaded(split.tracks), key=albumorder.sort_key)])
        self._update_actions()
        self.message(tr("{1} Alben zusammengeführt, Strg+Z macht es rückgängig", len(splits)), 8000)
        return len(moves), removed, errors

    def _show_for_check(self, tracks: list[Track]) -> None:
        """The albums just brought together become the list, all selected, to be checked."""
        if self.panel.dirty and self.panel.tracks and not self._save_or_drop(self.panel.tracks):
            self.model.add_tracks(tracks)
        else:
            self._auto_done.clear()
            self._mood_done.clear()
            self.model.set_tracks(tracks)
        self.view.apply_widths()
        if tracks:
            self.view.select_tracks(tracks, sorted(tracks, key=albumorder.sort_key)[0])
            self.panel.load(tracks)

    def load_for_tagging(self, splits: list) -> None:
        """Puts the parts of each album into the list as one album, to tag it as one release."""
        from .. import albummerge
        new = []
        rec = Recorder(tr("Bibliothek aufräumen"))
        everything = []
        for split in splits:
            tracks = self._loaded(split.tracks)
            known = {id(t) for t in self.model.rows}
            new += [t for t in tracks if id(t) not in known]
            link = albummerge.new_link()
            for t in tracks:
                rec.before(t)
                t.album_link = link
            everything.append(tracks)
        if new:
            self.model.add_tracks(new)
        self.undo.push(rec.finish())
        for tracks in everything:
            self.model.gather_album(tracks)
        all_tracks = [t for tracks in everything for t in tracks]
        self.view.select_tracks(all_tracks, sorted(all_tracks, key=albumorder.sort_key)[0])
        self.panel.load(all_tracks)
        self._update_actions()
        self.message(tr("{1} Alben als je ein Album in der Liste: jetzt „Tags“, dann „Rename“", len(splits)), 10000)

    def split_selected(self) -> None:
        """Merged albums of the selection become separate again; the tags stay as they are."""
        links = {t.album_link for t in self.view.selected_tracks() if t.album_link is not None}
        tracks = [t for t in self.model.rows if t.album_link in links]
        if not tracks:
            return
        rec = Recorder(tr("Album trennen"))
        for t in tracks:
            rec.before(t)
            t.album_link = None
        self.undo.push(rec.finish())
        self.model.refresh_tracks(tracks)
        self._update_actions()

    def number_selected(self, tracks=None) -> None:
        from ..websources import albumauto
        selection = self.view.selected_tracks()
        tracks = selection if tracks is None else tracks
        if not tracks:
            return
        with self._undo_group(tr("Nummern schreiben")):
            for album in albumauto.group_albums(tracks):
                self._renumber(album)
        self.view.select_tracks(selection)
        self.panel.load(selection)

    def rename_files(self) -> None:
        self._rename_with(self.view.selected_tracks)

    def rename_all_files(self) -> None:
        self._rename_with(lambda: list(self.model.rows))

    def _rename_with(self, tracks_of) -> None:
        from .dialogs.rename import RenameDialog
        tracks = tracks_of()
        if not tracks:
            return
        d = RenameDialog(tracks, self, among=list(self.model.rows))
        if not d.exec():
            return
        multi, single = d.schemes()
        folders = namescheme.FOLDER in multi or (single is not None and namescheme.FOLDER in single)
        cleanup, base = d.cleanup() and folders, d.target()
        cover_file, rip_files, new_cue = d.cover_file(), d.rip_files(), d.new_cue()

        def run() -> None:
            tracks = tracks_of()
            self._rename(namescheme.plan(tracks, multi, single, base, among=list(self.model.rows)), tr("Umbenennen"),
                         remove_old_albums=cleanup, rip_files=rip_files)
            if cover_file:                        # after the clean-up, which would take old images along
                self._write_cover_files(tracks)
            if new_cue:
                self._write_cue_sheets(tracks)
        run()
        self.last_action = run

    def _trash_files(self, tracks: list[Track]) -> list[Track]:
        """Move to the recycle bin and drop from the list; returns the files that stayed."""
        for t in tracks:
            trash.discard(t.path)
        kept = [t for t in tracks if os.path.exists(longpath.io(t.path))]
        self.model.remove_tracks([t for t in tracks if not any(t is k for k in kept)])
        self._update_status()
        return kept

    def _offer_trash(self, tracks: list[Track]) -> None:
        names = "\n".join(t.filename for t in tracks)
        q = QMessageBox.question(self, "PsyTags",
                                 tr("Diese Dateien gehören zu keinem Track:\n\n{1}\n\nIn den Papierkorb verschieben?", names),
                                 QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                 QMessageBox.StandardButton.No)
        if q == QMessageBox.StandardButton.Yes:
            kept = self._trash_files(tracks)
            if kept:
                QMessageBox.warning(self, tr("Fehler"), "\n".join(t.filename for t in kept))

    def auto_all_albums(self) -> None:
        """Tag every album in the list that is certain; the others stay untouched and are
        listed at the end. No dialog interrupts the run; what to do with moods that are there
        already is asked before it, if the options say so."""
        from ..websources import albumauto
        albums = albumauto.group_albums(list(self.model.rows))
        todo = [g for g in albums if id(g[0]) not in self._auto_done]
        # Moods for every song still without them, also in an album tagged by hand or from the summary.
        moods, own = songs_by_moods(albums, self._mood_done) if self.opts.auto_moods else ([], [])
        if own:
            again = self._moods_again(own, len(moods) + len(own))
            if again is None:
                return
            if again:
                chosen = {id(t) for t in moods + own}
                moods = [t for g in albums for t in g if id(t) in chosen]       # in the order of the list
        if not todo and not moods:
            self.message(tr("Alle Alben dieser Liste sind schon erledigt."), 6000)
            return
        started = time.monotonic()
        if moods and not self.analyze_moods(moods):
            return
        if not todo:
            return
        self._run_albums(todo, tr("Alle Alben automatisch"), started)

    def _moods_again(self, own: list[Track], total: int) -> bool | None:
        """True: analyze songs with moods from the analysis again, False: keep them, None: do nothing."""
        if self.opts.mood_existing in ("keep", "again"):
            return self.opts.mood_existing == "again"
        again = self._ask_moods_again(len(own), total)
        if again is False:
            self._mood_done.update({id(t): t for t in own})         # asked once per session
        return again

    def _ask_moods_again(self, own: int, total: int) -> bool | None:
        box = QMessageBox(QMessageBox.Icon.Question, "PsyTags",
                          tr("{1} von {2} Songs haben schon Moods von PsyTags.", own, total), parent=self)
        box.setInformativeText(tr("Sollen sie neu berechnet werden? Mit „Behalten“ kommen nur die übrigen dran."))
        again = box.addButton(tr("Neu berechnen"), QMessageBox.ButtonRole.YesRole)
        keep = box.addButton(tr("Behalten"), QMessageBox.ButtonRole.NoRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(keep)
        box.exec()
        clicked = box.clickedButton()
        return True if clicked is again else False if clicked is keep else None

    def musicbrainz_all(self) -> None:
        """The tag step for every album of the list not done in this session; after a restart
        every album can be fetched again. Albums with tags from a database are fetched again only
        if the user says so. Added files of a tagged album take its values. No moods, no dialog
        during the run."""
        from ..websources import albumauto
        todo = [g for g in albumauto.group_albums(list(self.model.rows)) if id(g[0]) not in self._auto_done]
        if not todo:
            self.message(tr("Alle Alben dieser Liste sind in dieser Sitzung schon erledigt."), 6000)
            return
        tagged = [g for g in todo if all(_from_database(t) for t in g)]
        if tagged:
            again = self._ask_fetch_again(len(tagged), len(todo))
            if again is None:
                return
            if not again:
                todo = [g for g in todo if not any(g is t for t in tagged)]
                if not todo:
                    self.message(tr("Alle übrigen Alben haben schon Tags aus einer Datenbank."), 6000)
                    return
        self._run_albums(todo, tr("Tags für alle Alben"), time.monotonic())

    def _ask_fetch_again(self, tagged: int, total: int) -> bool | None:
        """True: fetch those albums again, False: leave them, None: do nothing."""
        box = QMessageBox(QMessageBox.Icon.Question, "PsyTags",
                          tr("{1} von {2} Alben haben schon Tags aus einer Datenbank.", tagged, total), parent=self)
        box.setInformativeText(tr("Sollen sie neu abgerufen werden? Mit „Überspringen“ kommen nur die übrigen dran."))
        again = box.addButton(tr("Neu abrufen"), QMessageBox.ButtonRole.YesRole)
        skip = box.addButton(tr("Überspringen"), QMessageBox.ButtonRole.NoRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(skip)
        box.exec()
        clicked = box.clickedButton()
        return True if clicked is again else False if clicked is skip else None

    def _run_albums(self, todo: list, title: str, started: float, one=None, keep: bool = False) -> None:
        """Album by album with a progress window, then the statistics and the summary.
        ``one`` handles an album instead of the tag sources. ``keep``: a second run over some
        albums of the overview, which keeps the rows of the others."""
        from ..websources import albumauto
        src, _rest = tagorder.sources()
        dlg = _StayingProgress("", len(todo), self)
        dlg.follow_activity()
        dlg.setWindowTitle(title)
        hint = musicbrainz_limit_hint()
        if hint:
            dlg.set_hint(hint)
        entries = []
        try:
            for i, tracks in enumerate(todo):
                if dlg.stop.is_set():
                    break
                dlg.setLabelText(albumauto.album_title(tracks))
                dlg.setValue(i)
                entries.append(one(tracks) if one else self._fill_gaps(tracks) or self._auto_one(src, tracks))
        finally:
            dlg.finish()
            entries = albumauto.attach_strays(entries)
            self._remember_batch(entries, keep)
            self._update_actions()
        self.message(run_statistics(entries, time.monotonic() - started))      # stays until the next message
        self.show_batch_summary()

    def _remember_batch(self, entries: list, keep: bool) -> None:
        from ..websources import albumauto
        self._last_batch = albumauto.merge_batch(self._last_batch, entries) if keep else entries

    def _fill_gaps(self, tracks: list[Track]):
        """Files added to an album that is already tagged (bonus tracks, say) take its values
        from the other files; MusicBrainz is not asked. None when there is no such gap."""
        from ..websources import albumauto
        plan = albumauto.album_gaps(tracks)
        if not plan:
            return None
        title = albumauto.album_title(tracks)
        values = {id(t): v for t, v in plan}

        def apply(t: Track):
            for name, value in values[id(t)].items():
                t.set(name, value)
        files = [t for t, _values in plan]
        with self._undo_group(title):
            self._write(tr("Album-Werte übernehmen"), files, apply)
        if self._group_errors:
            return albumauto.BatchEntry(title, tracks, False, tr("Schreibfehler: {1}", " · ".join(self._group_errors[:3])))
        self._auto_done.update({id(t): t for t in tracks})
        return albumauto.BatchEntry(title, tracks, True,
                                    tr("Werte des Albums für {1} Dateien ohne Release übernommen", len(files)))

    def _auto_one(self, src, tracks: list[Track]):
        from ..websources import albumauto
        title = albumauto.album_title(tracks)
        try:
            second = self._tag_fallback(src)
            used, res = self._background(tr("{1} durchsuchen: {2}", src.name, title),
                                         lambda: albumauto.find_with_fallback(src, second, tracks, self.opts.prefer_digital))
            if res.match is None:               # the fingerprint is only asked for by hand
                return albumauto.BatchEntry(title, tracks, False, res.reason)
            with self._undo_group(title):
                cover, genres = self._import_match(used, res.match, interactive=False)
        except Exception as e:                      # one album must not end the whole run
            log.exception("Album failed: %s", title)
            reason = problems.plain(e)
            return albumauto.BatchEntry(title, tracks, False, reason)
        if self._group_errors:
            return albumauto.BatchEntry(title, tracks, False, tr("Schreibfehler: {1}", " · ".join(self._group_errors[:3])))
        self._auto_done.update({id(t): t for t in tracks})
        origin = [tr("Von {1}", used.name)] if used is not src else []
        detail = " · ".join([albumauto.release_label(res.match)] + origin + albumauto.match_notes(res.match)
                            + [n for n in (cover, genres) if n])
        entry = albumauto.BatchEntry(title, tracks, True, detail, list(res.match.leftover_keys), cover, genres,
                                     source=used.name)
        _remember_covers(entry)
        return entry

    def _sound_one(self, tracks: list[Track], reason: str = ""):
        """One album recognized by its sound: the files are fingerprinted, AcoustID names the
        songs, MusicBrainz the release. If no release fits, each song it knows gets its own
        title and artist, and the album stays open."""
        from ..websources import acoustid, albumauto, musicbrainz, soundmatch
        title = albumauto.album_title(tracks)
        src = musicbrainz.Source()
        lead = [reason] if reason else []
        try:
            heard = self._background(tr("Am Klang erkennen: {1}", title), lambda: acoustid.hear(tracks))
            res = self._background(tr("{1} durchsuchen: {2}", src.name, title),
                                   lambda: soundmatch.find_by_sound(src, tracks, heard, self.opts.prefer_digital))
            known = acoustid.known(heard)
            if res.match is None:
                if not known:
                    return albumauto.BatchEntry(title, tracks, False, " · ".join(lead + [res.reason]))
                plan = self._background(tr("{1} durchsuchen: {2}", src.name, title),
                                        lambda: soundmatch.single_plan(tracks, heard, musicbrainz.recording_values))
                return self._write_single_songs(title, tracks, plan, res.reason)
            with self._undo_group(title):
                cover, genres = self._import_match(src, res.match, interactive=False)
        except Exception as e:                      # one album must not end the whole run
            log.exception("Album failed by sound: %s", title)
            text = problems.plain(e)
            return albumauto.BatchEntry(title, tracks, False, " · ".join(lead + [text]))
        if self._group_errors:
            return albumauto.BatchEntry(title, tracks, False, tr("Schreibfehler: {1}", " · ".join(self._group_errors[:3])))
        self._auto_done.update({id(t): t for t in tracks})
        detail = " · ".join([albumauto.release_label(res.match), tr("{1} von {2} Titeln am Klang erkannt", known, len(tracks))]
                            + albumauto.match_notes(res.match) + [n for n in (cover, genres) if n])
        entry = albumauto.BatchEntry(title, tracks, True, detail, list(res.match.leftover_keys), cover, genres,
                                     source=src.name, by_sound=True)
        _remember_covers(entry)
        return entry

    def _write_single_songs(self, title: str, tracks: list[Track], plan: list, reason: str):
        """Songs without an album that fits (a mix tape): their own tags, the album stays open."""
        from ..websources import albumauto
        values = {id(t): v for t, v in plan}

        def apply(t: Track):
            for name, value in values[id(t)].items():
                t.set(name, value)
        if plan:
            with self._undo_group(title):
                self._write(tr("Titel am Klang erkannt"), [t for t, _v in plan], apply)
            if self._group_errors:
                return albumauto.BatchEntry(title, tracks, False, tr("Schreibfehler: {1}", " · ".join(self._group_errors[:3])))
        detail = tr("Kein Album gefunden ({1}) · {2} Titel einzeln am Klang erkannt, Album offen", reason, len(plan))
        return albumauto.BatchEntry(title, tracks, False, detail, by_sound=bool(plan))

    def recognize_by_sound(self) -> None:
        """Right-click: the selected albums by their sound, whatever their tags say."""
        from ..websources import albumauto
        tracks = self.view.selected_tracks()
        if not tracks:
            return
        problem = self._sound_problem()
        if problem:
            QMessageBox.information(self, tr("Per Fingerabdruck erkennen"), problem)
            return
        self._run_albums(albumauto.group_albums(tracks), tr("Per Fingerabdruck erkennen"), time.monotonic(),
                         one=lambda group: self._sound_one(group), keep=True)

    def _sound_problem(self) -> str:
        """Why the sound cannot be used yet, in plain words; empty when it can."""
        from ..websources import acoustid
        if acoustid.fpcalc_path() is None:
            return tr("Für das Erkennen am Klang fehlt das Programm fpcalc. Es gehört zum Paket von PsyTags; "
                      "bei einer eigenen Installation bitte Chromaprint (fpcalc) installieren.")
        if not acoustid.app_key():
            return tr("Diese Ausgabe von PsyTags bringt keinen AcoustID-Schlüssel mit.")
        return ""

    def show_batch_summary(self) -> None:
        from .dialogs.tagsources import BatchSummaryDialog
        if not self._last_batch:
            self.message(tr("Noch kein automatischer Lauf in dieser Sitzung."), 6000)
            return
        while True:
            self._notice_new_covers()
            d = BatchSummaryDialog(self._last_batch, self._trash_files, self, sound=not self._sound_problem())
            _quiet_if_inactive(d)
            accepted = d.exec()
            entry, action = d.chosen, d.action
            d.deleteLater()
            if accepted and action == "sound":     # the open albums once more, now by their sound
                from ..websources import albumauto
                groups = [e.tracks for e in albumauto.open_to_hear(self._last_batch)]
                self._run_albums(groups, tr("Per Fingerabdruck erkennen"), time.monotonic(),
                                 one=lambda group: self._sound_one(group), keep=True)
                return
            if not accepted or entry is None:
                return
            if action == "show":                    # to the album or the file left over in the list
                self.view.select_tracks(d.show_tracks, current=d.show_current)
                self.view.setFocus()
                return
            self.view.select_tracks(entry.tracks)
            if action in ("cover", "genres"):       # back to the list afterwards
                (self._retry_cover if action == "cover" else self._retry_genres)(entry)
                continue
            if action == "first":                   # from the second source: look at the first once more
                src, _rest = tagorder.sources()
                self.run_source(quick=True, note=tr("Bisher von {1}", entry.source), src=src)
                return
            self.run_source(quick=True, note=entry.detail)     # a saved album updates its row
            return

    def _notice_new_covers(self) -> None:
        """A cover or genres that came another way since the run (context menu, a file) count as well."""
        for e in self._last_batch:
            if e.cover and e.cover_seen is not None and e.cover_seen != _front_covers(e.tracks):
                e.detail = e.detail.replace(f" · {e.cover}", "")
                e.cover, e.cover_seen = "", None
            if e.genres and e.genres_seen is not None and e.genres_seen != _genres_of(e.tracks):
                e.detail = e.detail.replace(f" · {e.genres}", "")
                e.genres, e.genres_seen = "", None

    def _retry_genres(self, entry) -> None:
        """Last.fm once more for one finished album."""
        job = self.start_lastfm(entry.tracks)
        if job is None:
            return
        failed, entry.genres = entry.genres, self.finish_lastfm(job)
        entry.detail = entry.detail.replace(f" · {failed}", f" · {entry.genres}" if entry.genres else "")

    def _retry_cover(self, entry) -> None:
        """The cover sources once more for one finished album; here the user may be asked."""
        failed, entry.cover = entry.cover, self.fetch_cover_chain(entry.tracks, pick=True)
        entry.detail = entry.detail.replace(f" · {failed}", f" · {entry.cover}" if entry.cover else "")

    def customize_panel(self):
        """Set up the fields inside the tag panel: sort, switch on and off, add from the catalog."""
        if self.panel.customizing:
            self.panel.editor.search.setFocus()
            return
        if self.panel.dirty and self.panel.tracks and not self._save_or_drop(self.panel.tracks):
            return
        from .panelcustomize import PanelCustomizer
        stored = config.load_panel()
        fixed = [f for f in stored if f.value.upper() in _FIXED_PANEL_FIELDS]
        editor = PanelCustomizer([f for f in stored if f not in fixed],
                                 [f for f in config.DEFAULT_PANEL if f.value.upper() not in _FIXED_PANEL_FIELDS])
        editor.finished.connect(lambda fields: self._end_customizing(fields + fixed))
        editor.advanced.connect(self.customize_panel_advanced)
        if not self.panel_dock.isVisible():
            self.panel_dock.show()
        self.panel.start_customizing(editor)
        self.panel_title.setText(tr("Tag-Panel anpassen"))
        self.panel_customize.setEnabled(False)
        editor.done.setFocus()

    def _end_customizing(self, fields) -> None:
        config.save_panel(fields)
        self._leave_customizing()
        self._rebuild_panel()

    def _leave_customizing(self) -> None:
        self.panel.end_customizing()
        self.panel_title.setText(tr("Tag-Panel"))
        self.panel_customize.setEnabled(True)

    def hide_panel_field(self, field: str) -> None:
        """Switch a field of the tag panel off, from the menu of its label."""
        if self.panel.dirty and self.panel.tracks and not self._save_or_drop(self.panel.tracks):
            return
        from .. import fieldcatalog
        fields = config.load_panel()
        for f in fields:
            if f.enabled and f.value.upper() == field.upper():
                f.enabled = False
                config.save_panel(fields)
                self._rebuild_panel()
                self.message(tr("„{1}“ ausgeblendet. Über „Tag-Panel anpassen“ kommt es zurück.",
                                tr(fieldcatalog.label(f.name, f.value)).replace("&", "")), 8000)
                return

    def customize_panel_advanced(self):
        """The list editor with own names, widths and formulas, as in Mp3tag."""
        from .dialogs.options import PanelDialog
        if self.panel.customizing:
            self._leave_customizing()
        d = PanelDialog(config.load_panel(), self)
        if d.exec():
            config.save_panel(d.fields)
            self.settings.setValue(statusbox_setting(), d.status_box.isChecked())
            self._rebuild_panel()
            self.apply_status_box()

    def extended_tags(self):
        from .dialogs.extended import ExtendedTagsDialog
        tracks = self.view.selected_tracks()
        if not tracks:
            return
        d = ExtendedTagsDialog(tracks, self)
        if d.exec():
            self._write(tr("Alle Felder"), tracks, d.apply_to)
            self._show_written(tracks)

    def apply_filter(self):
        sel = self.view.selected_tracks()
        self.model.set_filter(self.search.text())
        self.view.select_tracks([t for t in sel if t in self.model.rows])
        self._update_status()

    def focus_search(self):
        self.search.setFocus()
        self.search.selectAll()

    # ------------------------------------------------------------------ files
    def remove_from_list(self):
        tracks = self.view.selected_tracks()
        if tracks:
            row = self.view.selected_rows()[0]
            self.model.remove_tracks(tracks)
            if self.model.rows:
                self.view.select_tracks([self.model.rows[min(row, len(self.model.rows) - 1)]])
            else:
                # The model reset clears the selection without a signal: the panel would keep
                # showing the removed files.
                self._panel_tracks = []
                self.panel.load([])
                self._update_actions()
            self._update_status()

    def play(self):
        player.play([t.path for t in self.view.selected_tracks()])

    # ------------------------------------------------------------------ cover
    def _cover_command(self, cmd: str):
        cv = self.panel.cover
        if cmd in ("add", "replace"):
            # A cover image usually lies next to the files: start in the folder of the selection
            folders = {t.folder for t in self.panel.tracks}
            start = folders.pop() if len(folders) == 1 else self.current_dir
            p, _ = QFileDialog.getOpenFileName(self, tr("Cover hinzu&fügen…").replace("&", ""),
                                               start,
                                               tr("Bilder (*.jpg *.jpeg *.png *.bmp *.gif *.webp)"))
            if not p:
                return
            with open(p, "rb") as fh:
                data = fh.read()
            mime = "image/png" if p.lower().endswith(".png") else "image/jpeg"
            if p.lower().endswith((".bmp", ".gif", ".webp")):
                from PySide6.QtGui import QImage
                data, mime = image_to_bytes(QImage(p)), "image/jpeg"
            replace = cmd == "replace" or not cv.covers
            if cmd == "add" and cv.covers:
                r = QMessageBox.question(self, "PsyTags", tr("Sollen die vorhandenen Cover bleiben?"),
                                         QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
                                         | QMessageBox.StandardButton.Cancel)
                if r == QMessageBox.StandardButton.Cancel:
                    return
                replace = r == QMessageBox.StandardButton.No
            cv.set_cover(data, mime, replace=replace)
            self.save_tags()
        elif cmd == "remove":
            cv.remove_current()
            self.save_tags()
        elif cmd == "fetch_mb":
            self.fetch_covers(source="fetch_mb")        # album by album, like the cover step
        elif cmd == "cov":
            self.fetch_cov_covers()
        elif cmd.startswith("provider:"):
            source = next((s for s in self._cover_sources() if getattr(s, "name", "") == cmd[9:]), None)
            if source is not None:
                self.fetch_covers(source=source)
        elif cmd == "preview":
            from .dialogs.cover import CoverPreview
            CoverPreview.show_for(self, cv)

    # ------------------------------------------------------------------ misc
    def _context_menu(self, pos):
        m = QMenu(self)
        for a in (self.act_play, self.act_save, self.act_remove, self.act_ext_tags, self.act_copy, self.act_paste):
            m.addAction(a)
        m.addSeparator()
        m.addAction(self.act_ttf)
        m.addAction(self.act_ttf_all)
        m.addAction(self.act_numbers)
        m.addAction(self.act_merge)
        if self.act_split.isEnabled():
            m.addAction(self.act_split)
        src = m.addMenu(tr("&Manuell suchen"))
        src.aboutToShow.connect(lambda: self._fill_sources_submenu(src))
        covers = m.addMenu(tr("Cover &holen"))
        covers.aboutToShow.connect(lambda: (covers.clear(), self._add_cover_entries(covers)))
        m.addAction(self.act_lastfm)
        m.addAction(self.act_moods)
        m.addAction(self.act_moods_all)
        m.addAction(self.act_auto_mb)
        m.addAction(self.act_by_sound)
        m.addSeparator()
        m.addAction(self.act_remove_files)
        m.exec(pos)

    def _fill_sources_submenu(self, menu):
        menu.clear()
        self._add_source_entries(menu)

    def show_help(self):
        from . import help as uihelp
        uihelp.HelpDialog(self).exec()

    def show_options(self):
        self._open_options()

    def show_setup(self):
        from .dialogs.setup import SetupDialog
        d = SetupDialog(self.opts, self)
        d.exec()
        self.opts = d.opts
        self.opts.save()
        self._refill_step_sources()
        self.refresh_whats_new()
        self.apply_appearance(config.ui_language(self.opts), self.opts.theme)

    def _open_options(self, tab: str = ""):
        from .dialogs.options import OptionsDialog
        d = OptionsDialog(self.opts, self, tab)
        if d.exec():
            self.opts = d.opts
            self.opts.save()
            self.panel.blank_comments = self.opts.drop_comments
            self._refill_step_sources()
            self.refresh_whats_new()
            self.apply_appearance(config.ui_language(self.opts), self.opts.theme)

    def _refill_step_sources(self) -> None:
        """The source fields of the steps show what the options now say."""
        for box in (getattr(self.topbar, "tag_source", None), getattr(self.topbar, "cover_source", None)):
            if box is not None:
                box.refill()

    def apply_appearance(self, language: str, theme_name: str) -> "MainWindow":
        """Language and theme take effect at once. Every text is set when a widget is built,
        so a successor window is built and takes over the loaded files, the selection,
        the search and the undo history. Returns the window now in charge."""
        from ..i18n import language as current_language, set_language
        from . import icons, qtlang, theme
        if (language, theme_name) == self.built_with:
            return self
        if self.panel.dirty and self.panel.tracks and not self._save_or_drop(self.panel.tracks):
            return self                       # stored anyway, so it applies at the next start
        set_language(language)
        qtlang.apply(QApplication.instance(), current_language())
        if theme_name != theme.CURRENT:
            theme.apply_theme(QApplication.instance(), theme_name)
            icons.refresh_colors()
        reload = None
        if self._loader_thread is not None:   # a folder is still being read: read it again there
            reload = (self._loader.paths, self._loader.add)
            self._loader.abort = True
            self._loader_thread.quit()
            self._loader_thread.wait()
            self._loader_thread = None
        self.save_state()
        new = MainWindow()
        new.undo = self.undo
        new.tag_clipboard = self.tag_clipboard
        new.panel.own_comments = self.panel.own_comments
        new._auto_done, new._mood_done = self._auto_done, self._mood_done
        new._last_batch, new._provider_problems = self._last_batch, self._provider_problems
        new.status_box.take_over(self.status_box)
        if self.current_dir:
            new._set_current_dir(self.current_dir)
        new.dir_history = self.dir_history
        new.model.set_tracks(self.model.all)
        new.view.apply_widths()
        new.search.setText(self.search.text())
        new._ipc_server = getattr(self, "_ipc_server", None)
        new.remote = self.remote
        new.topbar.set_live(bool(self.remote and self.remote.active))
        selected = self.view.selected_tracks()
        row = self.view.currentIndex().row()
        focus = self.model.rows[row] if 0 <= row < len(self.model.rows) else None
        new.show()
        if selected:
            new.view.select_tracks(selected, focus)
        new._selection_changed()
        new._update_actions()
        if reload:
            new.load_paths(*reload)
        MainWindow.current = new
        self._autosave.stop()
        with contextlib.suppress(RuntimeError, TypeError):
            QApplication.instance().aboutToQuit.disconnect(self.save_state)
        self.hide()
        self.deleteLater()
        return new

    def end_remote_control(self) -> None:
        if self.remote is not None:
            self.remote.disconnect_by_user()
        self.message(tr("Fernsteuerung beendet. Sie geht erst nach einem Neustart von PsyTags wieder."), 8000)

    def about(self):
        from .dialogs.about import AboutDialog
        AboutDialog(self).exec()

    def refresh_whats_new(self) -> None:
        """The chip "New in …" after an update, until it is opened or dismissed."""
        from .. import __version__
        from ..whatsnew import notes
        due = notes.hint_due(self.settings, enabled=self.opts.whatsnew_hint)
        self.topbar.set_whats_new(__version__ if due else "")

    def show_whats_new(self):
        from ..whatsnew import notes
        from .dialogs.whatsnew import WhatsNewDialog
        notes.mark_seen(self.settings)
        self.topbar.set_whats_new("")
        WhatsNewDialog(self).exec()

    def dismiss_whats_new(self):
        from ..whatsnew import notes
        notes.mark_seen(self.settings)
        self.topbar.set_whats_new("")

    def check_updates(self, by_hand: bool = True):
        from .dialogs import update
        self._update_job = update.check(self, by_hand)


def QStandardPathsMusic() -> str:
    from PySide6.QtCore import QStandardPaths
    return QStandardPaths.writableLocation(QStandardPaths.StandardLocation.MusicLocation)
