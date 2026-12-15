"""The automatic run skips songs that already have moods."""
import unittest
from types import SimpleNamespace as NS
from unittest import mock

from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])


class MoodSkipTest(unittest.TestCase):
    def test_the_automatic_run_skips_songs_with_moods(self):
        from psytags.ui import mainwindow
        w = mainwindow.MainWindow()
        tagged = NS(get=lambda name: ["Calm"] if name == "MOOD" else [], path="a")
        bare = NS(get=lambda name: [], path="b")
        foreign = NS(get=lambda name: ["Autumnal"] if name == "MOOD" else [], path="c")
        asked = []
        with mock.patch("psytags.websources.albumauto.group_albums", return_value=[[tagged, bare, foreign]]), \
                mock.patch.object(w, "analyze_moods", side_effect=lambda ts: asked.extend(ts) or False):
            w._auto_done = {id(tagged): tagged}
            w.opts.auto_moods = True
            w.auto_all_albums()
        self.assertEqual(asked, [bare, foreign])
        w.deleteLater()

    def test_moods_of_the_analysis_are_told_from_others(self):
        from psytags.moodanalysis import is_own
        for values in (["Dark", "Heavy"], ["Dark; Heavy"], ["Dark/Heavy"]):
            self.assertTrue(is_own(values), values)
        for values in ([], [""], ["Autumnal"], ["Dark", "Autumnal"]):
            self.assertFalse(is_own(values), values)


if __name__ == "__main__":
    unittest.main()
