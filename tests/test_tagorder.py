"""The order of the tag sources: saved, used by the automatic, set in the options, the
assistant and the field of the Tags step."""
import os
import tempfile
import unittest
from types import SimpleNamespace as NS
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from psytags import config, survey
from psytags.config import Options
from psytags.ui.mainwindow import MainWindow
from psytags.websources import discogs, musicbrainz, tagorder


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        os.makedirs(os.path.join(folder.name, "data"))
        patcher = mock.patch.object(config, "config_dir", lambda: folder.name)
        patcher.start()
        self.addCleanup(patcher.stop)

    @staticmethod
    def token(value="abc"):
        config.settings().setValue(discogs.SETTING, value)


class OrderTests(Base):
    def test_musicbrainz_first_until_someone_changes_it(self):
        self.assertEqual(tagorder.arranged(), [("MusicBrainz", True), ("Discogs", True)])

    def test_order_and_switches_are_kept(self):
        tagorder.save_arrangement([("Discogs", True), ("MusicBrainz", False)])
        self.assertEqual(tagorder.arranged(), [("Discogs", True), ("MusicBrainz", False)])

    def test_an_unknown_saved_name_is_left_out_and_a_missing_one_joins_at_the_end(self):
        config.settings().setValue("tagorder/order", ["Gone", "Discogs"])
        self.assertEqual([n for n, _on in tagorder.arranged()], ["Discogs", "MusicBrainz"])

    def test_discogs_without_a_token_is_not_asked(self):
        self.assertEqual(tagorder.ready(), ["MusicBrainz"])
        self.token()
        self.assertEqual(tagorder.ready(), ["MusicBrainz", "Discogs"])

    def test_put_first_moves_it_up_and_switches_it_on(self):
        tagorder.save_arrangement([("MusicBrainz", True), ("Discogs", False)])
        tagorder.put_first("Discogs")
        self.assertEqual(tagorder.arranged(), [("Discogs", True), ("MusicBrainz", True)])

    def test_the_automatic_asks_discogs_first_when_it_stands_on_top(self):
        self.token()
        tagorder.put_first("Discogs")
        first, rest = tagorder.sources()
        self.assertEqual((first.name, [s.name for s in rest]), ("Discogs", ["MusicBrainz"]))
        first, rest = survey.default_sources()
        self.assertEqual(first.name, "Discogs")

    def test_with_nothing_to_ask_musicbrainz_stands_in(self):
        tagorder.save_arrangement([("MusicBrainz", False), ("Discogs", True)])     # Discogs without a token
        first, rest = tagorder.sources()
        self.assertIsInstance(first, musicbrainz.Source)
        self.assertEqual(rest, [])

    def test_the_fallback_of_a_source_is_every_other_in_order(self):
        self.token()
        win = mock.MagicMock()
        self.assertEqual([s.name for s in MainWindow._tag_fallback(win)], ["Discogs"])
        self.assertEqual([s.name for s in MainWindow._tag_fallback(win, NS(name="Discogs"))], ["MusicBrainz"])


class StepFieldTests(Base):
    def _win(self):
        win = mock.MagicMock()
        win.tag_step_choices.side_effect = lambda: MainWindow.tag_step_choices(win)
        win.tag_step_key.side_effect = lambda: MainWindow.tag_step_key(win)
        win.set_tag_step_key.side_effect = lambda k: MainWindow.set_tag_step_key(win, k)
        return win

    def test_the_field_shows_the_first_source_and_a_choice_moves_it_up(self):
        from psytags.ui.topbar import TagSourceBox
        self.token()
        box = TagSourceBox(self._win())
        self.addCleanup(box.deleteLater)
        self.assertEqual([box.itemText(i) for i in range(box.count())], ["MusicBrainz", "Discogs"])
        self.assertEqual(box.currentText(), "MusicBrainz")
        box.activated.emit(1)
        self.assertEqual(tagorder.ready(), ["Discogs", "MusicBrainz"])
        box.refill()                    # the choice survives: it is the saved order
        self.assertEqual(box.currentText(), "Discogs")
        self.assertEqual(box.accessibleName(), "Tag-Quelle")

    def test_without_a_token_only_musicbrainz_is_offered(self):
        from psytags.ui.topbar import TagSourceBox
        box = TagSourceBox(self._win())
        self.addCleanup(box.deleteLater)
        self.assertEqual([box.itemText(i) for i in range(box.count())], ["MusicBrainz"])


class OptionsTests(Base):
    def _dialog(self, section=""):
        from psytags.ui.dialogs.options import OptionsDialog
        d = OptionsDialog(Options(), None, section)
        self.addCleanup(d.deleteLater)
        return d

    @staticmethod
    def _names(d):
        return [n for n, _on in d.tag_list.arrangement()]

    def test_the_list_stands_with_the_token_under_accounts_and_sources(self):
        d = self._dialog()
        card = d._blocks["tagsources"]
        self.assertTrue(d._scrolls["sources"].widget().isAncestorOf(card))
        self.assertTrue(card.isAncestorOf(d.tag_sources))
        self.assertTrue(card.isAncestorOf(d.discogs_token))
        self.assertIs(d._blocks["discogs"], card)

    def test_moving_is_saved_and_said(self):
        d = self._dialog()
        d.tag_sources.setCurrentRow(1)
        d.tag_list.move(-1)
        self.assertEqual(self._names(d), ["Discogs", "MusicBrainz"])
        self.assertEqual(d.tag_list.announcement, "Discogs, Platz 1 von 2")
        d.tag_sources.item(1).setCheckState(Qt.CheckState.Unchecked)
        d.accept()
        self.assertEqual(tagorder.arranged(), [("Discogs", True), ("MusicBrainz", False)])

    def test_the_arrow_buttons_stop_at_the_ends(self):
        d = self._dialog()
        d.tag_sources.setCurrentRow(0)
        self.assertFalse(d.tag_list.up.isEnabled())
        self.assertTrue(d.tag_list.down.isEnabled())
        self.assertEqual(d.tag_list.up.accessibleName(), "Nach oben")
        d.tag_list.down.click()
        self.assertEqual(self._names(d), ["Discogs", "MusicBrainz"])
        self.assertFalse(d.tag_list.down.isEnabled())

    def test_the_arrow_buttons_are_square_and_level_with_the_rows(self):
        from psytags.ui import theme
        from psytags.ui.dialogs.options import SourceList
        theme.apply_theme(self.app, "mocha")
        w = SourceList([("A", True), ("B", True)], "x")
        self.addCleanup(w.deleteLater)
        w.resize(600, 100)
        w.show()
        self.app.processEvents()
        for button, row in ((w.up, 0), (w.down, 1)):
            box = w.view.visualItemRect(w.view.item(row)).adjusted(0, 3, 0, -3)     # the drawn row
            top = w.view.viewport().mapTo(w, box.topLeft()).y()
            self.assertEqual(button.width(), button.height())
            self.assertEqual((button.y(), button.height()), (top, box.height()))

    def test_the_automatic_page_says_the_order_it_will_take(self):
        d = self._dialog()
        self.assertEqual(d.tag_order_label.text(), "Reihenfolge: MusicBrainz")        # no token yet
        d.discogs_token.setText("abc")
        self.assertEqual(d.tag_order_label.text(), "Reihenfolge: MusicBrainz, Discogs")
        d.tag_sources.setCurrentRow(1)
        d.tag_list.move(-1)
        self.assertEqual(d.tag_order_label.text(), "Reihenfolge: Discogs, MusicBrainz")


class SetupTests(Base):
    def test_the_assistant_saves_order_and_token(self):
        from psytags.ui.dialogs.setup import SetupDialog
        d = SetupDialog(Options())
        self.addCleanup(d.deleteLater)
        d.tag_list.view.setCurrentRow(1)
        d.tag_list.move(-1)
        d.discogs_token.setText(" abc ")
        d._save_sources()
        self.assertEqual(tagorder.ready(), ["Discogs", "MusicBrainz"])
        self.assertEqual(config.settings().value(discogs.SETTING), "abc")


if __name__ == "__main__":
    unittest.main()
