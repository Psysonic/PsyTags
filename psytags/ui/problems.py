"""Messages for errors from the net: words for people, the technical text behind Details."""
from __future__ import annotations

from PySide6.QtWidgets import QMessageBox, QWidget

from ..logs import without_query


def plain(error: BaseException) -> str:
    """One line in words; errors that bring none give the first line of their text."""
    return getattr(error, "plain", "") or (str(error) or type(error).__name__).splitlines()[0]


def show(parent: QWidget | None, title: str, error: BaseException, retry: bool = False) -> bool:
    """A warning; with ``retry`` True if the user wants to try again."""
    buttons = QMessageBox.StandardButton
    box = QMessageBox(QMessageBox.Icon.Warning, title, plain(error),
                      buttons.Retry | buttons.Cancel if retry else buttons.Ok, parent)
    technical = without_query(str(error))
    if technical and technical != box.text():
        box.setDetailedText(technical)
    return box.exec() == buttons.Retry
