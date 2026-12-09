"""Setting up the tag panel inside the panel: sort the fields, switch them on and off, and add
fields from the catalog by their plain names."""
from __future__ import annotations

import copy

from PySide6.QtCore import QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton,
                               QStyle, QStyledItemDelegate, QVBoxLayout, QWidget)

from .. import fieldcatalog
from ..config import PanelField
from ..i18n import tr
from . import theme
from .controls import announce, primary

_KIND = Qt.ItemDataRole.UserRole + 1         # "group" or "field"
_HINT = Qt.ItemDataRole.UserRole + 2
_FIELD = Qt.ItemDataRole.UserRole


def field_text(f: PanelField) -> str:
    """The name of a panel field as the panel shows it."""
    return tr(fieldcatalog.label(f.name, f.value)).replace("&", "")


class _CatalogDelegate(QStyledItemDelegate):
    """A catalog entry in two lines, its name and what it holds; a group as a small heading."""
    FIELD_ROW, GROUP_ROW = 42, 28

    def sizeHint(self, option, index) -> QSize:
        return QSize(0, self.GROUP_ROW if index.data(_KIND) == "group" else self.FIELD_ROW)

    def paint(self, painter: QPainter, option, index) -> None:
        painter.save()
        r = option.rect
        if index.data(_KIND) == "group":
            f = QFont(option.font)
            f.setPointSizeF(max(7.0, f.pointSizeF() * 0.85))
            f.setBold(True)
            painter.setFont(f)
            painter.setPen(QColor(theme.SECONDARY))
            painter.drawText(r.adjusted(8, 0, -8, -3), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom,
                             index.data())
            painter.restore()
            return
        hot = option.state & (QStyle.StateFlag.State_Selected | QStyle.StateFlag.State_MouseOver)
        if hot:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(theme.SELECTION if option.state & QStyle.StateFlag.State_Selected else theme.HOVER))
            painter.drawRoundedRect(r.adjusted(2, 1, -2, -1), 5, 5)
        text = r.adjusted(8, 4, -8, -4)
        half = text.height() // 2
        painter.setPen(QColor(theme.TEXT))
        painter.drawText(QRect(text.left(), text.top(), text.width(), half),
                         Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                         option.fontMetrics.elidedText(index.data(), Qt.TextElideMode.ElideRight, text.width()))
        small = QFont(option.font)
        small.setPointSizeF(max(7.0, small.pointSizeF() * 0.9))
        painter.setFont(small)
        painter.setPen(QColor(theme.SECONDARY))
        hint = painter.fontMetrics().elidedText(index.data(_HINT) or "", Qt.TextElideMode.ElideRight, text.width())
        painter.drawText(QRect(text.left(), text.top() + half, text.width(), text.height() - half),
                         Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, hint)
        painter.restore()


class PanelCustomizer(QWidget):
    """The fields of the panel in their order with a switch each, below them the catalog.
    ``finished`` carries the new list of fields; ``advanced`` asks for the old dialog with
    names and formulas of one's own."""
    finished = Signal(list)
    advanced = Signal()

    def __init__(self, fields: list[PanelField], defaults: list[PanelField], parent=None):
        super().__init__(parent)
        self.fields = copy.deepcopy(fields)
        self._defaults = copy.deepcopy(defaults)
        self.announcement = ""
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(8)
        intro = QLabel(tr("Ziehen zum Umsortieren, Schalter zum Ein- und Ausblenden."))
        intro.setObjectName("FieldLabel")
        intro.setWordWrap(True)
        column.addWidget(intro)
        self._list_box = QVBoxLayout()
        self._list_box.setContentsMargins(0, 0, 0, 0)
        column.addLayout(self._list_box)
        self.sources = None
        add = QLabel(tr("Feld hinzufügen"))
        add.setObjectName("FieldLabel")
        column.addSpacing(4)
        column.addWidget(add)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("Feld suchen …"))
        self.search.setAccessibleName(tr("Feld suchen"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._fill_catalog)
        self.search.returnPressed.connect(self._add_first)
        add.setBuddy(self.search)
        column.addWidget(self.search)
        self.catalog = QListWidget()
        self.catalog.setObjectName("FieldCatalog")
        self.catalog.setAccessibleName(tr("Felder zum Hinzufügen"))
        self.catalog.setItemDelegate(_CatalogDelegate(self.catalog))
        self.catalog.setMouseTracking(True)
        self.catalog.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.catalog.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.catalog.setFixedHeight(6 * _CatalogDelegate.FIELD_ROW + 2 * _CatalogDelegate.GROUP_ROW)
        # read the field at once, add it after the signal: adding fills the list anew
        for signal in (self.catalog.clicked, self.catalog.activated):
            signal.connect(lambda index: index.data(_KIND) == "field"
                           and QTimer.singleShot(0, lambda f=index.data(_FIELD): self.add(f)))
        column.addWidget(self.catalog)
        foot = QHBoxLayout()
        foot.setSpacing(8)
        reset = QPushButton(tr("Standard"))
        reset.setToolTip(tr("Die Felder wie bei der Installation"))
        reset.clicked.connect(self.reset)
        own = QPushButton(tr("Erweitert …"))
        own.setToolTip(tr("Eigene Namen, Breiten und Formeln wie in Mp3tag"))
        own.clicked.connect(self.advanced)
        self.done = primary(QPushButton(tr("Fertig")))
        self.done.setDefault(True)
        self.done.clicked.connect(lambda: self.finished.emit(self.result()))
        for b in (reset, own):
            b.setAutoDefault(False)
            foot.addWidget(b)
        foot.addStretch(1)
        foot.addWidget(self.done)
        column.addLayout(foot)
        self._fill_list()
        self._fill_catalog()

    # -- the fields of the panel -----------------------------------------------------
    def _fill_list(self, current: int = -1) -> None:
        from .dialogs.options import SourceList
        if self.sources is not None:
            self.sources.setParent(None)
        self.sources = SourceList([(field_text(f), f.enabled) for f in self.fields], tr("Felder im Tag-Panel"))
        view = self.sources.view
        for i, f in enumerate(self.fields):
            view.item(i).setData(_FIELD, i)
            entry = fieldcatalog.find(f.value)
            view.item(i).setToolTip(tr(entry.hint) if entry else f.value)
        if current >= 0:
            view.setCurrentRow(current)
        self.sources.changed.connect(self._take_list)
        self._list_box.addWidget(self.sources)

    def _take_list(self) -> None:
        """Order and switches of the list back into the fields."""
        view = self.sources.view
        old = self.fields
        self.fields = []
        for i in range(view.count()):
            it = view.item(i)
            f = old[it.data(_FIELD)]
            f.enabled = it.checkState() == Qt.CheckState.Checked
            it.setData(_FIELD, i)
            self.fields.append(f)

    def result(self) -> list[PanelField]:
        self._take_list()
        return copy.deepcopy(self.fields)

    def reset(self) -> None:
        self.fields = copy.deepcopy(self._defaults)
        self._fill_list()
        self._fill_catalog()

    # -- the catalog ------------------------------------------------------------------
    def _fill_catalog(self, *_):
        self.catalog.clear()
        present = {f.value.upper() for f in self.fields}
        for group, entries in fieldcatalog.grouped(self.search.text(), present, tr):
            head = QListWidgetItem(tr(group))
            head.setData(_KIND, "group")
            head.setFlags(Qt.ItemFlag.NoItemFlags)
            self.catalog.addItem(head)
            for entry in entries:
                it = QListWidgetItem(tr(entry.name))
                it.setData(_KIND, "field")
                it.setData(_HINT, tr(entry.hint))
                it.setData(_FIELD, entry.field)
                it.setToolTip(f"{tr(entry.hint)} ({entry.field})")
                self.catalog.addItem(it)
        if not self.catalog.count():
            empty = QListWidgetItem(tr("Kein passendes Feld"))
            empty.setData(_KIND, "group")
            empty.setFlags(Qt.ItemFlag.NoItemFlags)
            self.catalog.addItem(empty)

    def _add_first(self) -> None:
        for i in range(self.catalog.count()):
            if self.catalog.item(i).data(_KIND) == "field":
                self.add(self.catalog.item(i).data(_FIELD))
                return

    def add(self, field: str) -> None:
        """A field of the catalog at the end of the panel, switched on."""
        entry = fieldcatalog.find(field)
        if entry is None or any(f.value.upper() == entry.field for f in self.fields):
            return
        self._take_list()
        self.fields.append(PanelField(entry.name, entry.field, size=entry.size, version=1))
        self._fill_list(len(self.fields) - 1)
        self._fill_catalog()
        self.announcement = tr("{1} hinzugefügt", tr(entry.name))
        announce(self, self.announcement)
