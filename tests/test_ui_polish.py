"""Guards for the look: readable contrast in both themes, one look for the main action of a
dialog, headings in the language of the app, and the move buttons of a source list."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QDialogButtonBox

from psytags.ui import theme


def _luminance(color: str) -> float:
    def channel(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def contrast(a: str, b: str) -> float:
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


# text on the surface it is drawn on; every pair must reach 4.5:1 (WCAG AA for normal text)
TEXT_PAIRS = [("TEXT", "BACKGROUND"), ("TEXT", "BUTTON"), ("TEXT", "SELECTION"), ("SECONDARY", "BACKGROUND"),
              ("SECONDARY", "CHROME"), ("ACCENT_TEXT", "ACCENT"), ("ACCENT_INK", "BUTTON"),
              ("ACCENT_INK", "SELECTION"), ("ACCENT_INK", "CHROME"), ("WARNING_TEXT", "WARNING_BACKGROUND"),
              ("WARNING_TEXT", "BACKGROUND"), ("OK_TEXT", "OK_BACKGROUND"), ("OK_TEXT", "BACKGROUND"),
              ("BAD_TEXT", "BAD_BACKGROUND"), ("ERROR", "BACKGROUND")]


class ContrastTests(unittest.TestCase):
    def test_text_is_readable_in_both_themes(self):
        for name, colors in theme.THEMES.items():
            for text, surface in TEXT_PAIRS:
                with self.subTest(theme=name, pair=(text, surface)):
                    self.assertGreaterEqual(contrast(colors[text], colors[surface]), 4.5)

    def test_field_borders_stand_out_in_both_themes(self):
        # WCAG 1.4.11: the edge of a control needs 3:1 against its own fill and the surfaces around it
        for name, colors in theme.THEMES.items():
            for surface in ("FIELD", "BACKGROUND", "CHROME", "BUTTON"):
                with self.subTest(theme=name, surface=surface):
                    self.assertGreaterEqual(contrast(colors["FIELD_BORDER"], colors[surface]), 3.0)

    def test_the_small_controls_of_the_step_bar_are_readable(self):
        # "Auswahl/Alle" and the source box: the text on the fill the style sheet gives them
        import re
        style = theme._STYLE.template
        for rule in ("QPushButton#StepChoice", "QComboBox#StepSource"):
            body = re.search(re.escape(rule) + r" \{([^}]*)\}", style).group(1)
            fill = re.search(r"background: \$(\w+)", body).group(1)
            text = re.search(r"color: \$(\w+)", body).group(1)
            for name, colors in theme.THEMES.items():
                with self.subTest(theme=name, rule=rule):
                    self.assertGreaterEqual(contrast(colors[text], colors[fill]), 4.5)

    def test_both_themes_know_the_same_values(self):
        self.assertEqual(set(theme.MOCHA), set(theme.LATTE))


class WidgetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_the_main_action_of_a_dialog_is_filled(self):
        from psytags.ui.dialogs.extended import FieldEditor
        from psytags.ui.dialogs.rename import RenameDialog
        from tests.test_names_numbers import FULL, Fake
        for d in (FieldEditor("TITLE", "x"), RenameDialog([Fake(**FULL)])):
            self.addCleanup(d.deleteLater)
            ok = d.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok)
            self.assertEqual(ok.objectName(), "DialogPrimary")

    def test_the_result_list_heads_its_columns_in_the_language_of_the_app(self):
        from psytags.ui.dialogs.tagsources import ResultsDialog
        from psytags.websources import musicbrainz
        d = ResultsDialog(musicbrainz.Source(), [])
        self.addCleanup(d.deleteLater)
        heads = [d.tree.headerItem().text(i) for i in range(d.tree.columnCount())]
        self.assertEqual(heads, ["Wertung", "Art", "Interpret", "Album", "Tracks", "Jahr", "Land", "Format",
                                 "Label", "Katalognr."])

    def test_move_buttons_are_drawn_icons_and_go_away_with_one_source(self):
        from psytags.ui.dialogs.options import SourceList
        two = SourceList([("A", True), ("B", True)], "x")
        one = SourceList([("A", True)], "x")
        for w in (two, one):
            self.addCleanup(w.deleteLater)
        self.assertEqual(two.up.text(), "")
        self.assertFalse(two.up.icon().isNull())
        self.assertFalse(two.up.isHidden())
        self.assertTrue(one.up.isHidden() and one.down.isHidden())



class TextTests(unittest.TestCase):
    def test_no_text_has_three_dots_or_arrows_instead_of_signs(self):
        from psytags import i18n
        for german, english in i18n.EN.items():
            for text in (german, english):
                with self.subTest(text=text):
                    self.assertNotIn("...", text)               # an ellipsis is one sign: …
                    self.assertFalse(text.startswith("< ") or text.endswith(" >"))

    def test_the_default_columns_fit_beside_the_tag_panel_at_1600_px(self):
        from psytags.config import DEFAULT_COLUMNS
        shown = [c for c in DEFAULT_COLUMNS if c.enabled][:5]        # name to album: what a first look sees
        self.assertEqual([c.name for c in shown], ["Dateiname", "Titel", "Interpret", "Album-Interpret", "Album"])
        self.assertLessEqual(sum(c.width for c in shown), 1245)


class DialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_rename_opens_with_a_heading_and_its_buttons_share_one_height(self):
        from PySide6.QtWidgets import QLabel, QPushButton
        from psytags.ui.dialogs.rename import RenameDialog
        from tests.test_names_numbers import FULL, Fake
        d = RenameDialog([Fake(**FULL), Fake(**FULL)])
        self.addCleanup(d.deleteLater)
        titles = [l.text() for l in d.findChildren(QLabel) if l.objectName() in ("DialogTitle", "DialogSubtitle")]
        self.assertEqual(titles, ["Umbenennen", "2 Dateien"])
        reset = next(b for b in d.findChildren(QPushButton) if b.text() == "Vorgabe")
        self.assertTrue(reset.property("row"))


if __name__ == "__main__":
    unittest.main()
