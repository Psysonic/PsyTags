"""The Windows setup: settings that the started program inherits, and a start during installing."""
import os
import unittest
from unittest import mock

from psytags import setupguard

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def iss() -> str:
    with open(os.path.join(ROOT, "packaging", "psytags.iss"), encoding="utf-8") as f:
        return f.read()


class SetupScriptTests(unittest.TestCase):
    def test_redirection_guard_is_off(self):
        # Inno Setup 6.4+ turns it on and the program started by the setup inherits it: folders
        # behind a junction (such as a moved Music folder) then fail when dropped (os error 448).
        text = iss()
        self.assertIn("#if Ver >= EncodeVer(6, 4, 0)\nRedirectionGuard=no\n#endif", text.replace("\r\n", "\n"))

    def test_the_setup_says_that_it_runs(self):
        self.assertIn(f"SetupMutex={setupguard.MUTEX},Global\\{setupguard.MUTEX}", iss())

    def test_the_frozen_start_asks_first(self):
        with open(os.path.join(ROOT, "packaging", "psytags_main.py"), encoding="utf-8") as f:
            text = f.read()
        self.assertLess(text.index("setupguard"), text.index("psytags.app"))


class GuardTests(unittest.TestCase):
    def test_running_setup_is_seen(self):
        self.assertTrue(setupguard.setup_running(lambda name: 42, lambda handle: None, platform="win32"))

    def test_no_setup(self):
        self.assertFalse(setupguard.setup_running(lambda name: 0, lambda handle: None, platform="win32"))

    def test_both_names_are_asked_and_the_handle_closed(self):
        opened, closed = [], []
        setupguard.setup_running(lambda name: opened.append(name) or (7 if name.startswith("Global") else 0),
                                 closed.append, platform="win32")
        self.assertEqual(opened, [setupguard.MUTEX, "Global\\" + setupguard.MUTEX])
        self.assertEqual(closed, [7])

    def test_only_windows(self):
        opener = mock.Mock(return_value=1)
        self.assertFalse(setupguard.setup_running(opener, lambda h: None, platform="linux"))
        opener.assert_not_called()


if __name__ == "__main__":
    unittest.main()
