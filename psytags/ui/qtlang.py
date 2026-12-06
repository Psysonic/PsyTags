"""Qt's own texts (Yes, No, Cancel in message boxes, the context menu of text fields) in the
language of the app. Qt ships them as translation files; a language without one stays English."""
from __future__ import annotations

from PySide6.QtCore import QLibraryInfo, QTranslator
from PySide6.QtWidgets import QApplication

# app language -> Qt's file name where they differ
_QT_NAMES = {"nb": "nn", "zh": "zh_CN"}

_translator: QTranslator | None = None


def qt_name(lang: str) -> str:
    return _QT_NAMES.get(lang, lang)


def apply(app: QApplication, lang: str) -> bool:
    """Replace the translator of Qt's texts; True if a file for ``lang`` was found."""
    global _translator
    if _translator is not None:
        app.removeTranslator(_translator)
        _translator = None
    if lang == "en":
        return True
    translator = QTranslator(app)
    folder = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
    if not translator.load(f"qtbase_{qt_name(lang)}", folder):
        return False
    app.installTranslator(translator)
    _translator = translator
    return True
