"""When PsyTags asks GitHub by itself, and which version the user does not want to hear about."""
from __future__ import annotations

import time

from .. import config
from . import release

DAY = 24 * 60 * 60
LAST_CHECK = "update/last_check"
SKIPPED = "update/skipped"


def due(last_check: float, now: float | None = None) -> bool:
    """At most once a day; a clock set back counts as due."""
    now = time.time() if now is None else now
    return not last_check or now - last_check >= DAY or now < last_check


def last_check() -> float:
    try:
        return float(config.settings().value(LAST_CHECK) or 0)
    except (TypeError, ValueError):
        return 0.0


def mark_checked(now: float | None = None) -> None:
    config.settings().setValue(LAST_CHECK, time.time() if now is None else now)


def skipped() -> str:
    return str(config.settings().value(SKIPPED) or "")


def skip(version: str) -> None:
    config.settings().setValue(SKIPPED, version)


def worth_offering(found: "release.Release | None", by_hand: bool, current: str | None = None) -> bool:
    """A newer version; one the user skipped only when they asked themselves."""
    if found is None or not release.is_newer(found.version, *([current] if current else [])):
        return False
    return by_hand or found.version != skipped()
