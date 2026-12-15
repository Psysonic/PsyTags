"""An own MusicBrainz server from the options."""
import json
import os
import tempfile
import threading
import time
import traceback
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace as NS
from unittest import mock

from psytags.websources import albumauto, musicbrainz


class _Server:
    """Answers with an empty list, or with ``status`` and a page that repeats the path
    asked for; ``page``: such a page even with status 200."""
    def __init__(self, status=200, page=False):
        seen = self.seen = []

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append(self.path)
                body = json.dumps({"releases": [], "count": 0}).encode() if status == 200 and not page else \
                    f"Cannot GET {self.path}".encode()
                self.send_response(status)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass
        self.http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.port = self.http.server_port

    def close(self):
        self.http.shutdown()
        self.http.server_close()


class ServerTest(unittest.TestCase):
    def _settings(self, value):
        return mock.patch.object(musicbrainz.config, "settings",
                                 return_value=NS(value=lambda key, default="": value))

    def test_the_address_is_cleaned_up(self):
        for given, expected in (("", "https://musicbrainz.org"), ("  ", "https://musicbrainz.org"),
                                ("mb.local:5000", "http://mb.local:5000"),
                                ("https://mb.example.com/ws/2/", "https://mb.example.com")):
            with self._settings(given):
                self.assertEqual(musicbrainz.server(), expected)

    def test_requests_go_to_the_own_server_without_a_pause(self):
        server = _Server()
        try:
            with self._settings(f"127.0.0.1:{server.port}"), \
                    mock.patch.dict(musicbrainz.http._cache, clear=True):
                start = time.monotonic()
                for i in range(3):
                    musicbrainz._get(f"{musicbrainz.API}?query=release:{i}&fmt=json")
                took = time.monotonic() - start
        finally:
            server.close()
        self.assertEqual(len(server.seen), 3)
        self.assertTrue(all(p.startswith("/ws/2/release/") for p in server.seen))
        self.assertLess(took, 1.5)                  # musicbrainz.org would need two seconds of pauses

    def test_the_note_on_the_limit_only_for_musicbrainz_org(self):
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication([])
        from psytags.websources import tagorder
        from psytags.ui import mainwindow
        with mock.patch.object(tagorder, "ready", return_value=[tagorder.MUSICBRAINZ]):
            with self._settings(""):
                self.assertIn("pro Sekunde", mainwindow.musicbrainz_limit_hint())
            with self._settings("mb.local:5000"):
                self.assertEqual(mainwindow.musicbrainz_limit_hint(), "")
        with mock.patch.object(tagorder, "ready", return_value=[]), self._settings(""):
            self.assertEqual(mainwindow.musicbrainz_limit_hint(), "")

    def test_the_saved_option_is_the_one_asked_also_below_a_path(self):
        from psytags import config
        from psytags.websources import http
        asked = []
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(config, "config_dir", return_value=folder), \
                mock.patch.object(http, "musicbrainz_servers", set()), \
                mock.patch.object(http, "fetch", side_effect=lambda url: asked.append(url) or "{}"):
            o = config.Options.load()
            o.mb_server = "https://mb.example.com/mirror/"
            o.save()
            musicbrainz._get(f"{musicbrainz.API}?query=x")
            self.assertEqual(asked, ["https://mb.example.com/mirror/ws/2/release/?query=x"])
            self.assertEqual(http.describe(asked[0]), "MusicBrainz: Suche")
            self.assertEqual(http._service(asked[0]), "MusicBrainz")
            self.assertEqual(http._service("https://other.example.com/ws/2/x"), "other.example.com")

    def test_an_unreachable_own_server_is_named_without_its_address(self):
        from psytags.websources import http
        address = "https://mb.example.com/mirror"
        for error in (http.FetchError("Verbindung zu mb.example.com abgebrochen"),
                      http.FetchError(f"HTTP 403 Forbidden: {address}/ws/2/release/")):
            with self._settings(address), mock.patch.object(http, "fetch", side_effect=error), \
                    self.assertRaises(http.FetchError) as caught:
                musicbrainz._get(f"{musicbrainz.API}?query=x")
            self.assertIn("Adresse in den Optionen", caught.exception.plain)
            self.assertNotIn(address, str(caught.exception))
        missing = http.NotFound(f"HTTP 404 Not Found: {address}/ws/2/release/", "nothing")
        with self._settings(address), mock.patch.object(http, "fetch", side_effect=missing), \
                self.assertRaises(http.NotFound) as caught:
            musicbrainz._get(f"{musicbrainz.API}?query=x")
        self.assertEqual(caught.exception.plain, "nothing")
        self.assertNotIn(address, str(caught.exception))
        with self._settings(""), mock.patch.object(http, "fetch", side_effect=error), \
                self.assertRaises(http.FetchError) as caught:
            musicbrainz._get(f"{musicbrainz.API}?query=x")
        self.assertIs(caught.exception, error)

    def _trace(self, address):
        """(error, what the log file would hold of it)"""
        from psytags.websources import http
        with self._settings(address), mock.patch.dict(http._cache, clear=True), \
                mock.patch.object(http, "RETRY_WAITS", ()), \
                mock.patch.object(musicbrainz, "busy_waits", return_value=[]), \
                self.assertRaises(http.FetchError) as caught:
            musicbrainz._get(f"{musicbrainz.API}?query=x")
        return caught.exception, "".join(traceback.format_exception(caught.exception))

    def test_no_part_of_the_address_reaches_the_log(self):
        for status in (400, 401, 403, 404, 500, 503):
            server = _Server(status)
            try:
                with self.subTest(status=status):
                    error, trace = self._trace(f"http://127.0.0.1:{server.port}/private-path")
                    self.assertNotIn("private-path", trace)
                    self.assertNotIn("127.0.0.1", trace)
                    self.assertIn(f"HTTP {status}", str(error))
            finally:
                server.close()
        for address in ("http://127.0.0.1:1/private-path", "http://127.0.0.1:1/private path", "htp://127.0.0.1/private-path",
                        "http://127.0.0.1:private/ws/2", "http://name:private@127.0.0.1:1", "http://[private"):
            with self.subTest(address=address):
                error, trace = self._trace(address)
                self.assertNotIn("private", trace)
                self.assertNotIn("127.0.0.1", trace)
                self.assertIn("Adresse in den Optionen", error.plain)

    def test_an_unreadable_answer_does_not_reach_the_log(self):
        server = _Server(page=True)
        try:
            error, trace = self._trace(f"http://127.0.0.1:{server.port}/private-path")
        finally:
            server.close()
        self.assertNotIn("private-path", trace)
        self.assertIn("keine lesbare Antwort", error.plain)

    def test_the_log_still_says_why_the_server_was_not_reached(self):
        _error, trace = self._trace("http://127.0.0.1:1/private-path")
        self.assertIn("ConnectionRefusedError", trace)

    def test_an_unreadable_address_is_no_crash(self):
        with self._settings("http://[x"):
            self.assertFalse(musicbrainz.uses_official())
            with self.assertRaises(musicbrainz.http.FetchError):
                musicbrainz._get(f"{musicbrainz.API}?query=x")

    def test_an_edition_that_fails_ends_the_album(self):
        def album(row):
            if row == 2:
                raise musicbrainz.http.FetchError("x")
            return row
        with self.assertRaises(musicbrainz.http.FetchError):
            list(albumauto._load_editions(NS(workers=4, album=album), [1, 2, 3]))

    def test_one_edition_at_a_time_on_musicbrainz_org(self):
        with self._settings(""):
            self.assertEqual(musicbrainz.Source().workers, 1)
        with self._settings("mb.local:5000"):
            self.assertGreater(musicbrainz.Source().workers, 1)

    def test_editions_are_asked_at_once_and_keep_their_order(self):
        together = threading.Barrier(3, timeout=5)      # breaks unless three run at once

        def album(row):
            together.wait()
            return row * 10
        self.assertEqual(list(albumauto._load_editions(NS(workers=4, album=album), [1, 2, 3])), [10, 20, 30])

    def test_one_at_a_time_by_default(self):
        self.assertEqual(list(albumauto._load_editions(NS(album=lambda row: row), [1, 2])), [1, 2])

    def test_the_field_has_room_for_an_address_and_a_name(self):
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication([])
        from psytags.config import Options
        from psytags.ui.dialogs.options import OptionsDialog
        dialog = OptionsDialog(Options())
        field = dialog.mb_server
        self.assertEqual(field.accessibleName(), "MusicBrainz-Server")
        self.assertGreaterEqual(field.minimumWidth(), 300)      # fixed: fonts differ between test machines
        dialog.deleteLater()

    def test_the_option_is_kept(self):
        from psytags import config
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(config, "config_dir", return_value=folder):
            o = config.Options.load()
            o.mb_server = "http://mb.local:5000"
            o.save()
            self.assertEqual(config.Options.load().mb_server, "http://mb.local:5000")
            self.assertTrue(os.listdir(folder))


if __name__ == "__main__":
    unittest.main()
