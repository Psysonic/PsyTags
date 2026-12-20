"""File work beside the window: writing tags, renaming, cleaning up.

The files are handled in threads of their own while the window keeps drawing and answering,
and a button in the status bar stops the run. Only the songs being worked on wait, and what
concerns the whole list (loading folders, undo, runs over all albums); other songs can be
edited and saved meanwhile.

A network drive can leave a file without an answer for minutes. The window then says which
file it waits for; stopping leaves that one to the drive and goes on with the rest of the
program instead of waiting for it."""
from __future__ import annotations

import contextlib
import logging
import os
import threading
import time
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait

from PySide6.QtCore import QEventLoop
from PySide6.QtWidgets import QApplication, QToolButton

from ..i18n import tr

log = logging.getLogger(__name__)

STALL_S = 15.0          # seconds without a finished file before the window names the one it waits for
TICK_S = 0.03           # how often the window looks at the threads


class Stopped(Exception):
    """The run was stopped before this item started."""

    def __init__(self):
        super().__init__(tr("abgebrochen"))


class NoAnswer(Exception):
    """The run was stopped while this item still waited for the drive. It may still finish."""

    def __init__(self):
        super().__init__(tr("Das Laufwerk hat nicht geantwortet"))


class Busy:
    """One per main window. ``each`` and ``call`` block the caller like a plain loop would,
    but the window stays alive while they run.

    Only the songs being worked on are held (``holds``): the window keeps everything else
    usable, so another album can be edited and saved meanwhile. Such a second run starts
    inside the first one and the first one finishes after it."""

    def __init__(self, window, progress, message, view=None, on_change=None):
        self.window = window
        self.progress = progress
        self.message = message                  # message(text) of the window
        self.view = view                        # the file list: dropping folders waits
        self.on_change = on_change              # the window sets its actions right
        self.depth = 0
        self._tracks: dict[int, int] = {}       # id(track) -> runs holding it
        self.stop = threading.Event()
        self.button = QToolButton()
        self.button.setText(tr("Abbrechen"))
        self.button.setToolTip(tr("Hört nach der Datei auf, die gerade bearbeitet wird"))
        self.button.setAutoRaise(True)
        self.button.clicked.connect(self.stop.set)
        self.button.hide()
        self._stoppable = False                 # whether the run going on now may be stopped

    @property
    def active(self) -> bool:
        return self.depth > 0

    def holds(self, track) -> bool:
        """True while ``track`` is being written, renamed or otherwise worked on."""
        return id(track) in self._tracks

    def holds_any(self, tracks) -> bool:
        return any(id(t) in self._tracks for t in tracks)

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
        for t in tracks:
            self._tracks[id(t)] = self._tracks.get(id(t), 0) + 1
        if self.depth == 1:
            self.stop.clear()
            if self.view is not None:
                self._drops = self.view.acceptDrops()
                self.view.setAcceptDrops(False)
        self._changed()

    def _release(self, tracks=()) -> None:
        self.depth -= 1
        for t in tracks:
            n = self._tracks.get(id(t), 0) - 1
            if n > 0:
                self._tracks[id(t)] = n
            else:
                self._tracks.pop(id(t), None)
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

    # -- running -----------------------------------------------------------------
    def each(self, label: str, items: list, fn, workers: int = 1, name=None,
             stoppable: bool = True, tracks=()) -> list[tuple[object, BaseException | None]]:
        """``fn(item)`` for every item in ``workers`` threads. Returns (item, error) in the order
        of ``items``; error is None when it worked, Stopped when the run ended before the item,
        NoAnswer when it still waited for the drive. ``name(item)`` names it in the window.
        Without ``stoppable`` there is no button to stop it: for work that must end as a whole.
        ``tracks`` are held until the run is over."""
        items = list(items)
        n = len(items)
        if not n:
            return []
        name = name or (lambda item: os.path.basename(str(getattr(item, "path", item))))
        started: dict[int, float] = {}
        lock = threading.Lock()

        def run(i):
            if self.stop.is_set():
                raise Stopped()
            with lock:
                started[i] = time.monotonic()
            try:
                return fn(items[i])
            finally:
                with lock:
                    started.pop(i, None)

        errors: list[BaseException | None] = [None] * n
        finished = [False] * n
        tracks = list(tracks)
        self._hold(tracks)
        outer, self._stoppable = self._stoppable, stoppable
        self.button.setHidden(not stoppable)
        ex = ThreadPoolExecutor(max(1, min(workers, n)), thread_name_prefix="psytags-files")
        try:
            futures: dict[Future, int] = {ex.submit(run, i): i for i in range(n)}
            pending = set(futures)
            done = 0
            last = time.monotonic()
            self.progress.setMaximum(n)
            self.progress.setValue(0)
            self.progress.show()
            self.message(tr("{1} … {2} von {3}", label, 0, n))
            while pending:
                ready, pending = wait(pending, timeout=TICK_S, return_when=FIRST_COMPLETED)
                for f in ready:
                    i = futures[f]
                    finished[i] = True
                    errors[i] = f.exception()
                if ready:
                    done += len(ready)
                    last = time.monotonic()
                    self.progress.setValue(done)
                    self.message(tr("{1} … {2} von {3}", label, done, n))
                elif time.monotonic() - last > STALL_S:
                    with lock:
                        waiting = min(started.items(), key=lambda kv: kv[1], default=None)
                    if waiting is not None:
                        self.message(tr("Das Laufwerk antwortet nicht: {1} – warten oder abbrechen",
                                        name(items[waiting[0]])))
                if self.stop.is_set():
                    for f in pending:
                        f.cancel()
                    with lock:
                        running = set(started)
                    if running:
                        log.warning("%s stopped while %d files still waited for the drive", label, len(running))
                    for f in pending:
                        i = futures[f]
                        if not finished[i]:
                            errors[i] = NoAnswer() if i in running else Stopped()
                    break
                QApplication.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 20)
        finally:
            ex.shutdown(wait=False, cancel_futures=True)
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
