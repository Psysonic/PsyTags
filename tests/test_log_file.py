"""The log file in the settings folder."""
import faulthandler
import logging
import os
import sys
import tempfile
import threading
import unittest
from unittest import mock

from psytags import config, logs


class LogTest(unittest.TestCase):
    def test_queries_with_keys_stay_out(self):
        record = logging.makeLogRecord({"msg": "failed: https://x.example/2.0/?api_key=SECRET&a=1 end"})
        self.assertEqual(logs._NoSecrets("%(message)s").format(record), "failed: https://x.example/2.0/?… end")

    def test_errors_of_threads_reach_the_file(self):
        log = logging.getLogger("psytags")
        old_handlers, old_hook = list(log.handlers), threading.excepthook
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(config, "config_dir", return_value=folder):
            log.handlers.clear()
            try:
                logs.setup()

                def fail():
                    raise RuntimeError("https://x.example/?api_key=SECRET")
                with mock.patch("sys.stderr"):
                    t = threading.Thread(target=fail)
                    t.start()
                    t.join()
                for h in log.handlers:
                    h.flush()
                text = open(os.path.join(folder, logs.LOG_NAME), encoding="utf-8").read()
            finally:
                for h in log.handlers:
                    h.close()
                log.handlers[:] = old_handlers
                threading.excepthook = old_hook
                faulthandler.disable()
                if logs._crash_file is not None:
                    logs._crash_file.close()
        self.assertIn("Unhandled error in a thread", text)
        self.assertIn("RuntimeError", text)
        self.assertNotIn("SECRET", text)

    def test_a_large_crash_file_starts_anew(self):
        log = logging.getLogger("psytags")
        old_handlers, hooks = list(log.handlers), (sys.excepthook, threading.excepthook)
        for size, kept in ((10, 10), (logs._CRASH_LIMIT + 1, 0)):
            with tempfile.TemporaryDirectory() as folder, \
                    mock.patch.object(config, "config_dir", return_value=folder):
                crash = os.path.join(folder, logs.CRASH_NAME)
                with open(crash, "w") as fh:
                    fh.write("x" * size)
                log.handlers.clear()
                try:
                    logs.setup()
                    self.assertEqual(os.path.getsize(crash), kept)
                finally:
                    faulthandler.disable()
                    logs._crash_file.close()
                    for h in log.handlers:
                        h.close()
                    log.handlers[:] = old_handlers
                    sys.excepthook, threading.excepthook = hooks

    def test_a_system_that_refuses_the_crash_trace_does_not_stop_the_start(self):
        log = logging.getLogger("psytags")
        old_handlers, hooks = list(log.handlers), (sys.excepthook, threading.excepthook)
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(config, "config_dir", return_value=folder):
            log.handlers.clear()
            try:
                with mock.patch.object(faulthandler, "enable", side_effect=PermissionError(1, "Operation not permitted")):
                    logs.setup()
                self.assertIsNot(sys.excepthook, hooks[0])
                for h in log.handlers:
                    h.flush()
                with open(os.path.join(folder, logs.LOG_NAME), encoding="utf-8") as fh:
                    text = fh.read()
            finally:
                logs._crash_file.close()
                for h in log.handlers:
                    h.close()
                log.handlers[:] = old_handlers
                sys.excepthook, threading.excepthook = hooks
        self.assertIn("No crash trace", text)
        self.assertIn("started", text)


if __name__ == "__main__":
    unittest.main()
