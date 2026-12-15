"""The buttons of a step are never pressed below their text by a wide neighbour."""
import unittest

from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])


class StepBarTest(unittest.TestCase):
    def setUp(self):
        from psytags.ui import mainwindow
        from psytags.ui.theme import apply_theme
        apply_theme(app, "mocha")
        self.window = mainwindow.MainWindow()
        self.window.show()

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()

    def _squeezed(self) -> list[str]:
        from psytags.ui import topbar
        for _ in range(5):
            app.processEvents()
        return [f"{step.title_label.text()}: {b.full_text} {b.width()} < {b.sizeHint().width()}"
                for step in self.window.topbar.step_widgets
                for b in step.findChildren(topbar.ActionButton)
                if b.objectName() == "StepChoice" and b.isVisible() and b.width() < b.sizeHint().width()]

    def test_no_window_width_cuts_the_buttons(self):
        for width in range(1000, 2700, 50):
            self.window.resize(width, 900)
            self.assertEqual(self._squeezed(), [], f"window width {width}")

    def test_a_longer_source_name_keeps_the_buttons(self):
        box = self.window.topbar.cover_source
        self.window.resize(1800, 900)
        for i in range(box.count()):
            box.setCurrentIndex(i)
            self.assertEqual(self._squeezed(), [], box.itemText(i))


if __name__ == "__main__":
    unittest.main()
