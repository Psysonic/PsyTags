"""The style sheet only names a monospace font that is installed."""
import unittest

from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])


class FontTest(unittest.TestCase):
    def test_the_style_names_only_an_installed_monospace_font(self):
        from PySide6.QtGui import QFontDatabase
        from psytags.ui import theme
        self.assertIn(f'font-family: "{theme.mono_family()}"', theme.style_sheet())
        self.assertNotIn("JetBrains Mono", theme.style_sheet().replace(theme.mono_family(), ""))
        self.assertTrue(theme.mono_family() in QFontDatabase.families()
                        or theme.mono_family() == QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont).family())


if __name__ == "__main__":
    unittest.main()
