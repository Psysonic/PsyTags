"""Dialogs stay fully on the screen."""
import unittest

from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])


class OnScreenTest(unittest.TestCase):
    def setUp(self):
        from PySide6.QtWidgets import QDialog
        from psytags.ui.onscreen import KeepOnScreen
        self.keep = KeepOnScreen()
        app.installEventFilter(self.keep)
        self.area = app.primaryScreen().availableGeometry()
        self.dialog = QDialog()

    def tearDown(self):
        app.removeEventFilter(self.keep)
        self.dialog.deleteLater()

    def _settle(self):
        for _ in range(5):
            app.processEvents()

    def test_a_dialog_off_the_screen_comes_back(self):
        self.dialog.resize(300, 200)
        self.dialog.move(self.area.left() - 730, self.area.top() + 465)
        self.dialog.show()
        self._settle()
        self.assertTrue(self.area.contains(self.dialog.frameGeometry()))

    def test_a_dialog_larger_than_the_screen_shrinks(self):
        self.dialog.resize(self.area.width() + 400, self.area.height() + 300)
        self.dialog.show()
        self._settle()
        self.assertTrue(self.area.contains(self.dialog.frameGeometry()))

    def test_a_dialog_that_grows_later_stays_inside(self):
        self.dialog.resize(200, 150)
        self.dialog.move(self.area.right() - 210, self.area.bottom() - 160)
        self.dialog.show()
        self._settle()
        self.dialog.resize(500, 400)
        self._settle()
        self.assertTrue(self.area.contains(self.dialog.frameGeometry()))

    def test_a_plain_window_is_kept_inside_too(self):
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QWidget
        window = QWidget(None, Qt.WindowType.Window)
        try:
            window.resize(300, 200)
            window.move(self.area.left() + 50, self.area.bottom() - 50)
            window.show()
            self._settle()
            self.assertTrue(self.area.contains(window.frameGeometry()))
        finally:
            window.deleteLater()

    def test_a_window_moved_off_after_showing_comes_back(self):
        import time
        self.dialog.resize(300, 200)
        self.dialog.show()
        self._settle()
        self.dialog.move(self.area.left() + 50, self.area.bottom() - 50)       # as macOS may do
        end = time.monotonic() + 1
        while time.monotonic() < end:
            app.processEvents()
        self.assertTrue(self.area.contains(self.dialog.frameGeometry()))

    def test_menus_are_left_alone(self):
        from PySide6.QtWidgets import QMenu
        from psytags.ui import onscreen
        self.assertFalse(onscreen._is_dialog(QMenu()))

    def test_a_dialog_inside_is_not_moved(self):
        self.dialog.resize(200, 150)
        place = self.area.topLeft() + QPoint(50, 60)
        self.dialog.move(place)
        self.dialog.show()
        self._settle()
        self.assertEqual(self.dialog.pos(), place)


if __name__ == "__main__":
    unittest.main()
