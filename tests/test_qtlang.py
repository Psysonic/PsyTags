"""Qt's own buttons (Cancel, Yes, No) follow the language of the app, and errors of a server
reach the summary in words, without code or address."""
import os
import unittest
import urllib.error
from io import BytesIO
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QMessageBox

from psytags.ui import qtlang
from psytags.websources import http


def _cancel_text() -> str:
    box = QMessageBox()
    button = box.addButton(QMessageBox.StandardButton.Cancel)
    text = button.text()
    box.deleteLater()
    return text


class QtLanguageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def tearDown(self):
        qtlang.apply(self.app, "en")

    def test_german_cancel_says_abbrechen(self):
        self.assertTrue(qtlang.apply(self.app, "de"))
        self.assertEqual(_cancel_text(), "Abbrechen")

    def test_back_to_english_drops_the_translation(self):
        qtlang.apply(self.app, "de")
        qtlang.apply(self.app, "en")
        self.assertEqual(_cancel_text(), "Cancel")

    def test_norwegian_and_chinese_find_their_files(self):
        for lang in ("nb", "zh", "fr", "ja"):
            with self.subTest(lang=lang):
                self.assertTrue(qtlang.apply(self.app, lang))

    def test_a_language_without_a_file_stays_english(self):
        self.assertFalse(qtlang.apply(self.app, "xx"))
        self.assertEqual(_cancel_text(), "Cancel")


def _http_error(code: int, url: str):
    return urllib.error.HTTPError(url, code, "Reason", {}, BytesIO(b"{}"))


class PlainErrorTests(unittest.TestCase):
    def _fail(self, code, url):
        with mock.patch.object(http.urllib.request, "urlopen", side_effect=_http_error(code, url)):
            with self.assertRaises(http.FetchError) as caught:
                http.fetch_bytes(url)
        return caught.exception

    def test_a_404_says_in_words_who_found_nothing(self):
        e = self._fail(404, "https://api.discogs.com/releases/af47ef1a-9757")
        self.assertIsInstance(e, http.NotFound)
        self.assertEqual(e.plain, "Discogs hat dazu nichts gefunden")
        self.assertIn("HTTP 404", str(e))                 # the details stay for the log

    def test_no_code_or_address_in_the_words(self):
        for code in (400, 403, 404, 503):
            with self.subTest(code=code):
                e = self._fail(code, "https://musicbrainz.org/ws/2/release/x")
                self.assertNotIn("HTTP", e.plain)
                self.assertNotIn("https://", e.plain)
                self.assertIn("MusicBrainz", e.plain)

    def test_an_error_made_by_hand_keeps_its_text(self):
        self.assertEqual(http.FetchError("Discogs lehnt den Token ab").plain, "Discogs lehnt den Token ab")


class SummaryReasonTests(unittest.TestCase):
    def test_the_run_writes_the_plain_words(self):
        from types import SimpleNamespace
        from psytags.ui.mainwindow import MainWindow
        win = mock.MagicMock()
        win._tag_fallback.return_value = []
        error = http.NotFound("HTTP 404 Not Found: https://api.discogs.com/releases/1", "Discogs hat dazu nichts gefunden")
        win._background.side_effect = error
        tracks = [SimpleNamespace(get=lambda n: ["A"], folder="f", filename="1.mp3")]
        with mock.patch("psytags.websources.albumauto.album_title", return_value="Band - Album"):
            entry = MainWindow._auto_one(win, SimpleNamespace(name="Discogs"), tracks)
        self.assertEqual(entry.detail, "Discogs hat dazu nichts gefunden")


if __name__ == "__main__":
    unittest.main()
