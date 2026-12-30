"""Python's cyclic garbage collection, on the window's thread only.

Python collects in whichever thread happens to allocate. When a worker thread gets to collect
what is left of a closed window or dialog, PySide disconnects its signals there: that holds a
lock of Qt and then waits for the GIL. If the window's thread connects something at that moment,
it holds the GIL and waits for the same lock, and both wait for good. So the automatic
collection is off, and a timer of the window's thread collects by Python's own thresholds."""
from __future__ import annotations

import gc

from PySide6.QtCore import QObject, QTimer
from PySide6.QtWidgets import QApplication

INTERVAL_MS = 200


class _Collector(QObject):
    def __init__(self, parent: QObject):
        super().__init__(parent)
        self.thresholds = gc.get_threshold()
        self.timer = QTimer(self)
        self.timer.setInterval(INTERVAL_MS)
        self.timer.timeout.connect(self.look)
        gc.disable()
        self.timer.start()

    def look(self) -> None:
        """Collects the oldest generation that is due, as the automatic collection would."""
        for generation in (2, 1, 0):
            limit = self.thresholds[generation]
            if limit and gc.get_count()[generation] > limit:
                gc.collect(generation)
                return


_collector: _Collector | None = None


def collect_on_window_thread() -> None:
    """Called on the window's thread, once a QApplication exists; more calls change nothing."""
    global _collector
    if _collector is None:
        _collector = _Collector(QApplication.instance())
