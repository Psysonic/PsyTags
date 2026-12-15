"""Header and step bar above the list: the whole workflow, left to right."""
from __future__ import annotations

import sys

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QAction, QIcon, QKeySequence
from PySide6.QtWidgets import (QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSizePolicy,
                               QToolButton, QVBoxLayout, QWidget)

from ..i18n import tr
from .icons import icon, logo_pixmap

STEP_LEVELS = 3         # full, without the shortcuts, numbers only
HEADER_LEVELS = 2       # text, icons only
SEARCH_MIN_WIDTH = 120
WRAP_COLUMNS = 3       # steps per row when the bar wraps


def shortcut_text(action: QAction) -> str:
    """The action's first shortcut in the words of the keyboard: Strg+Umschalt+M, on a Mac
    with its symbols (⇧⌘M), where Qt puts Ctrl on the Command key."""
    if sys.platform == "darwin":
        return action.shortcut().toString(QKeySequence.SequenceFormat.NativeText)
    seq = action.shortcut().toString(QKeySequence.SequenceFormat.PortableText)
    return seq.replace("Ctrl", tr("Strg")).replace("Shift", tr("Umschalt"))


def _styled(widget: QWidget, name: str) -> QWidget:
    widget.setObjectName(name)
    widget.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
    return widget


def _label(text: str, name: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName(name)
    label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    return label


def _mark(button: QWidget, on: bool) -> None:
    try:
        button.setProperty("remote", on)
        button.style().unpolish(button)
        button.style().polish(button)
    except RuntimeError:                         # the window was replaced meanwhile
        pass


class ActionButton(QPushButton):
    """A button that triggers an action and follows its enabled state."""

    def __init__(self, action: QAction, text: str = "", name: str = "HeaderButton", parent=None):
        super().__init__(text, parent)
        self.setObjectName(name)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.action_ = action
        self.full_text = text
        self.setAccessibleName(text)
        self.clicked.connect(action.trigger)
        action.changed.connect(self._sync)
        self._sync()

    def _sync(self) -> None:
        self.setEnabled(self.action_.isEnabled())

    def set_level(self, level: int) -> None:
        """Level 1 shows the action's icon instead of the text."""
        self.setText("" if level else self.full_text)
        self.setIcon(self.action_.icon() if level else QIcon())
        self.setToolTip(self.full_text if level else "")

    def sizeHint(self):                          # the labels live in a layout, not in the button text
        return self.layout().totalSizeHint() if self.layout() else super().sizeHint()

    def minimumSizeHint(self):
        return self.layout().totalMinimumSize() if self.layout() else super().minimumSizeHint()


class _StepText:
    """Title and shortcut of a step, which give way when the bar gets narrow."""

    def _add_step_text(self, row: QHBoxLayout, number: int, title: str, hint: str) -> None:
        self.tip = f"{title} ({hint})"
        self.title_label = _label(title, "StepTitle")
        self.hint_label = _label(hint, "StepKey")
        self.text_layout = QVBoxLayout()
        self.text_layout.setSpacing(0)
        self.text_layout.addStretch(1)
        self.text_layout.addWidget(self.title_label)
        self.text_layout.addWidget(self.hint_label)
        self.text_layout.addStretch(1)
        row.addWidget(_label(str(number), "StepNumber"))
        row.addLayout(self.text_layout, 1)

    def set_level(self, level: int) -> None:
        self.hint_label.setVisible(level == 0)
        self.title_label.setVisible(level < 2)
        self.setToolTip(self.tip if level else "")
        self.text_layout.invalidate()
        self.layout().invalidate()
        self.updateGeometry()


class StepButton(_StepText, ActionButton):
    """One numbered step of the workflow; also the way to run just this step."""

    def __init__(self, number: int, title: str, hint: str, action: QAction, parent=None):
        super().__init__(action, "", "Step", parent)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 0, 12, 0)
        row.setSpacing(10)
        self._add_step_text(row, number, title, hint)


class SourceBox(QComboBox):
    """The Cover step's source: all in their order or one of them. The list is read anew each
    time it opens, so sources switched on or off in the options show up."""
    NAME = "Cover-Quelle"

    def __init__(self, window, parent=None):
        super().__init__(parent)
        self.setObjectName("StepSource")
        self.setAccessibleName(tr(self.NAME))
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.window_ = window
        self.refill()
        self.activated.connect(lambda i: self._choose(self.itemData(i)))

    def _choices(self) -> list[tuple[str, str]]:
        return self.window_.cover_step_choices()

    def _key(self) -> str:
        return self.window_.cover_step_key()

    def _choose(self, key: str) -> None:
        self.window_.set_cover_step_key(key)

    def refill(self) -> None:
        key = self._key()
        self.blockSignals(True)
        self.clear()
        for k, text in self._choices():
            self.addItem(text, k)
        i = self.findData(key)
        self.setCurrentIndex(i if i >= 0 else 0)      # a source that is gone: all in their order
        self.blockSignals(False)

    def showPopup(self) -> None:
        self.refill()
        super().showPopup()


class TagSourceBox(SourceBox):
    """The Tags step's source: the one asked first. The others follow in the order of the
    options; picking one here moves it to the top there."""
    NAME = "Tag-Quelle"

    def _choices(self) -> list[tuple[str, str]]:
        return self.window_.tag_step_choices()

    def _key(self) -> str:
        return self.window_.tag_step_key()

    def _choose(self, key: str) -> None:
        self.window_.set_tag_step_key(key)


class SplitStep(_StepText, QFrame):
    """A step with two ways to run it, e.g. on the selection or on the whole list. ``hint_widget``
    takes the place of the shortcut line (the Cover step's source)."""

    def __init__(self, number: int, title: str, hint: str, choices: list[tuple[str, QAction]], parent=None,
                 hint_widget: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("StepSplit")
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 0, 8, 0)
        row.setSpacing(10)
        self._add_step_text(row, number, title, hint)
        if hint_widget is not None:
            self.text_layout.replaceWidget(self.hint_label, hint_widget)
            self.hint_label.deleteLater()
            self.hint_label = hint_widget
        buttons = QVBoxLayout()
        buttons.setSpacing(2)
        buttons.addStretch(1)
        for label, action in choices:
            buttons.addWidget(ActionButton(action, label, "StepChoice"))
        buttons.addStretch(1)
        row.addLayout(buttons)


class PrimaryButton(ActionButton):
    def __init__(self, title: str, hint: str, action: QAction, parent=None):
        super().__init__(action, "", "Primary", parent)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        column = QVBoxLayout(self)
        column.setContentsMargins(22, 0, 22, 0)
        column.setSpacing(0)
        self.title = title
        self.tip = f"{title} ({hint})"
        self.title_label = _label(title, "PrimaryTitle")
        self.hint_label = _label(hint, "PrimaryKey")
        column.addStretch(1)
        column.addWidget(self.title_label)
        column.addWidget(self.hint_label)
        column.addStretch(1)

    def set_wrapped(self, on: bool) -> None:
        """Over the whole width in a row of its own, lower, when the steps wrap below it."""
        self.setProperty("wrapped", on)
        self.setSizePolicy(QSizePolicy.Policy.Expanding if on else QSizePolicy.Policy.Fixed,
                           QSizePolicy.Policy.Fixed)
        self.style().unpolish(self)
        self.style().polish(self)

    def set_level(self, level: int) -> None:
        self.hint_label.setVisible(level == 0)
        self.title_label.setText(self.title if level < 2 else tr("Auto"))
        self.setToolTip(self.tip if level else "")
        self.layout().invalidate()
        self.updateGeometry()


class TopBar(QWidget):
    """Goes into the main window's menu widget slot, above list and tag panel."""

    def __init__(self, window, parent=None):
        super().__init__(parent)
        self.header_buttons: list[ActionButton] = []
        self.step_widgets: list = []
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        self.header_bar = self._header(window)
        self.step_bar = self._steps(window)
        column.addWidget(self.header_bar)
        column.addWidget(self.step_bar)

    def minimumSizeHint(self) -> QSize:          # the bars fold, so they never hold the window wide
        return QSize(0, super().minimumSizeHint().height())

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        # only a new width counts: wrapping changes the height, and that must not start it again
        if self.isVisible() and event.size().width() != event.oldSize().width():
            self._fit(event.size().width())

    def showEvent(self, event) -> None:          # only now the style sheet decides the real sizes
        super().showEvent(event)
        self._fit(self.width())

    def _fit(self, width: int) -> None:
        self._fold(self.header_bar, self.header_buttons, HEADER_LEVELS, width)
        # one row while everything fits with its labels; otherwise the main button gets a row of its
        # own and the steps two rows of three, still labelled; only then do the labels give way
        for widget in self.step_widgets:
            widget.set_level(0)
        wrap = self._one_row_width() > width
        self._arrange(wrap)              # only a change moves widgets: moving them resizes the bar again
        self._release_widths()           # the folding measures without the widths held before
        if wrap:
            self._fold(self.step_bar, self.step_widgets, STEP_LEVELS, width)
        self._hold_widths(wrap)

    def _release_widths(self) -> None:
        grid = self.step_bar.layout()
        for column in range(grid.columnCount()):
            grid.setColumnMinimumWidth(column, 0)

    def _hold_widths(self, wrapped: bool) -> None:
        """Every step keeps at least its full width. The columns share the room by stretch,
        which knows nothing of a step that needs more, such as the Cover step with a long
        source name: its buttons were pressed to "sw" and "Alle"."""
        grid = self.step_bar.layout()
        for i, step in enumerate(self.step_widgets[1:]):
            column = i % WRAP_COLUMNS if wrapped else 2 + i
            grid.setColumnMinimumWidth(column, max(grid.columnMinimumWidth(column), step.sizeHint().width()))

    def _one_row_width(self) -> int:
        """What the bar needs in one row with every label, worked out without moving anything."""
        grid = self.step_bar.layout()
        margins = grid.contentsMargins()
        parts = self.step_widgets[:1] + [self._divider] + self.step_widgets[1:]
        return (sum(w.sizeHint().width() for w in parts) + grid.horizontalSpacing() * (len(parts) - 1)
                + margins.left() + margins.right())

    def _arrange(self, wrapped: bool) -> None:
        if wrapped == self.wrapped:
            return
        self.wrapped = wrapped
        grid: QGridLayout = self.step_bar.layout()
        primary, steps = self.step_widgets[0], self.step_widgets[1:]
        for widget in [primary, self._divider] + steps:
            grid.removeWidget(widget)
        for column in range(len(steps) + 2):
            grid.setColumnStretch(column, 0)
        primary.set_wrapped(wrapped)
        self._divider.setVisible(not wrapped)
        if wrapped:
            grid.addWidget(primary, 0, 0, 1, WRAP_COLUMNS)
            for i, step in enumerate(steps):
                grid.addWidget(step, 1 + i // WRAP_COLUMNS, i % WRAP_COLUMNS)
            for column in range(WRAP_COLUMNS):
                grid.setColumnStretch(column, 1)
        else:
            grid.addWidget(primary, 0, 0)
            grid.addWidget(self._divider, 0, 1)
            for i, step in enumerate(steps):
                grid.addWidget(step, 0, 2 + i)
                grid.setColumnStretch(2 + i, 1)
        grid.invalidate()
        # the main window sizes its menu widget from the hint: tell it the bar got higher or lower
        self.step_bar.updateGeometry()
        self.updateGeometry()
        host = self.parentWidget()
        if host is not None and host.layout() is not None:
            host.layout().invalidate()

    @staticmethod
    def _fold(bar: QWidget, widgets: list, levels: int, width: int) -> None:
        """Use the fullest level that fits; the last one is the floor."""
        for level in range(levels):
            for widget in widgets:
                widget.set_level(level)
            bar.layout().invalidate()
            if bar.layout().totalSizeHint().width() <= width:      # minimum sizes would clip the labels
                return

    def _header(self, w) -> QWidget:
        bar = _styled(QWidget(), "Header")
        row = QHBoxLayout(bar)
        row.setContentsMargins(16, 10, 16, 10)
        row.setSpacing(8)
        title = QLabel()
        title.setObjectName("Wordmark")
        title.setPixmap(logo_pixmap(32))
        title.setAccessibleName("PsyTags")
        row.addWidget(title)
        def add(action: QAction, text: str, name: str = "HeaderButton") -> None:
            button = ActionButton(action, text, name)
            self.header_buttons.append(button)
            row.addWidget(button)
        add(w.act_dir, tr("Ordner öffnen"))
        add(w.act_add_dir, tr("Ordner hinzufügen"))
        self.search = QLineEdit()
        self.search.setObjectName("Search")
        self.search.setPlaceholderText(tr("Suchen in allen Spalten"))
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(SEARCH_MIN_WIDTH)
        row.addWidget(self.search, 1)
        self.live_chip = self._live_chip(w)
        row.addWidget(self.live_chip)
        self.news_chip = self._news_chip(w)
        row.addWidget(self.news_chip)
        add(w.act_undo, tr("Rückgängig"))
        add(w.act_save, tr("Speichern"))
        add(w.act_batch_summary, tr("Übersicht"), "SummaryButton")
        menu = QToolButton()
        menu.setObjectName("MenuButton")
        menu.setText("≡")
        menu.setToolTip(tr("Menü"))
        menu.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu.setMenu(w.app_menu)
        row.addWidget(menu)
        return bar

    def _live_chip(self, w) -> QWidget:
        """Shown while a program controls the window (ui/remote.py), with the way to end it."""
        chip = _styled(QFrame(), "LiveChip")
        chip.setToolTip(tr("Ein Programm auf diesem Rechner steuert PsyTags. Jeder Schritt lässt sich mit "
                           "Rückgängig zurücknehmen."))
        chip.setAccessibleName(tr("Ferngesteuert"))
        row = QHBoxLayout(chip)
        row.setContentsMargins(10, 2, 3, 2)
        row.setSpacing(6)
        mark = QLabel()
        mark.setPixmap(icon("live").pixmap(14, 14))
        row.addWidget(mark)
        row.addWidget(_label(tr("Ferngesteuert"), "LiveChipText"))
        self.live_stop = QPushButton(tr("Trennen"))
        self.live_stop.setObjectName("LiveChipButton")
        self.live_stop.setAccessibleName(tr("Fernsteuerung trennen"))
        self.live_stop.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.live_stop.clicked.connect(w.end_remote_control)
        row.addWidget(self.live_stop)
        chip.hide()
        return chip

    def _news_chip(self, w) -> QWidget:
        """After an update: what is new in this version, until opened or dismissed."""
        chip = _styled(QFrame(), "NewsChip")
        row = QHBoxLayout(chip)
        row.setContentsMargins(4, 2, 3, 2)
        row.setSpacing(0)
        self.news_open = QPushButton()
        self.news_open.setObjectName("NewsChipButton")
        self.news_open.setIcon(icon("whats-new"))
        self.news_open.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.news_open.clicked.connect(w.show_whats_new)
        row.addWidget(self.news_open)
        close = QPushButton("×")
        close.setObjectName("NewsChipClose")
        close.setAccessibleName(tr("Hinweis ausblenden"))
        close.setToolTip(tr("Hinweis ausblenden"))
        close.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        close.clicked.connect(w.dismiss_whats_new)
        row.addWidget(close)
        chip.hide()
        return chip

    def set_whats_new(self, version: str) -> None:
        """Shows the chip for version; an empty version hides it."""
        if version:
            self.news_open.setText(tr("Neu in {1}", version))
            self.news_open.setAccessibleName(tr("Was ist neu in PsyTags {1}", version))
        self.news_chip.setVisible(bool(version))
        if self.isVisible():                    # while the window is built, its first resize fits it
            self._fit(self.width())

    def set_live(self, on: bool) -> None:
        self.live_chip.setVisible(on)
        self._fit(self.width())

    def flash(self, action: QAction) -> None:
        """Mark the buttons of ``action`` for a moment, so the user sees what was started."""
        buttons = [b for b in self.findChildren(ActionButton) if b.action_ is action]
        for b in buttons:
            _mark(b, True)
        QTimer.singleShot(1500, lambda: [_mark(b, False) for b in buttons])

    def _steps(self, w) -> QWidget:
        bar = _styled(QWidget(), "StepBar")
        grid = QGridLayout(bar)
        grid.setContentsMargins(16, 12, 16, 12)
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(6)
        primary = PrimaryButton(tr("Alle Alben automatisch"), shortcut_text(w.act_auto_all), w.act_auto_all)
        holder = QWidget()                      # the divider with room on both sides
        line = QHBoxLayout(holder)
        line.setContentsMargins(8, 0, 8, 0)
        divider = QFrame()
        divider.setObjectName("StepDivider")
        divider.setFixedWidth(1)
        line.addWidget(divider)
        self._divider = holder
        self.wrapped = None
        moods = SplitStep(1, tr("Moods"), shortcut_text(w.act_moods),
                          [(tr("Auswahl"), w.act_moods), (tr("Alle"), w.act_moods_all)])
        self.step_widgets += [primary, moods]
        steps = [(tr("Tags"), "", w.act_auto_mb, w.act_auto_mb_all),
                 (tr("Nummern"), shortcut_text(w.act_numbers), w.act_numbers, w.act_numbers_all),
                 (tr("Cover"), "", w.act_cover_fetch, w.act_cover_fetch_all),
                 (tr("Genres"), shortcut_text(w.act_lastfm), w.act_lastfm, w.act_lastfm_all)]
        for number, (title, hint, selection, everything) in enumerate(steps, 2):
            source = None
            if selection is w.act_cover_fetch:
                source = self.cover_source = SourceBox(w)
            elif selection is w.act_auto_mb:
                source = self.tag_source = TagSourceBox(w)
            if source is not None:
                hint = tr("Quelle: {1}", source.currentText())       # the tooltip of a narrow bar
                # another source can have a longer name: lay the bar out again for it
                source.currentIndexChanged.connect(lambda _i: self.isVisible() and self._fit(self.width()))
            step = SplitStep(number, title, hint, [(tr("Auswahl"), selection), (tr("Alle"), everything)],
                             hint_widget=source)
            self.step_widgets.append(step)
        rename = SplitStep(6, tr("Umbenennen"), shortcut_text(w.act_ttf),
                           [(tr("Auswahl"), w.act_ttf), (tr("Alle"), w.act_ttf_all)])
        self.step_widgets.append(rename)
        self.step_bar = bar                     # _arrange places the widgets
        self._arrange(False)
        return bar
