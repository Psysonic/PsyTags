"""Linking the AcoustID account in the options: connect, wait for the browser, disconnect."""
import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication

from psytags import config
from psytags.websources import acoustid
from psytags.websources.acoustid import Link

app = QApplication.instance() or QApplication([])


def _now(fn, cb):
    """run_async without a thread: the answer arrives at once."""
    cb(fn())
    return None


class LinkRowTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        p = mock.patch.object(config, "config_dir", lambda: d)
        p.start()
        self.addCleanup(p.stop)
        q = mock.patch("psytags.ui.dialogs.acoustidlink.run_async", _now)
        q.start()
        self.addCleanup(q.stop)

    def _row(self, states=("approved",), fail=False):
        from psytags.ui.dialogs.acoustidlink import AcoustIDLink
        self.opened = []
        answers = list(states)

        def request():
            if fail:
                raise acoustid.AcoustIDError("offline")
            return Link("Uz0", "https://acoustid.org/link?code=AB", "AB", "")
        return AcoustIDLink(open_url=self.opened.append, request=request, state=lambda key: answers.pop(0))

    def test_without_a_key_it_offers_to_connect(self):
        row = self._row()
        self.assertEqual(row.state, "none")
        self.assertEqual(row.button.objectName(), "DialogPrimary")

    def test_connecting_opens_the_browser_and_keeps_the_key_once_approved(self):
        row = self._row(states=("pending", "approved"))
        row.button.click()
        self.assertEqual(self.opened, ["https://acoustid.org/link?code=AB"])
        self.assertEqual(row.state, "waiting")
        self.assertIn("AB", row.text.text())
        self.assertEqual(acoustid.user_key(), "")
        row._poll()
        self.assertEqual(row.state, "waiting")
        row._poll()
        self.assertEqual(row.state, "linked")
        self.assertEqual(acoustid.user_key(), "Uz0")
        self.assertFalse(row.timer.isActive())

    def test_a_declined_link_says_so_and_keeps_no_key(self):
        row = self._row(states=("declined",))
        row.button.click()
        row._poll()
        self.assertEqual(row.state, "failed")
        self.assertIn("abgelehnt", row.text.text())
        self.assertEqual(acoustid.user_key(), "")

    def test_no_answer_from_acoustid_is_a_plain_message(self):
        row = self._row(fail=True)
        row.button.click()
        self.assertEqual(row.state, "failed")
        self.assertIn("nicht erreichbar", row.text.text())
        self.assertEqual(self.opened, [])

    def test_disconnecting_forgets_the_key(self):
        acoustid.set_user_key("Uz0")
        row = self._row()
        self.assertEqual(row.state, "linked")
        row.button.click()
        self.assertEqual(row.state, "none")
        self.assertEqual(acoustid.user_key(), "")

    def test_canceling_the_wait_stops_the_checks(self):
        row = self._row(states=("pending",))
        row.button.click()
        row.button.click()
        self.assertEqual(row.state, "none")
        self.assertFalse(row.timer.isActive())


if __name__ == "__main__":
    unittest.main()
