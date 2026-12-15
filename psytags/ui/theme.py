"""Catppuccin Mocha and Latte, the two themes PsyTags shares with Psysonic."""
from __future__ import annotations

import functools
import os
from string import Template

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QAbstractItemView, QApplication, QProxyStyle, QStyle, QStyleFactory

MOCHA = {
    "BACKGROUND": "#1e1e2e", "CHROME": "#181825", "PANEL": "#181825", "FIELD": "#11111b",
    "BUTTON": "#313244", "HOVER": "#45475a", "BORDER": "#45475a", "FIELD_BORDER": "#7f849c",
    "ALTERNATE": "#232334", "DISABLED": "#7f849c",
    "TEXT": "#cdd6f4", "SECONDARY": "#a6adc8", "ACCENT": "#cba6f7", "ACCENT_2": "#89b4fa", "ACCENT_HOVER": "#dfc8fb",
    "ACCENT_TEXT": "#1e1e2e", "SELECTION": "#45385c", "VISITED_LINK": "#b4befe",
    "ICON_INK": "#cdd6f4", "ICON_POSITIVE": "#a6e3a1", "ICON_MUTED": "#7f849c",
    "ERROR": "#f38ba8", "WARNING": "#f9e2af", "WARNING_BACKGROUND": "#4a4030", "WARNING_TEXT": "#f9e2af",
    "ACCENT_INK": "#cba6f7",
    "OK_BACKGROUND": "#2a3b32", "OK_TEXT": "#a6e3a1", "BAD_BACKGROUND": "#4b2c36", "BAD_TEXT": "#fbb4c6",
}
LATTE = {
    "BACKGROUND": "#eff1f5", "CHROME": "#e6e9ef", "PANEL": "#e6e9ef", "FIELD": "#dce0e8",
    "BUTTON": "#ccd0da", "HOVER": "#bcc0cc", "BORDER": "#bcc0cc", "FIELD_BORDER": "#6c6f85",
    "ALTERNATE": "#e9ecf1", "DISABLED": "#8c8fa1",
    "TEXT": "#4c4f69", "SECONDARY": "#5c5f77", "ACCENT": "#8839ef", "ACCENT_2": "#1e66f5", "ACCENT_HOVER": "#7a2fd8",
    "ACCENT_TEXT": "#eff1f5", "SELECTION": "#d8c9f4", "VISITED_LINK": "#7287fd",
    "ICON_INK": "#4c4f69", "ICON_POSITIVE": "#40a02b", "ICON_MUTED": "#8c8fa1",
    "ERROR": "#d20f39", "WARNING": "#df8e1d", "WARNING_BACKGROUND": "#f6e6c8", "WARNING_TEXT": "#7c5208",
    "ACCENT_INK": "#6a24c4",
    "OK_BACKGROUND": "#cfe9cc", "OK_TEXT": "#2b6e1c", "BAD_BACKGROUND": "#f6ccd6", "BAD_TEXT": "#9c0b2b",
}
THEMES = {"mocha": MOCHA, "latte": LATTE}
CURRENT = "mocha"
globals().update(MOCHA)


def use(name: str) -> None:
    """Make a theme current. Call before the window modules are imported: they take the colors then."""
    global CURRENT
    CURRENT = name if name in THEMES else "mocha"
    globals().update(THEMES[CURRENT])


def app_palette() -> QPalette:
    g = globals()
    p = QPalette()
    c = QPalette.ColorRole
    colors = {
        c.Window: g["PANEL"], c.WindowText: g["TEXT"], c.Base: g["FIELD"],
        c.AlternateBase: g["ALTERNATE"], c.Text: g["TEXT"],
        c.Button: g["BUTTON"], c.ButtonText: g["TEXT"],
        c.Highlight: g["SELECTION"], c.HighlightedText: g["TEXT"],
        c.ToolTipBase: g["CHROME"], c.ToolTipText: g["TEXT"],
        c.PlaceholderText: g["SECONDARY"], c.Link: g["ACCENT"],
        c.LinkVisited: g["VISITED_LINK"], c.BrightText: g["ERROR"],
        c.Light: g["BORDER"], c.Midlight: g["BORDER"], c.Mid: g["BORDER"],
        c.Dark: g["BACKGROUND"], c.Shadow: g["BACKGROUND"],
    }
    for role, color in colors.items():
        p.setColor(role, QColor(color))
    for role in (c.WindowText, c.Text, c.ButtonText):
        p.setColor(QPalette.ColorGroup.Disabled, role, QColor(g["DISABLED"]))
    return p


_STYLE = Template("""
QMainWindow { background: $BACKGROUND; }
QMainWindow::separator { background: $BORDER; width: 1px; height: 1px; }
QWidget#Header, QWidget#StepBar { background: $CHROME; border-bottom: 1px solid $BORDER; }
QLabel#Wordmark { font-size: 17px; font-weight: 700; margin-right: 14px; }
QPushButton#HeaderButton, QToolButton#MenuButton {
    background: $BUTTON; color: $TEXT; border: 1px solid $FIELD_BORDER; border-radius: 6px;
    min-height: 32px; min-width: 0; padding: 0 14px;
}
QToolButton#MenuButton { max-height: 32px; }
QToolButton#MenuButton::menu-indicator { image: none; width: 0; }
QPushButton#HeaderButton:hover, QToolButton#MenuButton:hover { background: $HOVER; }
QPushButton#HeaderButton:disabled { color: $DISABLED; }
QPushButton#SummaryButton {
    background: $ACCENT; color: $ACCENT_TEXT; border: 1px solid $ACCENT; border-radius: 6px;
    min-height: 32px; min-width: 0; padding: 0 14px; font-weight: 600;
}
QPushButton#SummaryButton:hover { background: $ACCENT_HOVER; border-color: $ACCENT_HOVER; }
QPushButton#SummaryButton:disabled { background: $BUTTON; color: $DISABLED; border-color: $FIELD_BORDER; font-weight: 400; }
QLineEdit#Search { min-height: 32px; padding: 0 12px; border-radius: 6px; }
QPushButton#Primary {
    background: $ACCENT; color: $ACCENT_TEXT; border: none; border-radius: 8px;
    min-height: 56px; min-width: 0; padding: 0;
}
QPushButton#Primary[wrapped="true"] { min-height: 40px; max-height: 40px; }
QPushButton#Primary:hover { background: $ACCENT_HOVER; }
QPushButton#Primary:disabled { background: $BUTTON; }
QLabel#PrimaryTitle { color: $ACCENT_TEXT; background: transparent; font-size: 14px; font-weight: 700; }
QLabel#PrimaryKey { color: $ACCENT_TEXT; background: transparent; font-size: 11px; font-weight: 500; }
QLabel#PrimaryTitle:disabled, QLabel#PrimaryKey:disabled { color: $DISABLED; }
QPushButton#Step {
    background: $BUTTON; color: $TEXT; border: 1px solid $BORDER; border-radius: 8px;
    min-height: 56px; min-width: 0; padding: 0;
}
QPushButton#Step:hover { background: $HOVER; }
QPushButton#Step:disabled { background: $CHROME; }
QPushButton#Step QLabel, QFrame#StepSplit QLabel { background: transparent; }
QFrame#StepSplit { background: $BUTTON; border: 1px solid $BORDER; border-radius: 8px; min-height: 56px; }
QPushButton#StepChoice {
    background: $FIELD; color: $TEXT; border: 1px solid $FIELD_BORDER; border-radius: 5px;
    min-height: 22px; min-width: 0; padding: 0 12px; font-size: 11px; font-weight: 500;
}
QPushButton#StepChoice:hover { background: $ACCENT; color: $ACCENT_TEXT; }
QPushButton#StepChoice:disabled { background: transparent; color: $DISABLED; border-color: transparent; }
QComboBox#StepSource {
    background: $FIELD; color: $TEXT; border: 1px solid $FIELD_BORDER; border-radius: 5px;
    min-height: 18px; padding: 0 4px 0 6px; font-size: 11px;
}
QComboBox#StepSource:focus { border-color: $ACCENT; }
QLabel#StepNumber {
    min-width: 22px; max-width: 22px; min-height: 22px; max-height: 22px;
    border: 1px solid $ACCENT; border-radius: 12px; color: $ACCENT_INK; font-weight: 600;
    qproperty-alignment: AlignCenter;
}
QLabel#StepNumber:disabled { color: $DISABLED; border-color: $DISABLED; }
QLabel#StepTitle { font-weight: 600; }
QLabel#StepKey, QLabel#PanelCount { color: $SECONDARY; font-size: 11px; }
QLabel#StepTitle:disabled, QLabel#StepKey:disabled { color: $DISABLED; }
QLabel#PanelTitle { font-size: 14px; font-weight: 600; }
QLabel#FieldLabel { color: $SECONDARY; font-size: 12px; }
QLabel#ProgressTitle { font-size: 14px; font-weight: 600; }
QLabel#DialogTitle { font-size: 16px; font-weight: 600; }
QLabel#DialogSubtitle { color: $SECONDARY; font-size: 12px; }
QLabel#Motto { color: $SECONDARY; font-size: 13px; }
QAbstractItemView#DialogList { background: $BACKGROUND; border: 1px solid $BORDER; border-radius: 8px; padding: 2px; }
QTreeView#DialogList::item, QListView#DialogList::item { height: 28px; }
QLabel#CoverBox { background: $FIELD; border: 1px solid $BORDER; border-radius: 8px; }
QSplitter::handle { background: transparent; }
QDialogButtonBox { button-layout: 0; }  /* the Windows order on every system: < Back, Next >, Cancel */
QDialogButtonBox QPushButton { min-height: 26px; min-width: 84px; }
QPushButton[row="true"] { min-height: 26px; }
QPushButton#DialogPrimary { background: $ACCENT; color: $ACCENT_TEXT; border: none; font-weight: 600; }
QPushButton#DialogPrimary:hover { background: $ACCENT_HOVER; }
QPushButton#DialogPrimary:disabled { background: $BUTTON; color: $DISABLED; }
QLabel#ProgressCount { color: $SECONDARY; font-size: 12px; }
QLabel#ProgressActivity, QLabel#SmallPrint { color: $SECONDARY; font-size: 11px; }
QProgressBar { background: $FIELD; border: none; border-radius: 4px; }
QProgressBar::chunk { background: $ACCENT; border-radius: 4px; }
QPushButton#ChipButton { padding: 3px 11px; min-width: 0; border-radius: 11px; }
QListWidget#SchemeChips { background: transparent; border: none; }
QPushButton#Chip, QPushButton#SepChip, QPushButton#DirChip, QPushButton#AddChip {
    background: $BUTTON; color: $TEXT; border: 1px solid $BORDER; border-radius: 6px;
    min-height: 26px; max-height: 26px; padding: 0 10px; min-width: 0;
}
QPushButton#SepChip { color: $SECONDARY; min-width: 8px; padding: 0 9px; }
QPushButton#DirChip { background: $SELECTION; color: $ACCENT_INK; border-color: $ACCENT; }
QPushButton#AddChip { background: transparent; color: $SECONDARY; border-style: dashed; border-color: $FIELD_BORDER; }
QPushButton#AddChip:checked { color: $ACCENT_INK; border-color: $ACCENT; }
QPushButton#Chip:hover, QPushButton#SepChip:hover, QPushButton#AddChip:hover { background: $HOVER; }
QPushButton#Chip:focus, QPushButton#SepChip:focus, QPushButton#DirChip:focus, QPushButton#AddChip:focus { border-color: $ACCENT; }
QFrame#ChipPick { background: $BACKGROUND; border: 1px solid $BUTTON; border-radius: 6px; }
QFrame#ChipPick QLabel, QFrame#ChipPick > QWidget { background: transparent; }
QLabel#SavedPath {
    background: $FIELD; color: $SECONDARY; border: 1px solid $BUTTON; border-radius: 6px; padding: 9px 11px;
    font-family: "$MONO"; font-size: 12px;
}
QWidget#PanelHost { background: $CHROME; }
QFrame#StepDivider { background: $BORDER; }
QFrame#LiveChip { background: $SELECTION; border: 1px solid $ACCENT; border-radius: 15px; }
QLabel#LiveChipText { color: $ACCENT_INK; background: transparent; font-weight: 600; }
QPushButton#LiveChipButton {
    background: $ACCENT; color: $ACCENT_TEXT; border: none; border-radius: 11px;
    min-height: 22px; min-width: 0; padding: 0 10px; font-weight: 600;
}
QPushButton#LiveChipButton:hover { background: $ACCENT_HOVER; }
QFrame#NewsChip { background: $BUTTON; border: 1px solid $ACCENT; border-radius: 15px; }
QPushButton#NewsChipButton, QPushButton#NewsChipClose {
    background: transparent; color: $ACCENT_INK; border: none; border-radius: 11px;
    min-height: 22px; min-width: 0; padding: 0 8px; font-weight: 600;
}
QPushButton#NewsChipClose { color: $SECONDARY; padding: 0 6px; font-weight: 400; }
QPushButton#NewsChipButton:hover, QPushButton#NewsChipClose:hover { background: $HOVER; }
QPushButton#NewsChipButton:focus, QPushButton#NewsChipClose:focus { border: 1px solid $ACCENT; }
QPushButton#HeaderButton[remote="true"], QPushButton#SummaryButton[remote="true"],
QPushButton#Primary[remote="true"], QPushButton#Step[remote="true"],
QPushButton#StepChoice[remote="true"] { border: 2px solid $WARNING; }
QMenu { background: $CHROME; color: $TEXT; border: 1px solid $BORDER; padding: 4px; }
QMenu::item { padding: 5px 22px; border-radius: 4px; }
QMenu::item:selected { background: $SELECTION; color: $TEXT; }
QMenu::item:disabled { color: $DISABLED; }
QMenu::separator { height: 1px; background: $BORDER; margin: 4px 6px; }
QLineEdit, QComboBox, QTextEdit, QPlainTextEdit {
    background: $FIELD; color: $TEXT;
    border: 1px solid $FIELD_BORDER; border-radius: 6px;
    selection-background-color: $SELECTION; selection-color: $TEXT;
}
QLineEdit, QComboBox { min-height: 26px; padding: 0 6px; }
QComboBox:editable { background: $FIELD; }
QComboBox::drop-down { border: none; width: 18px; }
QComboBox::down-arrow { image: url("$ARROW"); width: 10px; height: 6px; }
QComboBox::down-arrow:disabled { image: none; }
QComboBox QLineEdit, QAbstractSpinBox QLineEdit {
    border: none; border-radius: 0; background: transparent; min-height: 0; padding: 0;
}
QAbstractItemView QLineEdit { min-height: 0; padding: 0; border-radius: 0; }
QLineEdit:focus, QComboBox:focus,
QTextEdit:focus, QPlainTextEdit:focus { border-color: $ACCENT; }
QLineEdit:disabled, QComboBox:disabled { color: $DISABLED; }
QFrame#TypeField { background: $FIELD; border: 1px solid $FIELD_BORDER; border-radius: 6px; }
QFrame#TypeField:focus { border-color: $ACCENT; }
QLabel#TypeArrow { image: url("$ARROW"); }
QFrame#TypeChip { background: $BUTTON; border: 1px solid $BORDER; border-radius: 5px; }
QFrame#TypeChip QLabel { font-size: 12px; }
QFrame#TypeChip[unknown="true"] { background: $WARNING_BACKGROUND; border-color: $WARNING_TEXT; }
QFrame#TypeChip[unknown="true"] QLabel { color: $WARNING_TEXT; }
QFrame#TypeChip[current="true"] { border-color: $ACCENT; background: $SELECTION; }
QToolButton#ChipCross { background: transparent; border: none; border-radius: 4px; padding: 0; margin: 0;
    min-width: 0; min-height: 0; }
QToolButton#ChipCross:hover { background: $HOVER; }
QFrame#TypeList { background: $BACKGROUND; border: 1px solid $FIELD_BORDER; }
QFrame#TypeList QScrollArea, QWidget#TypeListInner { background: $BACKGROUND; }
QFrame#TypeLine { background: $BORDER; border: none; }
QLabel#TypeHeading { color: $SECONDARY; font-size: 12px; padding: 3px 6px; }
QFrame#TypeList QCheckBox, QFrame#TypeList QRadioButton { padding: 4px 6px; border-radius: 4px; }
QFrame#TypeList QCheckBox:hover, QFrame#TypeList QRadioButton:hover,
QFrame#TypeList QCheckBox:focus, QFrame#TypeList QRadioButton:focus { background: $SELECTION; }
QFrame#TypeList QCheckBox::indicator, QFrame#TypeList QRadioButton::indicator {
    width: 13px; height: 13px; background: $FIELD; border: 1px solid $FIELD_BORDER; border-radius: 3px; }
QFrame#TypeList QRadioButton::indicator { border-radius: 7px; }
QFrame#TypeList QCheckBox::indicator:checked { background: $ACCENT; border-color: $ACCENT; image: url("$CHECK"); }
QFrame#TypeList QRadioButton::indicator:checked { width: 7px; height: 7px; background: $ACCENT_TEXT;
    border: 4px solid $ACCENT; border-radius: 7px; }
QPushButton#TypeAction { background: transparent; border: none; border-radius: 4px; text-align: left;
    padding: 4px 6px; min-width: 0; min-height: 0; }
QPushButton#TypeAction:hover, QPushButton#TypeAction:focus { background: $SELECTION; }
QAbstractItemView {
    background: $BACKGROUND; alternate-background-color: $ALTERNATE; color: $TEXT;
    border: none; outline: 0;
    selection-background-color: $SELECTION; selection-color: $TEXT;
}
QAbstractItemView::item { padding: 0 4px; }
QAbstractItemView::item:selected { background: $SELECTION; color: $TEXT; }
QAbstractItemView::item:selected:!active { background: $SELECTION; }
QHeaderView { background: $BACKGROUND; }
QHeaderView::section { background: $BACKGROUND; color: $SECONDARY; font-weight: 500;
    border: none; border-bottom: 1px solid $BORDER; padding: 6px 8px; }
QHeaderView::section:horizontal { border-right: 1px solid $FIELD_BORDER; }
QTableCornerButton::section { background: $BACKGROUND; border: none; }
QPushButton { background: $BUTTON; color: $TEXT; border: 1px solid $FIELD_BORDER;
    border-radius: 6px; padding: 4px 12px; min-width: 58px; }
QPushButton:hover { background: $HOVER; }
QPushButton:pressed { background: $SELECTION; }
QPushButton:default { border-color: $ACCENT; }
QPushButton:focus { border-color: $ACCENT; }
QPushButton#SourceMove { min-width: 38px; max-width: 38px; min-height: 38px; max-height: 38px;
    padding: 0; font-size: 16px; }
QPushButton:disabled { color: $DISABLED; }
QPushButton#RowAction { background: transparent; color: $ACCENT; border: 1px solid $ACCENT;
    border-radius: 5px; padding: 0 8px; margin: 3px 4px; min-width: 0; }
QPushButton#RowAction:hover { background: $SELECTION; }
QTabWidget::pane { border: 1px solid $BORDER; border-radius: 6px; }
QTabBar::tab { background: transparent; color: $SECONDARY; padding: 6px 12px;
    border-bottom: 2px solid transparent; }
QTabBar::tab:selected { color: $TEXT; border-bottom-color: $ACCENT; }
QFrame#Segmented { background: $FIELD; border: 1px solid $FIELD_BORDER; border-radius: 6px; }
QPushButton#SegmentButton { background: transparent; color: $SECONDARY; border: none; border-radius: 4px;
    padding: 0 13px; min-height: 26px; min-width: 0; font-weight: 500; }
QPushButton#SegmentButton:hover { color: $TEXT; background: transparent; }
QPushButton#SegmentButton:checked { background: $ACCENT; color: $ACCENT_TEXT; font-weight: 600; }
QPushButton#SegmentButton:focus { border: 1px solid $ACCENT_HOVER; }
QWidget#OptionsPage { background: $BACKGROUND; }
QWidget#OptionsFooter { background: $CHROME; border-top: 1px solid $BUTTON; }
QPushButton#SectionLink { background: transparent; color: $SECONDARY; border: none; border-radius: 6px;
    padding: 5px 10px; min-width: 0; font-weight: 500; }
QPushButton#SectionLink:hover { color: $TEXT; background: transparent; }
QPushButton#SectionLink:checked { background: $SELECTION; color: $TEXT; }
QFrame#SectionRule { background: $BUTTON; border: none; min-height: 1px; max-height: 1px; }
QLabel#SectionTitle { font-size: 14px; font-weight: 600; }
QLabel#SetupWarning { background: $WARNING_BACKGROUND; border: 1px solid $WARNING; border-radius: 6px; padding: 10px 12px; }
QStackedWidget#OptionsPage { background: $BACKGROUND; }
QPushButton#PageCard { background: $BUTTON; color: $TEXT; border: 1px solid $BORDER; border-radius: 8px;
    min-height: 52px; min-width: 0; padding: 0; text-align: left; }
QPushButton#PageCard:hover { background: $HOVER; }
QPushButton#PageCard:checked { background: $HOVER; border: 2px solid $ACCENT; }
QPushButton#PageCard QLabel { background: transparent; }
QFrame#StatusBox { background: $BUTTON; border: 1px solid $BORDER; border-radius: 8px; }
QFrame#StatusBox QLabel { background: transparent; }
QLabel#StatusNow { font-weight: 600; }
QLabel#StatusOld { color: $SECONDARY; font-size: 12px; }
QLabel#StatusTime { color: $SECONDARY; font-size: 11px; }
QProgressBar#StatusBar { background: $FIELD; border: none; border-radius: 2px; min-height: 4px; max-height: 4px; }
QProgressBar#StatusBar::chunk { background: $ACCENT; border-radius: 2px; }
QScrollArea#NewsCards, QWidget#NewsCardsInner { background: transparent; }
QFrame#NewsCard { background: $PANEL; border: 1px solid $BORDER; border-radius: 8px; }
QFrame#NewsCard QLabel { background: transparent; }
QLabel#NewsCardTitle { color: $ACCENT_INK; font-weight: 600; font-size: 14px; }
QLabel#NewsCardTitleSecond { color: $ACCENT_2; font-weight: 600; font-size: 14px; }
QLabel#NewsLead { font-size: 14px; }
QFrame#OptionsCard { background: $BUTTON; border: 1px solid $BORDER; border-radius: 8px; }
QFrame#LinkRow { background: $FIELD; border-radius: 6px; }
QFrame#OptionsCard QLabel, QFrame#OptionsCard > QWidget { background: transparent; }
QLabel#StepBadge { background: $BUTTON; color: $ACCENT_INK; border-radius: 11px; font-size: 12px; font-weight: 700;
    min-width: 22px; max-width: 22px; min-height: 22px; max-height: 22px; }
QListWidget#HelpNav { background: $CHROME; border: none; padding: 12px 10px; outline: none; }
QListWidget#HelpNav::item { padding-left: 10px; border-radius: 6px; }
QTextBrowser#HelpText { background: $BACKGROUND; border: none; border-radius: 0; selection-background-color: $SELECTION; }
QLabel#NumberSample { background: $FIELD; border: 1px solid $BORDER; border-radius: 6px; padding: 6px 11px; }
QListWidget#CoverSources { background: transparent; border: none; }
QGroupBox { border: 1px solid $BORDER; border-radius: 6px; margin-top: 8px; }
QGroupBox::title { subcontrol-origin: margin; left: 8px; padding: 0 4px; }
QStatusBar { background: $CHROME; border-top: 1px solid $BORDER; color: $SECONDARY; }
QStatusBar::item { border: none; }
QStatusBar QLabel { color: $SECONDARY; padding: 0 6px; }
QScrollArea { background: transparent; border: none; }
QScrollBar:vertical { background: transparent; width: 12px; margin: 0; }
QScrollBar:horizontal { background: transparent; height: 12px; margin: 0; }
QScrollBar::handle { background: $BORDER; border-radius: 4px; margin: 2px; }
QScrollBar::handle:vertical { min-height: 28px; }
QScrollBar::handle:horizontal { min-width: 28px; }
QScrollBar::handle:hover { background: $FIELD_BORDER; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: none; }
QToolTip { background: $CHROME; color: $TEXT; border: 1px solid $BORDER; }
""")


def style_sheet() -> str:
    folder = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "resources")
    arrow, check = (os.path.join(folder, f"{name}-{CURRENT}.png").replace("\\", "/")     # style sheets want /
                    for name in ("arrow", "check"))
    return _STYLE.substitute(THEMES[CURRENT], ARROW=arrow, CHECK=check, MONO=mono_family())


class AppStyle(QProxyStyle):
    """Paint crisp focus and field frames without changing Fusion geometry."""

    def drawPrimitive(self, element, option, painter, widget=None):
        if element == QStyle.PrimitiveElement.PE_FrameFocusRect:
            view = widget
            while view is not None and not isinstance(view, QAbstractItemView):
                view = view.parentWidget()
            in_view = view is not None and (
                widget is view or widget is view.viewport()
                or view.viewport().isAncestorOf(widget)
            )
            if in_view:
                return                          # the selected row is mark enough
            if not option.state & QStyle.StateFlag.State_KeyboardFocusChange:
                return
            painter.save()
            painter.setPen(QColor(globals()["ACCENT"]))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(option.rect.adjusted(0, 0, -1, -1))
            painter.restore()
            return
        super().drawPrimitive(element, option, painter, widget)

    def drawComplexControl(self, control, option, painter, widget=None):
        super().drawComplexControl(control, option, painter, widget)
        if control == QStyle.ComplexControl.CC_SpinBox and option.frame:
            g = globals()
            color = g["ACCENT"] if option.state & QStyle.StateFlag.State_HasFocus else g["FIELD_BORDER"]
            painter.save()
            painter.setPen(QColor(color))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(option.rect.adjusted(0, 0, -1, -1))
            painter.restore()


_MONO_WISHES = ("JetBrains Mono", "Cascadia Mono", "SF Mono", "Menlo", "Consolas", "DejaVu Sans Mono")


@functools.cache
def mono_family() -> str:
    """The first of the wished monospace fonts that is installed, else the system's. A font
    the system does not have makes Qt look for a substitute at every start, which takes time."""
    from PySide6.QtGui import QFontDatabase
    installed = set(QFontDatabase.families())
    return next((f for f in _MONO_WISHES if f in installed),
                QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont).family())


def apply_theme(app: QApplication, name: str = "mocha") -> None:
    """Apply a theme; the window modules imported afterwards use its colors."""
    use(name)
    if hasattr(app.styleHints(), "setColorScheme"):       # also colors native window frames
        app.styleHints().setColorScheme(Qt.ColorScheme.Light if CURRENT == "latte" else Qt.ColorScheme.Dark)
    app.setStyle(AppStyle(QStyleFactory.create("Fusion")))
    app.setPalette(app_palette())
    app.setStyleSheet(style_sheet())
