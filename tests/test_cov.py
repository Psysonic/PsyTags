"""Covers picked on COV: the site address and the local handover."""
import http.client
import json
import threading
import time
import unittest
import urllib.parse

from psytags.websources import cov
from psytags.websources import http as wshttp

COVER = b"\xff\xd8\xff" + b"0" * 64


def _request(port, method, path, body=None, origin=cov.ORIGIN, timeout=5):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    headers = {"Content-Type": "application/json"}
    if origin:
        headers["Origin"] = origin
    conn.request(method, path, body=json.dumps(body) if body is not None else None, headers=headers)
    response = conn.getresponse()
    try:
        return response.status, response.read().decode(), dict(response.getheaders())
    finally:
        conn.close()


class SiteUrlTests(unittest.TestCase):
    def test_search_and_connection_are_in_the_address(self):
        url = cov.site_url("Band", "Album & More", 50123, "Pick a cover")
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
        self.assertTrue(url.startswith(cov.SITE + "/?"))
        self.assertEqual(query["artist"], ["Band"])
        self.assertEqual(query["album"], ["Album & More"])
        self.assertEqual(query["remote.port"], ["50123"])
        self.assertTrue(query["remote.agent"][0].startswith("PsyTags/"))
        self.assertEqual(query["remote.text"], ["Pick a cover"])

    def test_an_empty_artist_is_left_out(self):
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(cov.site_url(" ", "Album", 50123, "x")).query)
        self.assertNotIn("artist", query)


class MessageTests(unittest.TestCase):
    def test_only_https_addresses_are_loaded(self):
        self.assertEqual(cov.image_url({"bigCoverUrl": "https://img.example.com/1.jpg"}),
                         "https://img.example.com/1.jpg")
        self.assertEqual(cov.image_url({"bigCoverUrl": "file:///etc/passwd"}), "")
        self.assertEqual(cov.image_url({}), "")
        self.assertEqual(cov.image_url("nonsense"), "")

    def test_source_ids_become_the_names_the_site_shows(self):
        self.assertEqual(cov.source_name({"source": "amazonmusic"}), "Amazon Music")
        self.assertEqual(cov.source_name({"source": "qobuz"}), "Qobuz")
        self.assertEqual(cov.source_name({"source": "newshop"}), "Newshop")
        self.assertEqual(cov.source_name({"source": {"id": "x"}}), "")
        self.assertEqual(cov.source_name({}), "")


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.fetched = []

        def fetch(url):
            self.fetched.append(url)
            return COVER
        self.bridge = cov.Bridge(fetch)
        self.port = self.bridge.start()

    def tearDown(self):
        self.bridge.stop()

    def _pick_in_background(self, body):
        box = {}

        def run():
            box["status"], box["text"], _h = _request(self.port, "POST", "/remote/pick", body)
        th = threading.Thread(target=run)
        th.start()
        return th, box

    def test_a_taken_pick_answers_ok(self):
        th, box = self._pick_in_background({"type": "pick", "action": "primary", "source": "qobuz",
                                            "bigCoverUrl": "https://img.example.com/big.jpg"})
        pick = self.bridge.picks.get(timeout=5)
        self.assertEqual((pick.data, pick.source), (COVER, "Qobuz"))
        pick.reply(None)
        th.join(5)
        self.assertEqual(box["status"], 200)
        self.assertEqual(self.fetched, ["https://img.example.com/big.jpg"])

    def test_a_refused_pick_shows_the_reason_on_the_site(self):
        th, box = self._pick_in_background({"bigCoverUrl": "https://img.example.com/small.jpg"})
        self.bridge.picks.get(timeout=5).reply("Too small")
        th.join(5)
        self.assertEqual((box["status"], box["text"]), (409, "Too small"))

    def test_a_pick_without_address_is_refused_before_loading(self):
        status, _text, _h = _request(self.port, "POST", "/remote/pick", {"type": "pick"})
        self.assertEqual(status, 400)
        self.assertEqual(self.fetched, [])
        self.assertTrue(self.bridge.picks.empty())

    def test_other_websites_cannot_hand_over_a_cover(self):
        status, _t, headers = _request(self.port, "POST", "/remote/pick",
                                           {"bigCoverUrl": "https://img.example.com/x.jpg"},
                                           origin="https://evil.example.com")
        self.assertEqual(status, 404)
        self.assertNotIn("Access-Control-Allow-Origin", headers)
        self.assertEqual(self.fetched, [])

    def test_preflight_allows_the_site_and_the_private_network(self):
        status, _t, headers = _request(self.port, "OPTIONS", "/remote/pick")
        self.assertEqual(status, 204)
        self.assertEqual(headers["Access-Control-Allow-Origin"], cov.ORIGIN)
        self.assertEqual(headers["Access-Control-Allow-Private-Network"], "true")

    def test_stop_answers_the_lifeline_so_the_page_closes(self):
        box = {}

        def run():
            box["status"], box["text"], _h = _request(self.port, "GET", "/lifeline", timeout=10)
        th = threading.Thread(target=run)
        th.start()
        time.sleep(0.5)
        self.bridge.stop()
        th.join(5)
        self.assertEqual((box["status"], box["text"]), (200, "ok"))

    def test_a_closed_tab_is_noticed_after_the_grace_time(self):
        self.assertFalse(self.bridge.tab_closed())          # nothing opened yet
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request("GET", "/lifeline", headers={"Origin": cov.ORIGIN})
        time.sleep(0.5)
        self.assertFalse(self.bridge.tab_closed())
        conn.close()                                        # the user closes the tab
        conn.sock = None
        old, cov.RELOAD_GRACE = cov.RELOAD_GRACE, 0.1
        try:
            deadline = time.monotonic() + 5
            while not self.bridge.tab_closed() and time.monotonic() < deadline:
                time.sleep(0.1)
            self.assertTrue(self.bridge.tab_closed())
        finally:
            cov.RELOAD_GRACE = old

    def test_a_failed_download_is_reported_to_the_site(self):
        def failing(url):
            raise wshttp.FetchError("HTTP 403 at img.example.com")
        self.bridge._fetch = failing
        status, text, _h = _request(self.port, "POST", "/remote/pick",
                                        {"bigCoverUrl": "https://img.example.com/x.jpg"})
        self.assertEqual((status, text), (502, "HTTP 403 at img.example.com"))


if __name__ == "__main__":
    unittest.main()


class PickFlowTests(unittest.TestCase):
    """The window side: what happens with a clicked cover."""

    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    @staticmethod
    def _jpeg(size):
        from PySide6.QtCore import QBuffer, QByteArray
        from PySide6.QtGui import QImage
        img = QImage(size, size, QImage.Format.Format_RGB32)
        img.fill(0x336699)
        ba = QByteArray()
        buf = QBuffer(ba)
        buf.open(QBuffer.OpenModeFlag.WriteOnly)
        img.save(buf, "JPG")
        return bytes(ba.data())

    def _run(self, picks, min_size=1000, stop_after=None):
        from unittest import mock
        from psytags.ui import mainwindow
        replies = []

        class FakeBridge:
            def __init__(self):
                import queue
                self.picks = queue.Queue()
                for data, source in picks:
                    pick = cov.Pick(data, source)
                    pick.reply = lambda error=None: replies.append(error)
                    self.picks.put(pick)
                self.stopped = False
            def start(self):
                return 50123
            def tab_closed(self):
                return self.picks.empty() and stop_after == "tab"
            def stop(self):
                self.stopped = True
        dlg = mock.MagicMock()
        dlg.stop.is_set.side_effect = lambda: stop_after == "cancel" and not replies
        win = mock.MagicMock()
        win._cover_min_size.return_value = min_size
        track = mock.MagicMock()
        track.get.side_effect = {"ALBUM": ["Album"], "ARTIST": ["Band"]}.get
        opened = []
        with mock.patch.object(cov, "Bridge", FakeBridge), \
                mock.patch.object(mainwindow, "_StayingProgress", return_value=dlg), \
                mock.patch.object(mainwindow.QDesktopServices, "openUrl", side_effect=opened.append), \
                mock.patch.object(mainwindow, "_store_front_cover", return_value="") as store:
            result = mainwindow.MainWindow._pick_on_cov(win, [track], 0, 1)
        return result, replies, store, opened, dlg

    def test_a_big_enough_cover_is_taken_and_the_site_told(self):
        big = self._jpeg(1200)
        result, replies, store, opened, dlg = self._run([(big, "Qobuz")])
        self.assertEqual(result, "COV (Qobuz)")
        self.assertEqual(replies, [None])
        self.assertEqual(store.call_args.args[2], big)
        self.assertIn("album=Album", opened[0].toString())
        dlg.finish.assert_called_once()

    def test_a_too_small_cover_is_refused_and_the_choice_goes_on(self):
        small, big = self._jpeg(300), self._jpeg(1200)
        result, replies, store, _o, _d = self._run([(small, "Deezer"), (big, "Apple Music")])
        self.assertEqual(result, "COV (Apple Music)")
        self.assertEqual(len(replies), 2)
        self.assertIn("300x300", replies[0])
        self.assertIsNone(replies[1])
        store.assert_called_once()

    def test_a_closed_tab_changes_nothing(self):
        result, replies, store, _o, _d = self._run([], stop_after="tab")
        self.assertIsNone(result)
        store.assert_not_called()

    def test_cancel_changes_nothing(self):
        result, _r, store, _o, _d = self._run([(self._jpeg(1200), "")], stop_after="cancel")
        self.assertIsNone(result)
        store.assert_not_called()
