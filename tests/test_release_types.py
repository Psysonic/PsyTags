"""The album type: the release types of MusicBrainz, picked from a list and shown as chips."""
import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from psytags import releasetypes
from psytags.config import PanelField

FIELD = "MUSICBRAINZ_ALBUMTYPE"


class ReadingTests(unittest.TestCase):
    def test_every_common_separator_is_read(self):
        for text in ("Album, Compilation", "Album; Compilation", "Album\\\\Compilation", "album;compilation ,"):
            self.assertEqual(releasetypes.parse(text), ["Album", "Compilation"], text)

    def test_the_spelling_of_musicbrainz_wins(self):
        self.assertEqual(releasetypes.parse("ep, dj mix, mixtape/street, AUDIO DRAMA, audiodrama"),
                         ["EP", "DJ-mix", "Mixtape/Street", "Audio drama"])

    def test_an_unknown_type_stays_as_it_is(self):
        self.assertEqual(releasetypes.parse("Albun, live"), ["Albun", "Live"])
        self.assertFalse(releasetypes.known("Albun"))
        self.assertTrue(releasetypes.known("Live"))

    def test_nothing_gives_nothing(self):
        self.assertEqual(releasetypes.parse(""), [])
        self.assertEqual(releasetypes.parse(" ; , "), [])

    def test_types_are_joined_with_a_comma(self):
        self.assertEqual(releasetypes.join(["Album", "Live"]), "Album, Live")


class PickingTests(unittest.TestCase):
    def test_the_main_type_stands_first(self):
        self.assertEqual(releasetypes.toggle(["Live"], "Album"), ["Album", "Live"])

    def test_a_second_main_type_replaces_the_first(self):
        self.assertEqual(releasetypes.toggle(["Album", "Live"], "EP"), ["EP", "Live"])

    def test_extra_types_add_up_and_go_again(self):
        types = releasetypes.toggle(releasetypes.toggle(["Album"], "Live"), "Compilation")
        self.assertEqual(types, ["Album", "Live", "Compilation"])
        self.assertEqual(releasetypes.toggle(types, "Live"), ["Album", "Compilation"])

    def test_a_main_type_takes_the_place_of_a_misspelled_one(self):
        self.assertEqual(releasetypes.toggle(["Albun", "Live"], "Album"), ["Album", "Live"])

    def test_an_unknown_extra_type_survives_the_main_type(self):
        self.assertEqual(releasetypes.toggle(["Album", "Bootleg"], "EP"), ["EP", "Bootleg"])


class Song:
    def __init__(self, **fields):
        self.fields = {k: v if isinstance(v, list) else [v] for k, v in fields.items()}
        self.path = "/m/a/01.mp3"
        self.data = type("Data", (), {"covers": []})()

    def get(self, name):
        return self.fields.get(name, [])


class PanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from psytags.ui.tagpanel import TagPanel
        self.panel = TagPanel()
        self.addCleanup(self.panel.deleteLater)
        self.panel.build([PanelField("Titel", "TITLE"), PanelField("Albumtyp", FIELD)], {})
        self.panel.resize(330, 500)
        self.panel.show()
        self.field = self.panel.combos[FIELD]

    def load(self, *values):
        self.panel.load([Song(**{FIELD: v}) for v in values])
        self.app.processEvents()

    def pick(self, *names):
        self.field.open_list()
        self.addCleanup(self.field.popup.close)
        for name in names:
            self.field.popup.boxes[name].click()

    def test_picked_types_are_saved_in_the_order_of_musicbrainz(self):
        self.load("")
        self.pick("Compilation", "Album")
        self.assertEqual(self.panel.pending(), {FIELD: "Album, Compilation"})
        self.assertTrue(self.field.popup.isVisible())

    def test_the_list_shows_what_is_set(self):
        self.load("EP, Live")
        self.pick()
        checked = [n for n, box in self.field.popup.boxes.items() if box.isChecked()]
        self.assertEqual(checked, ["EP", "Live"])
        self.pick("Album")
        self.assertFalse(self.field.popup.boxes["EP"].isChecked())
        self.assertTrue(self.field.popup.boxes["Album"].isChecked())

    def test_the_whole_list_fits_without_scrolling(self):
        self.load("Album")
        self.pick()
        self.app.processEvents()
        if self.field.popup.screen().availableGeometry().height() > 1300:
            self.assertFalse(self.field.popup.scroll.verticalScrollBar().isVisible())
        self.assertTrue(self.field.popup.screen().availableGeometry().contains(self.field.popup.geometry()))

    def test_arrow_keys_walk_through_the_list(self):
        self.load("Album")
        self.pick()
        boxes = self.field.popup.boxes
        QTest.keyClick(boxes["Other"], Qt.Key.Key_Down)
        self.assertIs(self.field.popup.focusWidget(), boxes["Compilation"])
        QTest.keyClick(boxes["Compilation"], Qt.Key.Key_Space)
        self.assertEqual(self.field.types, ["Album", "Compilation"])
        QTest.keyClick(boxes["Compilation"], Qt.Key.Key_Return)
        self.assertFalse(self.field.popup.isVisible())

    def test_loading_changes_nothing(self):
        self.load("album; live")
        self.assertEqual([c.type for c in self.field.chips], ["Album", "Live"])
        self.assertFalse(self.panel.dirty)
        self.assertEqual(self.panel.pending(), {})

    def test_a_semicolon_becomes_a_comma_only_on_a_real_save(self):
        self.load("Album; Live", "Album; Live")
        self.assertEqual(self.panel.pending(True), {FIELD: "Album, Live"})
        self.load(["Album", "Live"])
        self.assertEqual(self.panel.pending(True), {})

    def test_the_cross_takes_a_type_away(self):
        self.load("Album, Live")
        self.field.chips[1].cross.click()
        self.assertEqual(self.panel.pending(), {FIELD: "Album"})
        self.field.chips[0].cross.click()
        self.assertEqual(self.panel.pending(), {FIELD: None})

    def test_an_unknown_type_is_marked_with_more_than_color(self):
        self.load("Albun, Live")
        wrong, right = self.field.chips
        self.assertTrue(wrong.mark.isVisible())
        self.assertIn("MusicBrainz", wrong.toolTip())
        self.assertIsNone(right.mark)

    def test_files_with_different_types_keep_theirs(self):
        self.load("Album", "EP")
        self.assertEqual(self.field.chips, [])
        self.assertEqual(self.field.note.text(), "(je Datei lassen)")
        self.assertEqual(self.panel.pending(True), {})
        self.pick("Single")
        self.assertEqual(self.panel.pending(), {FIELD: "Single"})

    def test_different_types_can_be_kept_or_blanked(self):
        self.load("Album", "EP")
        self.pick("Single")
        self.field.popup.keep.click()
        self.assertEqual(self.panel.pending(), {})
        self.field.open_list()
        self.field.popup.blank.click()
        self.assertEqual(self.panel.pending(), {FIELD: None})

    def test_the_same_types_spelled_differently_are_the_same(self):
        self.load("Album; Live", "album, live")
        self.assertEqual([c.type for c in self.field.chips], ["Album", "Live"])

    def test_the_keyboard_does_it_all(self):
        self.load("Album, Live, Demo")
        self.field.setFocus()
        QTest.keyClick(self.field, Qt.Key.Key_Left)
        QTest.keyClick(self.field, Qt.Key.Key_Left)
        QTest.keyClick(self.field, Qt.Key.Key_Delete)
        self.assertEqual(self.field.currentText(), "Album, Demo")
        QTest.keyClick(self.field, Qt.Key.Key_Backspace)
        self.assertEqual(self.field.currentText(), "Album")
        QTest.keyClick(self.field, Qt.Key.Key_Down)
        self.assertTrue(self.field.popup.isVisible())
        self.addCleanup(self.field.popup.close)
        QTest.keyClick(self.field.popup, Qt.Key.Key_Escape)
        self.assertFalse(self.field.popup.isVisible())

    def test_enter_saves(self):
        asked = []
        self.panel.save_requested.connect(lambda: asked.append(1))
        self.load("Album")
        self.field.setFocus()
        QTest.keyClick(self.field, Qt.Key.Key_Return)
        self.app.processEvents()
        self.assertEqual(asked, [1])

    def test_a_screen_reader_hears_the_types(self):
        self.load("Album, Live")
        self.assertEqual(self.field.accessibleName(), "Albumtyp: Album, Live")
        self.assertEqual(self.field.chips[1].cross.accessibleName(), "Live entfernen")

    def test_many_types_wrap_inside_the_field(self):
        self.load("Album")
        one = self.field.height()
        self.load("Album, Compilation, Soundtrack, Spokenword, Live, Mixtape/Street")
        self.assertGreater(self.field.height(), one)
        for chip in self.field.chips:
            self.assertTrue(self.field.rect().contains(chip.geometry()), chip.type)
        self.load("X" * 200)
        self.assertTrue(self.field.rect().contains(self.field.chips[0].geometry()))

    def test_without_files_the_field_is_empty_and_closed(self):
        self.load("Album")
        self.panel.load([])
        self.assertEqual(self.field.chips, [])
        self.assertFalse(self.field.isEnabled())
        QTest.keyClick(self.field, Qt.Key.Key_Down)
        self.assertIsNone(self.field.popup)

    def test_the_field_can_be_the_first(self):
        self.panel.build([PanelField("Albumtyp", FIELD)], {})
        self.panel.focus_first()


if __name__ == "__main__":
    unittest.main()
