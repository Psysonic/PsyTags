"""Application entry point."""
from __future__ import annotations

import os
import sys

from PySide6.QtCore import QCoreApplication
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QApplication

from . import config, logs
from .i18n import language, set_language
from .ui.theme import apply_theme


def _server_name() -> str:
    import getpass
    return f"psytags-{getpass.getuser()}"


def _send_to_running(paths: list[str]) -> bool:
    """Hand paths to an already running PsyTags. True if one answered."""
    from PySide6.QtNetwork import QLocalSocket
    for _ in range(3):
        sock = QLocalSocket()
        sock.connectToServer(_server_name())
        if sock.waitForConnected(300):
            payload = ("\n".join(paths) if paths else "\x00raise") + "\n\x04"   # \x04 = end
            sock.write(payload.encode("utf-8"))
            sock.waitForBytesWritten(1000)
            ok = sock.waitForReadyRead(2000) and bytes(sock.readAll()).startswith(b"ok")
            sock.disconnectFromServer()
            if ok:
                return True
        import time
        time.sleep(0.1)
    return False


def _start_server(current):
    """Single instance: later launches (context menu, file manager) send their paths
    here. Explorer starts one process per selected file, so paths arriving within a
    short window are collected and loaded together. ``current()`` is the main window
    of the moment: a change of language or theme replaces it."""
    from PySide6.QtCore import QTimer
    from PySide6.QtNetwork import QLocalServer
    app = QApplication.instance()
    server = QLocalServer(app)
    if not server.listen(_server_name()):
        QLocalServer.removeServer(_server_name())       # stale socket from a crash
        if not server.listen(_server_name()):
            return None
    pending: list[str] = []
    flush = QTimer(app)
    flush.setSingleShot(True)
    flush.setInterval(400)

    def do_flush():
        window = current()
        paths = list(dict.fromkeys(pending))
        pending.clear()
        if paths:
            window.load_paths(paths, False)
        window.setWindowState(window.windowState() & ~window.windowState().WindowMinimized)
        window.show()
        window.raise_()
        window.activateWindow()
    flush.timeout.connect(do_flush)

    def on_connection():
        while server.hasPendingConnections():
            sock = server.nextPendingConnection()
            buf = bytearray()

            def read(s=sock, b=buf):
                b.extend(bytes(s.readAll()))
                if not b.endswith(b"\x04"):
                    return                       # message not complete yet
                text = b[:-1].decode("utf-8", "replace")
                b.clear()
                if text.strip() != "\x00raise":
                    pending.extend(p for p in text.split("\n") if p and p != "\x00raise")
                flush.start()
                s.write(b"ok")
                s.flush()
                s.disconnectFromServer()
            sock.readyRead.connect(read)
            sock.disconnected.connect(sock.deleteLater)
            if sock.bytesAvailable():            # data may have arrived before connect()
                read()
    server.newConnection.connect(on_connection)
    return server


def keep_qt_paths_private() -> None:
    """The package points Qt at its own plugins through the environment, which every program
    started from here inherits. A player with a Qt of its own then loads our plugins, which do
    not fit, and fails to start. Our Qt has read the paths once the QApplication exists."""
    bundle = getattr(sys, "_MEIPASS", "")
    if not bundle:
        return
    QCoreApplication.libraryPaths()
    inside = os.path.normcase(os.path.join(os.path.abspath(bundle), ""))
    for key in ("QT_PLUGIN_PATH", "QML2_IMPORT_PATH"):
        paths = [p for p in os.environ.get(key, "").split(os.pathsep) if p]
        if paths and all(os.path.normcase(os.path.abspath(p)).startswith(inside) for p in paths):
            del os.environ[key]


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv if argv is None else argv
    if sys.platform == "win32":
        # Own taskbar group and icon instead of python.exe's.
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("PsyTags.PsyTags")
        except (AttributeError, OSError):
            pass
    app = QApplication(argv)
    keep_qt_paths_private()
    app.setApplicationName(config.APP)
    app.setOrganizationName(config.APP)
    app.setDesktopFileName("psytags")
    from .ui.onscreen import KeepOnScreen
    app._keep_on_screen = KeepOnScreen(app)
    app.installEventFilter(app._keep_on_screen)
    opts = config.Options.load()
    config.settings().remove("beatport")               # the source is gone: no sign-in or token stays behind
    set_language(config.ui_language(opts))
    from .ui import qtlang
    qtlang.apply(app, language())                      # Yes/No/Cancel of Qt in the same language
    apply_theme(app, opts.theme)
    f = QFont(app.font())
    if "Inter" in QFontDatabase.families():
        f.setFamily("Inter")
    f.setPixelSize(13)
    app.setFont(f)

    from .ui.mainwindow import MainWindow
    paths = [os.path.abspath(a) for a in argv[1:] if not a.startswith("-")]
    if "--new-instance" not in argv and _send_to_running(paths):
        return 0
    logs.setup()
    from .ui.dialogs.setup import is_first_start
    first_start = is_first_start()                     # before the window stores anything
    if first_start:                                    # a new installation has nothing "new"
        from .whatsnew import notes
        notes.mark_seen(config.settings())
    w = MainWindow(paths)
    w.show()
    MainWindow.current = w
    w._ipc_server = _start_server(lambda: MainWindow.current)
    from .ui.remote import RemoteControl
    remote = RemoteControl(lambda: MainWindow.current, app)
    if remote.start():
        w.remote = remote
        remote.active_changed.connect(lambda on: MainWindow.current.topbar.set_live(on))
        app.aboutToQuit.connect(remote.stop)
    # Close (and save) properly on SIGTERM/SIGINT, e.g. at logout. Python only runs
    # signal handlers between bytecodes, so wake the interpreter periodically.
    import signal
    from PySide6.QtCore import QTimer
    for name in ("SIGTERM", "SIGINT", "SIGHUP"):      # SIGHUP does not exist on Windows
        sig = getattr(signal, name, None)
        if sig is not None:
            signal.signal(sig, lambda *_: QTimer.singleShot(0, MainWindow.current.close))
    wake = QTimer()
    wake.start(500)
    wake.timeout.connect(lambda: None)
    from .update import download as update_download
    QTimer.singleShot(10000, update_download.forget_downloads)   # the setup of the last update
    if first_start:
        QTimer.singleShot(0, w.show_setup)
    elif _update_due():
        QTimer.singleShot(3000, lambda: MainWindow.current.check_updates(by_hand=False))
    return app.exec()


def _update_due() -> bool:
    """Only an installed PsyTags asks by itself, at every start; a run from the source never does."""
    from .config import Options
    return bool(Options.load().update_check and getattr(sys, "frozen", False))
