"""The update dialog: what is new, then load, check and restart in the same window."""
from __future__ import annotations

import os

from PySide6.QtCore import QObject, QRunnable, QThreadPool, QTimer, QUrl, Qt, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QApplication, QDialog, QHBoxLayout, QLabel, QProgressBar, QPushButton,
                               QStackedWidget, QToolButton, QVBoxLayout, QWidget)

from ... import __version__
from ...i18n import tr
from ...update import download, install, release, schedule
from ..controls import announce, dialog_heading
from ..newscards import NewsCards

RESTART_SECONDS = 5


class _Signals(QObject):
    progress = Signal(int, int)
    done = Signal(object, object)          # result, error


class Work(QRunnable):
    """``fn(progress)`` in the background; the result or the error comes back in the GUI thread."""

    def __init__(self, fn):
        super().__init__()
        self.fn, self.sig = fn, _Signals()

    def run(self):
        try:
            result = self.fn(self.sig.progress.emit)
        except BaseException as e:          # noqa: BLE001 - every failure goes back to the dialog
            self._finish(None, e)
        else:
            self._finish(result, None)

    def _finish(self, result, error) -> None:
        try:
            self.sig.done.emit(result, error)
        except RuntimeError:                # PsyTags was closed meanwhile, nobody waits for it
            pass


def start(fn, done, progress=None) -> Work:
    job = Work(fn)
    job.setAutoDelete(False)
    job.sig.done.connect(done)
    if progress:
        job.sig.progress.connect(progress)
    QThreadPool.globalInstance().start(job)
    return job


def system_line(kind: str) -> str:
    return {
        release.WINDOWS: tr("Windows: PsyTags lädt das signierte Setup, prüft es und installiert es still. "
                            "Danach startet PsyTags von selbst neu."),
        release.MACOS: tr("macOS: PsyTags lädt das Update für diesen Mac, prüft es und ersetzt sich an seinem Ort. "
                          "Danach startet PsyTags neu, nichts zu ziehen."),
        release.APPIMAGE: tr("Linux: PsyTags lädt das neue AppImage, prüft es, ersetzt die alte Datei "
                             "und startet neu."),
    }.get(kind, tr("Diese Installation wird über die Paketverwaltung bzw. von der Release-Seite aktualisiert."))


def error_text(error: BaseException) -> str:
    """In words; the technical text stays out of the window."""
    if isinstance(error, (download.ChecksumMismatch, install.CannotInstall)):
        return str(error)
    plain = getattr(error, "plain", "")
    return plain or tr("Das Update ließ sich nicht laden. Später noch einmal versuchen.")


class UpdateDialog(QDialog):
    def __init__(self, parent, found: release.Release, kind: str | None = None, machine: str | None = None):
        super().__init__(parent)
        self.found = found
        self.kind = kind or release.install_kind()
        self.asset = release.pick_asset(found, self.kind, machine)
        self.path = ""
        self._job = None
        self._cancel = False
        self._left = RESTART_SECONDS
        self.setWindowTitle(tr("PsyTags aktualisieren"))
        self.setMinimumWidth(480)
        self.pages = QStackedWidget()
        self.pages.addWidget(self._offer_page())
        self.pages.addWidget(self._progress_page())
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.addWidget(self.pages)
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self._tick)

    # ------------------------------------------------------------------ pages
    def _offer_page(self) -> QWidget:
        page = QWidget()
        col = QVBoxLayout(page)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(12)
        head, _, _ = dialog_heading(tr("Neue Version verfügbar"),
                                    tr("PsyTags {1} · du hast {2}", self.found.version, __version__))
        col.addWidget(head)
        self.notes_toggle = QToolButton()
        self.notes_toggle.setText(tr("Was ist neu"))
        self.notes_toggle.setCheckable(True)
        self.notes_toggle.setChecked(True)
        self.notes_toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.notes_toggle.setArrowType(Qt.ArrowType.DownArrow)
        self.notes_toggle.setAutoRaise(True)
        self.notes = NewsCards(show_lead=True)
        self.notes.setMarkdown((self.found.highlights or self.found.notes).strip() or tr("Keine Angaben im Release."))
        self.notes.setAccessibleName(tr("Was ist neu"))
        self.notes.setMaximumHeight(280)
        self.notes_toggle.toggled.connect(self._toggle_notes)
        col.addWidget(self.notes_toggle, 0, Qt.AlignmentFlag.AlignLeft)
        col.addWidget(self.notes)
        line = QLabel(system_line(self.kind) if self.asset or self.kind == release.PACKAGE
                      else tr("Für dieses System liegt keine geprüfte Datei im Release. "
                              "Die Release-Seite hat alle Pakete."))
        line.setObjectName("DialogSubtitle")
        line.setWordWrap(True)
        col.addWidget(line)
        row = QHBoxLayout()
        self.skip_button = QPushButton(tr("Version überspringen"))
        self.skip_button.clicked.connect(self.skip)
        self.later_button = QPushButton(tr("Später"))
        self.later_button.clicked.connect(self.reject)
        if self.asset:
            self.go_button = QPushButton(tr("Jetzt aktualisieren"))
            self.go_button.clicked.connect(self.begin)
        else:
            self.go_button = QPushButton(tr("Release öffnen"))
            self.go_button.clicked.connect(self.open_release)
        self.go_button.setObjectName("DialogPrimary")
        self.go_button.setDefault(True)
        row.addWidget(self.skip_button)
        row.addStretch(1)
        row.addWidget(self.later_button)
        row.addWidget(self.go_button)
        col.addLayout(row)
        return page

    def _progress_page(self) -> QWidget:
        page = QWidget()
        col = QVBoxLayout(page)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(10)
        self.step = QLabel()
        self.step.setObjectName("SmallPrint")
        self.title = QLabel()
        self.title.setObjectName("ProgressTitle")
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.detail = QLabel()
        self.detail.setObjectName("DialogSubtitle")
        self.detail.setWordWrap(True)
        for w in (self.step, self.title, self.bar, self.detail):
            col.addWidget(w)
        col.addStretch(1)
        row = QHBoxLayout()
        row.addStretch(1)
        self.cancel_button = QPushButton(tr("Abbrechen"))
        self.cancel_button.clicked.connect(self.reject)
        self.restart_button = QPushButton(tr("Jetzt neu starten"))
        self.restart_button.setObjectName("DialogPrimary")
        self.restart_button.clicked.connect(self.restart)
        self.restart_button.hide()
        row.addWidget(self.cancel_button)
        row.addWidget(self.restart_button)
        col.addLayout(row)
        return page

    def _toggle_notes(self, on: bool) -> None:
        self.notes.setVisible(on)
        self.notes_toggle.setArrowType(Qt.ArrowType.DownArrow if on else Qt.ArrowType.RightArrow)

    def _show_step(self, number: int, title: str, detail: str) -> None:
        self.step.setText(tr("Schritt {1} von {2}", number, 3))
        self.title.setText(title)
        self.detail.setText(detail)
        announce(self, title)

    # ------------------------------------------------------------------ actions
    def skip(self) -> None:
        schedule.skip(self.found.version)
        self.reject()

    def open_release(self) -> None:
        QDesktopServices.openUrl(QUrl(self.found.page))
        self.accept()

    def begin(self) -> None:
        self.pages.setCurrentIndex(1)
        folder = download.folder()
        os.makedirs(folder, exist_ok=True)
        target = os.path.join(folder, self.asset.name)
        mb = max(1, round(self.asset.size / 1_000_000))
        self._show_step(1, tr("Update wird geladen"), tr("{1} MB · {2}", mb, self.asset.name))
        self.bar.setRange(0, 100)
        self.bar.setValue(0)

        def load(progress):
            download.download(self.asset.url, target, self.asset.size,
                              lambda d, t: progress(d, t), lambda: self._cancel)
            return target
        self._job = start(load, self._loaded, self._progress)

    def _progress(self, done: int, total: int) -> None:
        if total:
            self.bar.setValue(int(done * 100 / total))
            self.detail.setText(tr("{1} von {2} MB · {3}", round(done / 1_000_000), round(total / 1_000_000),
                                   self.asset.name))

    def _loaded(self, path, error) -> None:
        if self._failed(error):
            return
        self.bar.setValue(100)
        self._show_step(2, tr("Datei wird geprüft"), tr("Die Prüfsumme wird mit der von GitHub verglichen."))
        self._job = start(lambda _p: download.verify(path, self.asset.sha256) or path, self._checked)

    def _checked(self, path, error) -> None:
        if self._failed(error):
            return
        self.path = path
        self.bar.setValue(100)
        self._show_step(3, tr("PsyTags startet neu"),
                        tr("Die Prüfsumme stimmt mit der von GitHub überein. "
                           "Ungespeicherte Tags werden vorher abgefragt."))
        self.cancel_button.setText(tr("Später"))
        self.restart_button.show()
        self.restart_button.setFocus()
        self._left = RESTART_SECONDS
        self._tick_text()
        self.timer.start()

    def _tick(self) -> None:
        self._left -= 1
        if self._left <= 0:
            self.timer.stop()
            self.restart()
        else:
            self._tick_text()

    def _tick_text(self) -> None:
        self.restart_button.setText(tr("Jetzt neu starten ({1})", self._left))

    def _failed(self, error) -> bool:
        if error is None:
            return False
        if isinstance(error, download.Cancelled):
            return True
        self.title.setText(tr("Update nicht möglich"))
        self.detail.setText(error_text(error))
        announce(self, self.detail.text())
        self.cancel_button.setText(tr("Schließen"))
        return True

    def restart(self) -> None:
        """Unsaved tags are asked for first; only then the old PsyTags goes."""
        self.timer.stop()
        self.restart_button.setText(tr("Jetzt neu starten"))
        window = self.parentWidget()
        try:
            if self.kind == release.WINDOWS:
                # the setup closes running copies itself: start it only once PsyTags may go
                if window is not None and not window.close():
                    return
                install.install(self.kind, self.path)
            else:
                # these wait for the old process, so they may start before the window asks
                install.install(self.kind, self.path)
                if window is not None and not window.close():
                    self.detail.setText(tr("Das Update wird eingespielt, sobald PsyTags beendet wird."))
                    return
        except install.CannotInstall as e:
            if self.kind == release.MACOS:
                install.open_dmg(self.path)
            self._failed(e)
            return
        self.accept()
        QApplication.instance().quit()

    def reject(self) -> None:
        self._cancel = True
        self.timer.stop()
        super().reject()


def check(window, by_hand: bool, fetch=release.fetch_latest) -> Work:
    """Asks GitHub in the background. By hand every result is said in words; at start
    PsyTags stays quiet unless there is something new."""
    def done(found, error):
        schedule.mark_checked()
        if error is not None or found is None:
            if by_hand:
                _message(window, tr("Nach Updates suchen"),
                         tr("GitHub war nicht erreichbar. Später noch einmal versuchen.") if error is not None
                         else tr("Keine veröffentlichte Version gefunden."))
            return
        if not schedule.worth_offering(found, by_hand):
            if by_hand:
                _message(window, tr("Nach Updates suchen"), tr("PsyTags {1} ist aktuell.", __version__))
            return
        _offer(window, found)
    return start(lambda _p: fetch(), done)


def _offer(window, found) -> None:
    """Never over another dialog, e.g. a running automatic tagging: wait until it is gone."""
    if QApplication.activeModalWidget() is not None:
        QTimer.singleShot(5000, lambda: _offer(window, found))
        return
    UpdateDialog(window, found).exec()


def _message(window, title: str, text: str) -> None:
    from PySide6.QtWidgets import QMessageBox
    QMessageBox.information(window, title, text)
