"""The wordmark with the suite motto underneath, for the welcome page and the About dialog."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from ..brand import MOTTO
from .icons import logo_pixmap


def wordmark_with_motto(parent: QWidget | None, height: int) -> QWidget:
    block = QWidget(parent)
    column = QVBoxLayout(block)
    column.setContentsMargins(0, 0, 0, 0)
    column.setSpacing(4)
    logo = QLabel(block)
    logo.setObjectName("BrandWordmark")
    logo.setPixmap(logo_pixmap(height))
    logo.setAccessibleName("PsyTags")
    column.addWidget(logo, 0, Qt.AlignmentFlag.AlignLeft)
    motto = QLabel(MOTTO, block)
    motto.setObjectName("Motto")
    column.addWidget(motto, 0, Qt.AlignmentFlag.AlignLeft)
    return block
