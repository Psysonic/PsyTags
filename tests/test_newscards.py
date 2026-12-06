"""What's new as cards: the Markdown of a version split into a lead and sections, laid out in rows."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from psytags.whatsnew import cards

TEXT = """PsyTags keeps itself up to date.

### PsyTags updates itself

When a new version is out, PsyTags tells you.

- "Update now" downloads it.
- "Later" leaves everything.

### Improvements

- The step bar wraps.
- Fewer questions.

### Fixes

- Names with "!" are found.
- Errors in plain words.
"""


class SplitTests(unittest.TestCase):
    def test_lead_and_sections(self):
        lead, sections = cards.split(TEXT)
        self.assertEqual(lead, "PsyTags keeps itself up to date.")
        self.assertEqual([s.title for s in sections], ["PsyTags updates itself", "Improvements", "Fixes"])
        self.assertFalse(sections[0].list_only)
        self.assertTrue(sections[1].list_only)

    def test_without_headings_one_untitled_section(self):
        lead, sections = cards.split("- only a list\n- two")
        self.assertEqual(lead, "")
        self.assertEqual([(s.title, s.list_only) for s in sections], [("", True)])

    def test_empty(self):
        self.assertEqual(cards.split(""), ("", []))

    def test_short_lists_share_a_row(self):
        _lead, sections = cards.split(TEXT)
        self.assertEqual([[s.title for s in row] for row in cards.rows(sections)],
                         [["PsyTags updates itself"], ["Improvements", "Fixes"]])

    def test_long_lists_keep_their_own_row(self):
        long = "### Added\n\n" + "".join(f"- {'x' * 200} {i}\n" for i in range(3)) + "\n### Fixed\n\n- short\n"
        _lead, sections = cards.split(long)
        self.assertEqual([len(row) for row in cards.rows(sections)], [1, 1])

    def test_html_of_a_body(self):
        html = cards.html('Text with **bold**, `code` and [a link](https://x.org) <b>.\n\n- one\n- two')
        self.assertIn("<b>bold</b>", html)
        self.assertIn("<code>code</code>", html)
        self.assertIn('<a href="https://x.org">a link</a>', html)
        self.assertIn("&lt;b&gt;", html)
        self.assertEqual(html.count("•"), 2)

    def test_only_web_links(self):
        self.assertNotIn("href", cards.html("[x](javascript:alert)"))


class ViewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_cards_hold_the_whole_text(self):
        from psytags.ui.newscards import NewsCards
        view = NewsCards()
        view.setMarkdown(TEXT)
        plain = view.toPlainText()
        for words in ("PsyTags updates itself", "downloads it", "Fixes", "Errors in plain words"):
            self.assertIn(words, plain)
        self.assertEqual(view.lead, "PsyTags keeps itself up to date.")
        self.assertEqual(len(view.cards), 3)

    def test_the_lead_can_be_shown_inside(self):
        from psytags.ui.newscards import NewsCards
        view = NewsCards(show_lead=True)
        view.setMarkdown(TEXT)
        self.assertTrue(view.toPlainText().startswith("PsyTags keeps itself up to date."))

    def test_a_plain_message(self):
        from psytags.ui.newscards import NewsCards
        view = NewsCards()
        view.setPlainText("Loading…")
        self.assertEqual(view.toPlainText(), "Loading…")
        self.assertEqual(view.cards, [])


if __name__ == "__main__":
    unittest.main()
