"""An own MusicBrainz server from the options."""
import json
import os
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace as NS
from unittest import mock

from psytags.websources import albumauto, musicbrainz


class _Server:
    def __init__(self):
        seen = self.seen = []

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append(self.path)
                body = json.dumps({"releases": [], "count": 0}).encode()
                self.send_response(200)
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
