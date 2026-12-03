"""Live control: a program on this computer (``psytags-cli mcp --live``) works in the open
window, so every step happens where the user sees it. Only local connections that know the
token in the settings folder get in, one at a time. The chip in the header shows the
connection; "Trennen" ends it and refuses new ones until PsyTags starts again.

One JSON object per line. The first line of a client is ``{"token": ...}``, every later one
``{"cmd": name, "args": {...}}``; each gets ``{"ok": true, "result": ...}`` or
``{"ok": false, "error": text}``. Steps start like a click on their button and the answer
comes at once; ``status`` tells when the window is free again.
"""
from __future__ import annotations

import getpass
import json
import os
import re
import secrets

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

from .. import __version__, survey
from ..albumorder import album_root
from ..i18n import tr
from ..liveclient import STEPS, token_path


def server_name() -> str:
    return f"psytags-{getpass.getuser()}-live"


_FIELD = re.compile(r"[A-Z0-9_]{1,64}")
_MBID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")


class Refused(Exception):
    """A command that cannot run now; its text goes back to the client."""


def _first(t, name: str) -> str:
    values = t.get(name)
    return values[0] if values else ""


def file_record(t, selected: bool) -> dict:
    return {"path": t.path, "album_folder": album_root(t.folder), "artist": _first(t, "ARTIST"),
            "album": _first(t, "ALBUM"), "title": _first(t, "TITLE"), "track": _first(t, "TRACK"),
            "selected": selected}


class RemoteControl(QObject):
    active_changed = Signal(bool)

    def __init__(self, current, parent=None):
        """``current()`` is the main window of the moment (a change of language replaces it)."""
        super().__init__(parent)
        self.current = current
        self.server = QLocalServer(self)
        self.server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self.server.newConnection.connect(self._on_connection)
        self.client: QLocalSocket | None = None
        self.refused = False               # the user pressed "Trennen"
        self.busy = ""                     # the step started from here that is still running
        self.last_result: dict | None = None   # of the last step that reports one (apply_release)
        self._token = secrets.token_hex(24)

    # ------------------------------------------------------------------ connection
    def start(self) -> bool:
        if not self.server.listen(server_name()):
            QLocalServer.removeServer(server_name())      # stale socket from a crash
            if not self.server.listen(server_name()):
                return False
        path = token_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump({"server": self.server.fullServerName(), "token": self._token}, fh)
        return True

    def stop(self) -> None:
        sock, self.client = self.client, None
        if sock is not None:
            sock.abort()
        self.server.close()
        try:
            with open(token_path(), encoding="utf-8") as fh:
                mine = json.load(fh).get("token") == self._token
            if mine:                           # a second instance may have written its own
                os.remove(token_path())
        except (OSError, ValueError):
            pass

    @property
    def active(self) -> bool:
        return self.client is not None

    def disconnect_by_user(self) -> None:
        self.refused = True
        sock, self.client = self.client, None
        if sock is not None:
            self.active_changed.emit(False)
            self._send(sock, {"ok": False, "error": "The user ended the remote control in PsyTags."})
            sock.disconnectFromServer()

    def _on_connection(self) -> None:
        while self.server.hasPendingConnections():
            sock = self.server.nextPendingConnection()
            buf = bytearray()
            sock.readyRead.connect(lambda s=sock, b=buf: self._read(s, b))
            sock.disconnected.connect(lambda s=sock: self._gone(s))
            if sock.bytesAvailable():
                self._read(sock, buf)

    def _gone(self, sock: QLocalSocket) -> None:
        if sock is self.client:
            self.client = None
            self.active_changed.emit(False)
        sock.deleteLater()

    def _read(self, sock: QLocalSocket, buf: bytearray) -> None:
        buf.extend(bytes(sock.readAll()))
        while b"\n" in buf:
            line, _, rest = bytes(buf).partition(b"\n")
            buf[:] = rest
            try:
                msg = json.loads(line.decode("utf-8"))
            except ValueError:
                msg = None
            if not isinstance(msg, dict):
                self._send(sock, {"ok": False, "error": "Not a JSON object."})
                continue
            if sock is not self.client:
                self._hello(sock, msg)
                if sock is not self.client:
                    return
                continue
            try:
                result = self.handle(str(msg.get("cmd", "")), msg.get("args") or {})
                self._send(sock, {"ok": True, "result": result})
            except Refused as e:
                self._send(sock, {"ok": False, "error": str(e)})

    def _hello(self, sock: QLocalSocket, msg: dict) -> None:
        if self.refused:
            error = "The user ended the remote control in PsyTags. It works again after PsyTags restarts."
        elif not secrets.compare_digest(str(msg.get("token", "")), self._token):
            error = "Wrong token."
        elif self.client is not None:
            error = "Another program controls PsyTags already."
        else:
            self.client = sock
            self._send(sock, {"ok": True, "result": {"app": "PsyTags", "version": __version__}})
            self.active_changed.emit(True)
            return
        self._send(sock, {"ok": False, "error": error})
        sock.disconnectFromServer()

    @staticmethod
    def _send(sock: QLocalSocket, msg: dict) -> None:
        sock.write((json.dumps(msg, ensure_ascii=False) + "\n").encode("utf-8"))
        sock.flush()

    # ------------------------------------------------------------------ commands
    def handle(self, cmd: str, args: dict):
        fn = getattr(self, f"cmd_{cmd}", None)
        if fn is None:
            raise Refused(f"Unknown command: {cmd}")
        return fn(self.current(), **args)

    def _waiting_for(self, w) -> str:
        """What keeps the window from taking a new step, or ""."""
        dialog = QApplication.activeModalWidget()
        if dialog is not None:
            return f"a window is open and waits for the user: {dialog.windowTitle() or 'PsyTags'}"
        if self.busy:
            return f"the step {self.busy} is still running"
        if w._loader_thread is not None:
            return "the files are still loading"
        return ""

    def _free(self, w) -> None:
        waiting = self._waiting_for(w)
        if waiting:
            raise Refused(f"PsyTags is busy: {waiting}.")

    def cmd_status(self, w) -> dict:
        undo, redo = w.undo.undo_ops, w.undo.redo_ops
        out = {"folder": w.current_dir, "files": len(w.model.rows), "selected": len(w.view.selected_rows()),
               "busy": self._waiting_for(w), "message": w.status_msg.text(),
               "undo": undo[-1].label if undo else "", "redo": redo[-1].label if redo else ""}
        if self.last_result is not None:
            out["last_result"] = self.last_result
        if w._last_batch:
            from ..websources import albumauto
            done, check, still_open = albumauto.run_counts(w._last_batch)
            out["last_run"] = {"done": done, "to_check": check, "open": still_open,
                               "albums": [survey.entry_record(e) for e in w._last_batch]}
        return out

    def cmd_list_files(self, w, offset: int = 0, limit: int = 200) -> dict:
        rows = w.model.rows
        chosen = set(w.view.selected_rows())
        part = range(max(0, int(offset)), min(len(rows), max(0, int(offset)) + max(1, min(int(limit), 1000))))
        return {"total": len(rows), "offset": part.start, "files": [file_record(rows[r], r in chosen) for r in part]}

    def cmd_load(self, w, paths: list, add: bool = False) -> dict:
        self._free(w)
        missing = [p for p in paths if not os.path.exists(p)]
        if missing or not paths:
            raise Refused(f"Not found: {', '.join(missing) or '(no path)'}")
        w.message(tr("Ferngesteuert: {1}", tr("Ordner hinzufügen") if add else tr("Ordner öffnen")), 8000)
        w.load_paths(list(paths), bool(add))
        return {"loading": True}

    def cmd_select(self, w, folder: str = "", paths: list | None = None, everything: bool = False) -> dict:
        rows = w.model.rows
        if everything:
            w.view.selectAll()
        else:
            if folder:
                key = os.path.normcase(os.path.realpath(folder))
                chosen = [t for t in rows if os.path.normcase(os.path.realpath(album_root(t.folder))) == key]
            else:
                keys = {os.path.normcase(os.path.realpath(p)) for p in paths or []}
                chosen = [t for t in rows if os.path.normcase(os.path.realpath(t.path)) in keys]
            if not chosen:
                w.view.clearSelection()
            else:
                w.view.select_tracks(chosen)
        return {"selected": len(w.view.selected_rows())}

    def cmd_run(self, w, step: str) -> dict:
        attr = STEPS.get(step)
        if attr is None:
            raise Refused(f"Unknown step: {step}. Known: {', '.join(STEPS)}")
        self._free(w)
        action = getattr(w, attr)
        if not action.isEnabled():
            needs = "files selected" if not step.endswith("_all") and step not in ("undo", "redo", "summary") \
                else "files in the list" if step.endswith("_all") else "something to do"
            raise Refused(f"The step {step} needs {needs} first.")
        self.busy = step
        QTimer.singleShot(0, lambda: self._trigger(w, step, action))
        return {"started": step}

    def _trigger(self, w, step: str, action) -> None:
        label = action.text().replace("&", "").removesuffix("...")
        w.message(tr("Ferngesteuert: {1}", label))
        w.topbar.flash(action)
        try:
            action.trigger()
        finally:
            self.busy = ""

    # ------------------------------------------------------------------ hands of an agent
    def _files_of(self, w, folder: str = "", paths: list | None = None) -> list:
        """The listed files of the album whose own folder this is, or the given files."""
        rows = w.model.rows
        if folder:
            key = os.path.normcase(os.path.realpath(folder))
            chosen = [t for t in rows if os.path.normcase(os.path.realpath(album_root(t.folder))) == key]
        else:
            keys = {os.path.normcase(os.path.realpath(p)) for p in paths or []}
            chosen = [t for t in rows if os.path.normcase(os.path.realpath(t.path)) in keys]
        if not chosen:
            raise Refused("None of these files is in the list. Open the folder first.")
        return chosen

    def _free_to_write(self, w) -> None:
        self._free(w)
        if w.panel.dirty:
            raise Refused("The tag panel holds input that is not saved yet. The user has to save or discard it.")

    def cmd_set_tags(self, w, fields: dict, folder: str = "", paths: list | None = None) -> dict:
        self._free_to_write(w)
        tracks = self._files_of(w, folder, paths)
        clean = {}
        for key, value in (fields or {}).items():
            name = str(key).strip().upper()
            if not _FIELD.fullmatch(name):
                raise Refused(f"Not a field name: {key}")
            clean[name] = [str(v) for v in value] if isinstance(value, list) else "" if value is None else str(value)
        if not clean:
            raise Refused("No fields given.")
        label = tr("Ferngesteuert: {1}", ", ".join(clean))
        w.message(label, 8000)
        w.view.select_tracks(tracks)

        def mutate(t):
            for name, value in clean.items():
                t.set(name, value)
        with w._undo_group(label):
            written = w._write(label, tracks, mutate)
        errors = list(w._group_errors)
        w.panel.load(w.view.selected_tracks())
        return {"files": len(tracks), "written": written, "errors": errors}

    def cmd_apply_release(self, w, release_id: str, folder: str) -> dict:
        self._free_to_write(w)
        if not _MBID.fullmatch(str(release_id).strip()):
            raise Refused(f"Not a MusicBrainz release ID: {release_id}")
        tracks = self._files_of(w, folder)
        self.busy, self.last_result = "apply_release", None
        QTimer.singleShot(0, lambda: self._apply(w, str(release_id).strip().lower(), tracks))
        return {"started": "apply_release"}

    def _apply(self, w, release_id: str, tracks: list) -> None:
        """Like the automatic for one album, with the release given: the files are matched to its
        tracks the same way, and only a certain match is written."""
        from ..websources import albumauto, albummatch, musicbrainz
        try:
            w.message(tr("Ferngesteuert: {1}", "MusicBrainz"))
            w.view.select_tracks(tracks)
            src = musicbrainz.Source()
            row = {"_url": release_id}
            found = w._background(tr("Ferngesteuert: {1}", "MusicBrainz"),
                                  lambda: albumauto.for_tracks(src.album(row), tracks))
            release = albumauto.to_release(found, row, False, w.opts.prefer_digital)
            year = (tracks[0].get("YEAR") or [""])[0][:4]
            decision = albummatch.decide(albumauto.file_infos(tracks), [release], year)
            if decision.match is None:
                self.last_result = {"step": "apply_release", "ok": False, "reason": decision.reason}
                return
            match = decision.match
            with w._undo_group(albumauto.album_title(tracks)):
                cover, genres = w._import_match(src, match, interactive=False)
            errors = list(w._group_errors)
            if not errors:
                w._note_in_summary(src.name, tracks, (cover, genres), list(match.leftover_keys))
                w._auto_done.update({id(t): t for t in tracks})
            self.last_result = {"step": "apply_release", "ok": not errors, "release": albumauto.release_label(match),
                                "files_without_track": [t.filename for t in match.leftover_keys],
                                "cover_failed": cover or "", "genres_failed": genres or "", "errors": errors}
        except Exception as e:                  # reported to the client, the window goes on
            self.last_result = {"step": "apply_release", "ok": False,
                                "reason": (str(e) or type(e).__name__).splitlines()[0]}
        finally:
            self.busy = ""

    def cmd_cancel(self, w) -> dict:
        """Stop a running step that has a progress window, as its Cancel button would."""
        from .mainwindow import _StayingProgress
        running = [d for d in w.findChildren(_StayingProgress) if d.isVisible() and not d.stop.is_set()]
        if not running:
            raise Refused("Nothing is running that can be stopped.")
        for dialog in running:
            dialog.request_stop()
        return {"stopping": len(running)}
