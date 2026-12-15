"""The automatic run and songs that already have moods."""
import unittest
from types import SimpleNamespace as NS
from unittest import mock

from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])


class MoodSkipTest(unittest.TestCase):
    def setUp(self):
        from psytags.ui import mainwindow
        self.w = mainwindow.MainWindow()
        self.addCleanup(self.w.deleteLater)
        self.w.opts.auto_moods = True
        self.own = NS(get=lambda name: ["Calm"] if name == "MOOD" else [], path="a")
        self.bare = NS(get=lambda name: [], path="b")
        self.foreign = NS(get=lambda name: ["Autumnal"] if name == "MOOD" else [], path="c")

    def _run(self, setting, answer=None, songs=None):
        """The songs the automatic run analyzes, and how often it asked."""
        songs = songs or [self.own, self.bare, self.foreign]
        analyzed = []
        self.w.opts.mood_existing = setting
        self.w._auto_done = {id(songs[0]): songs[0]}
        with mock.patch("psytags.websources.albumauto.group_albums", return_value=[songs]), \
                mock.patch.object(self.w, "_ask_moods_again", return_value=answer) as ask, \
                mock.patch.object(self.w, "analyze_moods", side_effect=lambda ts: analyzed.extend(ts) or False):
            self.w.auto_all_albums()
        return analyzed, ask.call_args_list

    def test_keep_and_again_are_not_asked(self):
        self.assertEqual(self._run("keep"), ([self.bare, self.foreign], []))
        self.assertEqual(self._run("again"), ([self.own, self.bare, self.foreign], []))

    def test_the_question_names_the_songs_and_decides(self):
        self.assertEqual(self._run("ask", True), ([self.own, self.bare, self.foreign], [mock.call(1, 3)]))
        self.assertEqual(self._run("ask", None), ([], [mock.call(1, 3)]))
        self.assertEqual(self._run("ask", False), ([self.bare, self.foreign], [mock.call(1, 3)]))

    def test_songs_kept_once_are_not_asked_about_again(self):
        self._run("ask", False)
        self.assertEqual(self._run("ask", True), ([self.bare, self.foreign], []))

    def test_no_question_without_moods_of_the_analysis(self):
        self.assertEqual(self._run("ask", None, [self.bare, self.foreign]), ([self.bare, self.foreign], []))

    def test_the_option_asks_by_default_and_is_kept(self):
        from psytags.config import Options
        from psytags.ui.dialogs.options import OptionsDialog
        self.assertEqual(Options().mood_existing, "ask")
        dialog = OptionsDialog(Options(mood_existing="keep"))
        self.assertEqual(dialog.mood_existing.currentData(), "keep")
        dialog.deleteLater()

    def test_moods_of_the_analysis_are_told_from_others(self):
        from psytags.moodanalysis import is_own
        for values in (["Dark", "Heavy"], ["Dark; Heavy"], ["Dark/Heavy"]):
            self.assertTrue(is_own(values), values)
        for values in ([], [""], ["Autumnal"], ["Dark", "Autumnal"]):
            self.assertFalse(is_own(values), values)


if __name__ == "__main__":
    unittest.main()
