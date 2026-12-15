"""Log file and crash trace in the settings folder, for freezes and crashes."""
from __future__ import annotations

import faulthandler
import logging
import logging.handlers
import os
import re
import sys
import threading

from . import __version__, config

LOG_NAME = "psytags.log"
CRASH_NAME = "psytags-crash.log"
_QUERY = re.compile(r"(https?://[^\s?'\"]+)\?[^\s'\"]+")       # the query can hold an API key
_CRASH_LIMIT = 1_000_000                    # bytes; a larger crash file starts anew
_crash_file = None


def without_query(text: str) -> str:
    """``text`` with the query of every address cut."""
    return _QUERY.sub(r"\1?…", text)


class _NoSecrets(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return without_query(super().format(record))


def setup() -> None:
    """Once per start. A folder that cannot be written must not stop the program."""
    global _crash_file
    log = logging.getLogger("psytags")
    if log.handlers:
        return
    try:
        folder = config.config_dir()
        handler = logging.handlers.RotatingFileHandler(os.path.join(folder, LOG_NAME), maxBytes=1_000_000,
                                                       backupCount=3, encoding="utf-8")
        crash = os.path.join(folder, CRASH_NAME)
        # Windows also reports errors there that a library handles by itself, so it can grow
        full = os.path.exists(crash) and os.path.getsize(crash) > _CRASH_LIMIT
        _crash_file = open(crash, "w" if full else "a", encoding="utf-8")
    except OSError:
        return
    handler.setFormatter(_NoSecrets("%(asctime)s %(levelname)s %(threadName)s %(name)s: %(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    try:
        faulthandler.enable(file=_crash_file, all_threads=True)
    except (OSError, RuntimeError) as error:    # seen on Macs with Apple silicon: no signal stack to be had
        log.warning("No crash trace: %s", error)

    previous, previous_thread = sys.excepthook, threading.excepthook

    def crashed(kind, value, trace):
        log.critical("Unhandled error", exc_info=(kind, value, trace))
        previous(kind, value, trace)

    def thread_crashed(args):
        log.critical("Unhandled error in a thread", exc_info=(args.exc_type, args.exc_value, args.exc_traceback))
        previous_thread(args)

    sys.excepthook, threading.excepthook = crashed, thread_crashed
    log.info("PsyTags %s started", __version__)
