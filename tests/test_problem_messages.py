"""What a message says when a source fails: words for people, the technical text behind Details."""
import unittest
import urllib.error
from types import SimpleNamespace as NS
from unittest import mock

from PySide6.QtWidgets import QApplication, QMessageBox

from psytags.ui import problems
from psytags.websources import http, lastfm, musicbrainz

app = QApplication.instance() or QApplication([])
TECHNICAL = "HTTP 403 Forbidden: https://api.example.com/release/1?api_key=secret&fmt=json\n<html>denied</html>"


def _forbidden():
    error = http.FetchError(TECHNICAL, "Example hat die Anfrage abgelehnt")
    error.__cause__ = urllib.error.HTTPError("https://api.example.com/", 403, "Forbidden", None, None)
    return error


class ProblemTest(unittest.TestCase):
    def _shown(self, error, retry=False, answer=QMessageBox.StandardButton.Cancel):
        """(result, text, details) of the message."""
        seen = []

        def run(box):
            seen.append((box.text(), box.detailedText()))
            return answer
        with mock.patch.object(QMessageBox, "exec", run):
            result = problems.show(None, "Example", error, retry)
        return (result, *seen[0])

    def test_the_text_is_for_people_and_the_details_hold_no_key(self):
        _result, text, details = self._shown(_forbidden())
        self.assertEqual(text, "Example hat die Anfrage abgelehnt")
        self.assertIn("HTTP 403 Forbidden", details)
        self.assertNotIn("secret", details)

    def test_an_error_without_more_to_say_has_no_details(self):
        self.assertEqual(self._shown(OSError("Kein Platz"))[1:], ("Kein Platz", ""))
        self.assertEqual(self._shown(TimeoutError())[1], "TimeoutError")

    def test_retry_is_told_apart_from_cancel(self):
        self.assertTrue(self._shown(_forbidden(), True, QMessageBox.StandardButton.Retry)[0])
        self.assertFalse(self._shown(_forbidden(), True)[0])

    def test_lastfm_keeps_the_words_of_the_error(self):
        with mock.patch.object(lastfm, "_fetch", side_effect=_forbidden()), \
                self.assertRaises(lastfm.LastfmError) as caught:
            lastfm._top_tags("album.gettoptags", "key")
        self.assertEqual(problems.plain(caught.exception), "Example hat die Anfrage abgelehnt")

    def test_an_own_server_that_refuses_is_not_called_unreachable(self):
        settings = NS(value=lambda key, default="": "https://mb.example.com/mirror" if key == "options/mb_server" else default)
        with mock.patch.object(musicbrainz.config, "settings", return_value=settings), \
                mock.patch.object(http, "fetch", side_effect=_forbidden()), self.assertRaises(http.FetchError) as caught:
            musicbrainz._get(f"{musicbrainz.API}1")
        self.assertIn("hat die Anfrage abgelehnt", caught.exception.plain)
        self.assertIn("Adresse in den Optionen", caught.exception.plain)

    def test_the_window_hands_the_error_to_the_message(self):
        from psytags.ui import mainwindow
        w = mainwindow.MainWindow()
        self.addCleanup(w.deleteLater)
        with mock.patch.object(mainwindow.problems, "show") as show, \
                mock.patch.object(w, "_background", side_effect=_forbidden()):
            w.fetch_cover_from_source([NS(get=lambda name: ["x"], path="a")], interactive=True)
        self.assertIsInstance(show.call_args.args[2], http.FetchError)


class ClosedWindowTest(unittest.TestCase):
    def test_a_job_that_ends_after_the_window_is_gone_is_silent(self):
        from psytags.ui.dialogs import tagsources, update
        for job in (update.Work(lambda _progress: 1), update.Work(lambda _progress: 1 / 0),
                    tagsources._Job(lambda: 1), tagsources._Job(lambda: 1 / 0)):
            job.sig = NS(done=NS(emit=mock.Mock(side_effect=RuntimeError("Signal source has been deleted"))),
                         progress=NS(emit=None))
            job.run()


if __name__ == "__main__":
    unittest.main()
