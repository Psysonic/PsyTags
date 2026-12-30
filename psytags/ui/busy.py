"""File work beside the window: writing tags, renaming, cleaning up.

The files are handled in threads of their own while the window keeps drawing and answering,
and a button in the status bar stops the run. Only the songs being worked on wait, and what
concerns the whole list (loading folders, undo, runs over all albums); other songs can be
edited and saved meanwhile.

A network drive can leave a file without an answer for minutes. The window then says which
file it waits for. Stopping lets the files being worked on finish; one that takes longer than
``GRACE_S`` is left to the drive. Its song stays held until the drive is done with it, and the
caller hears about it then (``late``)."""
from __future__ import annotations

import contextlib
import logging
import os
import threading
import time
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait

from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication, QToolButton

from ..i18n import tr
from .garbage import collect_on_window_thread

log = logging.getLogger(__name__)

STALL_S = 15.0          # seconds without a finished file before the window names the one it waits for
GRACE_S = 2.0           # seconds a stopped run waits for the files being worked on
LATE_MS = 100           # how often the window looks for files left to the drive
TICK_S = 0.03           # how often the window looks at the threads


class Stopped(Exception):
    """The run was stopped before this item started."""

    def __init__(self):
        super().__init__(tr("abgebrochen"))


class NoAnswer(Exception):
    """The run was stopped while this item still waited for the drive. It may still finish."""

    def __init__(self):
        super().__init__(tr("Das Laufwerk hat noch nicht geantwortet, vielleicht wird die Datei später fertig"))


class Busy:
    """One per main window. ``each`` and ``call`` block the caller like a plain loop would,
    but the window stays alive while they run.

    Only the songs being worked on are held (``holds``): the window keeps everything else
    usable, so another album can be edited and saved meanwhile. Such a second run starts
    inside the first one and the first one finishes after it."""

    def __init__(self, window, progress, message, view=None, on_change=None):
        collect_on_window_thread()              # before any thread of a window starts
        self.window = window
        self.progress = progress
        self.message = message                  # message(text) of the window
        self.view = view                        # the file list: dropping folders waits
        self.on_change = on_change              # the window sets its actions right
        self.depth = 0
        self._tracks: dict[int, int] = {}       # id(track) -> runs holding it
        self._stops: list[threading.Event] = []     # of the runs going on now that may be stopped
        self._late: list[tuple] = []            # (future, item, track, path, callback) left to the drive
        self._late_timer = QTimer(window)
        self._late_timer.setInterval(LATE_MS)
        self._late_timer.timeout.connect(self._look_for_late)
        self.button = QToolButton()
        self.button.setText(tr("Abbrechen"))
        self.button.setToolTip(tr("Hört nach den Dateien auf, die gerade bearbeitet werden"))
        self.button.setAutoRaise(True)
        self.button.clicked.connect(self._stop)
        self.button.hide()
        self._stoppable = False                 # whether the run going on now may be stopped

    @property
    def active(self) -> bool:
        return self.depth > 0

    def holds(self, track) -> bool:
        """True while ``track`` is being written, renamed or otherwise worked on. A file left to
        the drive counts by its path too: the folder may have been loaded anew meanwhile."""
        return id(track) in self._tracks or any(path and path == getattr(track, "path", None)
                                                for _f, _i, _t, path, _c in self._late)

    def holds_any(self, tracks) -> bool:
        return any(self.holds(t) for t in tracks)

    def _stop(self) -> None:
        """Stops the runs going on now; one that starts later is not concerned."""
        for stop in self._stops:
            stop.set()

    @contextlib.contextmanager
    def region(self, tracks=()):
        """Work that is going on, e.g. a search waiting for a server: whole-list actions wait."""
        self._hold(tracks)
        try:
            yield
        finally:
            self._release(tracks)

    # -- holding -----------------------------------------------------------------
    def _hold(self, tracks=()) -> None:
        self.depth += 1
        self._count(tracks)
        if self.depth == 1 and self.view is not None:
            self._drops = self.view.acceptDrops()
            self.view.setAcceptDrops(False)
        self._changed()

    def _count(self, tracks) -> None:
        for t in tracks:
            self._tracks[id(t)] = self._tracks.get(id(t), 0) + 1

    def _uncount(self, tracks) -> None:
        for t in tracks:
            n = self._tracks.get(id(t), 0) - 1
            if n > 0:
                self._tracks[id(t)] = n
            else:
                self._tracks.pop(id(t), None)

    def _release(self, tracks=()) -> None:
        self.depth -= 1
        self._uncount(tracks)
        if not self.depth:
            if self.view is not None:
                self.view.setAcceptDrops(self._drops)
            self.button.hide()
            self.progress.hide()
            self.message("")
        self._changed()

    def _changed(self) -> None:
        if self.on_change is not None:
            self.on_change()

    # -- files left to the drive ---------------------------------------------------
    def _leave(self, future: Future, item, track, late) -> None:
        self._count([track])
        self._late.append((future, item, track, getattr(track, "path", None), late))
        self._late_timer.start()

    def _look_for_late(self) -> None:
        done = [entry for entry in self._late if entry[0].done()]
        if not done:
            return
        self._late = [entry for entry in self._late if not any(entry is d for d in done)]
        if not self._late:
            self._late_timer.stop()
        for future, item, track, _path, late in done:
            self._uncount([track])
            if late is not None:
                late(item, future.exception())
        self._changed()

    # -- running -----------------------------------------------------------------
    def each(self, label: str, items: list, fn, workers: int = 1, name=None,
             stoppable: bool = True, tracks=(), track=None, late=None) -> list[tuple[object, BaseException | None]]:
        """``fn(item)`` for every item in ``workers`` threads. Returns (item, error) in the order
        of ``items``; error is None when it worked, Stopped when the run ended before the item,
        NoAnswer when it still waited for the drive. ``name(item)`` names it in the window.
        Without ``stoppable`` there is no button to stop it: for work that must end as a whole.
        ``tracks`` are held until the run is over. An item that ended as NoAnswer keeps its song,
        ``track(item)``, held until the drive is done; then ``late(item, error)`` is called."""
        items = list(items)
        n = len(items)
        if not n:
            return []
        name = name or (lambda item: os.path.basename(str(getattr(item, "path", item))))
        started: dict[int, float] = {}
        lock = threading.Lock()
        stop = threading.Event()

        def run(i):
            if stop.is_set():
                raise Stopped()
            with lock:
                started[i] = time.monotonic()
            try:
                return fn(items[i])
            finally:
                with lock:
                    started.pop(i, None)

        errors: list[BaseException | None] = [None] * n
        tracks = list(tracks)
        self._hold(tracks)
        if stoppable:
            self._stops.append(stop)
        outer, self._stoppable = self._stoppable, stoppable
        self.button.setHidden(not stoppable)
        ex = ThreadPoolExecutor(max(1, min(workers, n)), thread_name_prefix="psytags-files")
        try:
            futures: dict[Future, int] = {ex.submit(run, i): i for i in range(n)}
            pending = set(futures)
            done = 0
            last = time.monotonic()
            stopped_at = None
            self.progress.setMaximum(n)
            self.progress.setValue(0)
            self.progress.show()
            self.message(tr("{1} … {2} von {3}", label, 0, n))
            while pending:
                ready, pending = wait(pending, timeout=TICK_S, return_when=FIRST_COMPLETED)
                for f in ready:
                    i = futures[f]
                    errors[i] = f.exception()
                if ready:
                    done += len(ready)
                    last = time.monotonic()
                    self.progress.setMaximum(n)         # a run inside this one has its own
                    self.progress.setValue(done)
                    self.message(tr("{1} … {2} von {3}", label, done, n))
                elif time.monotonic() - last > STALL_S:
                    with lock:
                        waiting = min(started.items(), key=lambda kv: kv[1], default=None)
                    if waiting is not None:
                        text = (tr("Das Laufwerk antwortet nicht: {1} – warten oder abbrechen", name(items[waiting[0]]))
                                if stoppable else tr("Das Laufwerk antwortet nicht: {1}", name(items[waiting[0]])))
                        self.message(text)
                if stop.is_set():
                    if stopped_at is None:
                        stopped_at = time.monotonic()
                        for f in [f for f in pending if f.cancel()]:        # not started yet
                            errors[futures[f]] = Stopped()
                            pending.discard(f)
                    elif time.monotonic() - stopped_at > GRACE_S:
                        log.warning("%s stopped while %d files still waited for the drive", label, len(pending))
                        for f in pending:
                            i = futures[f]
                            errors[i] = NoAnswer()
                            self._leave(f, items[i], track(items[i]) if track else items[i], late)
                        break
                QApplication.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 20)
        finally:
            ex.shutdown(wait=False, cancel_futures=True)
            if stoppable:
                self._stops = [s for s in self._stops if s is not stop]
            self._stoppable = outer
            self.button.setHidden(not outer)
            self._release(tracks)
        return list(zip(items, errors))

    def call(self, label: str, fn, stoppable: bool = False, tracks=()):
        """``fn()`` in a thread of its own; its result, or its error raised here. A single piece
        of work is not stopped halfway unless ``stoppable``."""
        result: list = []
        [(_item, error)] = self.each(label, [None], lambda _none: result.append(fn()), name=lambda _none: label,
                                     stoppable=stoppable, tracks=tracks)
        if error is not None:
            raise error
        return result[0] if result else None
