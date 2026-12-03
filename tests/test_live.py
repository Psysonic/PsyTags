"""Live control: the client talks to the open window over the local socket, the chip shows it,
"Trennen" ends it, and the MCP tools stay inside the allowed folders."""
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import anyio
from mcp import Client
from PySide6.QtWidgets import QApplication

from psytags import config, liveclient, mcpserver, survey


def _spin_until(done, seconds=10.0):
    end = time.monotonic() + seconds
    while not done() and time.monotonic() < end:
        QApplication.processEvents()
        time.sleep(0.01)


class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.cfg = folder.name
        patcher = mock.patch.object(config, "config_dir", lambda: self.cfg)
        patcher.start()
        self.addCleanup(patcher.stop)
        names = mock.patch("psytags.ui.remote.server_name", lambda: f"psytags-test-{os.getpid()}-{id(self)}")
        names.start()
        self.addCleanup(names.stop)
        from psytags.ui.mainwindow import MainWindow
        from psytags.ui.remote import RemoteControl
        self.window = MainWindow()
        self.window._autosave.stop()
        self.addCleanup(self.window.deleteLater)
        self.remote = RemoteControl(lambda: self.window)
        self.assertTrue(self.remote.start())
        self.addCleanup(self.remote.stop)
        self.window.remote = self.remote
        self.remote.active_changed.connect(self.window.topbar.set_live)
        self.client = liveclient.LiveClient()
        self.addCleanup(self.client.close)

    def talk(self, cmd, **args):
        """A client call in a thread while the window's event loop runs here."""
        box = {}

        def work():
            try:
                box["v"] = self.client.call(cmd, **args)
            except Exception as e:          # noqa: BLE001 - handed to the test
                box["e"] = e
        th = threading.Thread(target=work, daemon=True)
        th.start()
        _spin_until(lambda: not th.is_alive())
        self.assertFalse(th.is_alive(), "no answer from the window")
        if "e" in box:
            raise box["e"]
        return box["v"]

    def test_the_token_file_names_the_server(self):
        with open(liveclient.token_path(), encoding="utf-8") as fh:
            info = json.load(fh)
        self.assertEqual(info["server"], self.remote.server.fullServerName())
        self.assertGreaterEqual(len(info["token"]), 32)

    def test_a_wrong_token_is_refused(self):
        with open(liveclient.token_path(), encoding="utf-8") as fh:
            info = json.load(fh)
        info["token"] = "nope"
        bad = os.path.join(self.cfg, "bad.json")
        with open(bad, "w", encoding="utf-8") as fh:
            json.dump(info, fh)
        self.client = liveclient.LiveClient(bad)
        with self.assertRaisesRegex(liveclient.LiveError, "Wrong token"):
            self.talk("status")
        self.assertFalse(self.remote.active)

    def test_status_and_the_chip_while_connected(self):
        self.assertTrue(self.window.topbar.live_chip.isHidden())
        status = self.talk("status")
        self.assertEqual((status["files"], status["selected"], status["busy"]), (0, 0, ""))
        self.assertFalse(self.window.topbar.live_chip.isHidden())
        self.client.close()
        _spin_until(lambda: not self.remote.active)
        self.assertTrue(self.window.topbar.live_chip.isHidden())

    def test_disconnect_in_the_window_refuses_until_restart(self):
        self.talk("status")
        self.window.topbar.live_stop.click()
        _spin_until(lambda: not self.remote.active)
        self.assertTrue(self.window.topbar.live_chip.isHidden())
        with self.assertRaisesRegex(liveclient.LiveError, "ended the remote control"):
            self.talk("status")

    def test_unknown_steps_and_steps_without_selection_are_refused(self):
        with self.assertRaisesRegex(liveclient.LiveError, "Unknown step"):
            self.talk("run", step="format_disk")
        with self.assertRaisesRegex(liveclient.LiveError, "needs files"):
            self.talk("run", step="numbers")

    def test_a_step_runs_like_a_click_and_marks_its_button(self):
        self.window.act_numbers_all.setEnabled(True)
        clicked = []
        self.window.act_numbers_all.triggered.disconnect()
        self.window.act_numbers_all.triggered.connect(lambda: clicked.append(self.remote.busy))
        self.assertEqual(self.talk("run", step="numbers_all"), {"started": "numbers_all"})
        _spin_until(lambda: clicked)
        self.assertEqual(clicked, ["numbers_all"])
        self.assertEqual(self.remote.busy, "")
        marked = [b for b in self.window.topbar.findChildren(type(self.window.topbar.header_buttons[0]))
                  if b.property("remote")]
        self.assertTrue(marked)
        self.assertIn("Ferngesteuert", self.window.status_msg.text())

    def test_open_select_and_list_real_files(self):
        if not shutil.which("ffmpeg"):
            self.skipTest("ffmpeg not available")
        root = tempfile.mkdtemp()
        album = os.path.join(root, "Band - Album")
        os.makedirs(album)
        for i in (1, 2):
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "sine=duration=0.2",
                            "-c:a", "libmp3lame", "-metadata", f"title=Song {i}", "-metadata", "album=Album",
                            os.path.join(album, f"0{i} - Song.mp3")], check=True)
        self.assertEqual(self.talk("load", paths=[root]), {"loading": True})
        _spin_until(lambda: self.window._loader_thread is None and self.window.model.rows)
        self.assertEqual(self.talk("select", folder=album), {"selected": 2})
        files = self.talk("list_files")
        self.assertEqual(files["total"], 2)
        self.assertEqual({f["title"] for f in files["files"]}, {"Song 1", "Song 2"})
        self.assertTrue(all(f["selected"] for f in files["files"]))


class FakeLive:
    def __init__(self, error=None):
        self.calls, self.error = [], error

    def call(self, cmd, **args):
        self.calls.append((cmd, args))
        if self.error:
            raise liveclient.LiveError(self.error)
        return {"cmd": cmd}


class LiveToolTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.live = FakeLive()

    def call(self, name, args, live=None):
        server = mcpserver.build(survey.Roots([self.root]), live=live or self.live)

        async def go():
            async with Client(server) as c:
                return await c.call_tool(name, args)
        return anyio.run(go)

    def test_the_live_tools_come_only_with_live(self):
        async def names(server):
            async with Client(server) as c:
                return {t.name for t in (await c.list_tools()).tools}
        plain = anyio.run(names, mcpserver.build(survey.Roots([self.root])))
        live = anyio.run(names, mcpserver.build(survey.Roots([self.root]), live=self.live))
        self.assertFalse(any(n.startswith("live_") for n in plain))
        self.assertEqual(live - plain, {"live_status", "live_files", "live_open", "live_select", "live_run"})

    def test_a_folder_outside_is_not_opened(self):
        result = self.call("live_open", {"folder": os.path.dirname(self.root)})
        self.assertTrue(result.is_error)
        self.assertEqual(self.live.calls, [])

    def test_steps_are_checked_and_handed_on(self):
        self.assertTrue(self.call("live_run", {"step": "delete_everything"}).is_error)
        self.assertFalse(self.call("live_run", {"step": "auto_all"}).is_error)
        self.assertEqual(self.live.calls, [("run", {"step": "auto_all"})])

    def test_a_refusal_of_the_window_becomes_a_tool_error(self):
        result = self.call("live_status", {}, FakeLive("PsyTags is busy: a window is open."))
        self.assertTrue(result.is_error)
        self.assertIn("busy", result.content[0].text)


if __name__ == "__main__":
    unittest.main()
