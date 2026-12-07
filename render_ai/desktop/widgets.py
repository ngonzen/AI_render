"""Small reusable Qt widgets for the desktop app."""
from __future__ import annotations

import io
import re
import traceback
from typing import Callable

from PIL import Image
from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, QTimer, Signal, Slot
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout,
                               QWidget)

from ..i18n import tr
from .style import C


def button(text: str, kind: str = "", tip: str = "", slot: Callable | None = None, enabled: bool = True) -> QPushButton:
    b = QPushButton(text)
    if kind:
        b.setProperty("kind", kind)
    if tip:
        b.setToolTip(tip)
    if slot:
        b.clicked.connect(lambda *_: slot())
    b.setEnabled(enabled)
    b.setCursor(Qt.PointingHandCursor)
    return b


def label(text: str = "", *, name: str = "", muted: bool = False, wrap: bool = False, rich: bool = False) -> QLabel:
    lb = QLabel(text)
    if name:
        lb.setObjectName(name)
    if muted:
        lb.setProperty("muted", True)
    lb.setWordWrap(wrap)
    lb.setTextFormat(Qt.RichText if rich else Qt.PlainText)
    return lb


_MD = re.compile(r":(\w+)(?:-badge)?\[(.*?)\]")


def badges_row(md: str) -> QWidget:
    """Turn ':green-badge[Đã xong] :orange-badge[Chờ duyệt]' (ui_text output) into small pill labels."""
    w = QWidget()
    lay = QHBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(4)
    for color, text in _MD.findall(md):
        b = QLabel(text)
        b.setProperty("badge", color if color in ("green", "orange", "red", "blue", "gray") else "gray")
        lay.addWidget(b)
    lay.addStretch(1)
    return w


def banner(text: str, tone: str = "info") -> QLabel:
    b = QLabel(text)
    b.setObjectName("Banner")
    b.setProperty("tone", tone)
    b.setWordWrap(True)
    return b


def hbox(*items, spacing: int = 8) -> QWidget:
    """Row of widgets; None inserts a stretch."""
    w = QWidget()
    lay = QHBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(spacing)
    for it in items:
        if it is None:
            lay.addStretch(1)
        else:
            lay.addWidget(it)
    return w


class SuggestBox(QWidget):
    """Single-line field with a drop-down of common choices. Pick one or type anything.
    mode 'replace': a pick replaces the text; 'append': a pick is added to the comma-separated list."""

    def __init__(self, text: str, choices: list[tuple[str, str]], mode: str, placeholder: str = ""):
        from PySide6.QtWidgets import QComboBox
        super().__init__()
        self.mode = mode
        self.choices = choices
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.box = QComboBox()
        self.box.setEditable(True)
        self.box.setInsertPolicy(QComboBox.NoInsert)
        self.box.setMaxVisibleItems(12)
        for label_, value in choices:
            self.box.addItem(label_, value)
        self.box.setCurrentIndex(-1)
        self.edit = self.box.lineEdit()
        self.edit.setPlaceholderText(placeholder)
        self.edit.setText(text)
        self._before = text  # what the user typed; the combo overwrites the field with the label on a pick
        self.edit.textEdited.connect(lambda t: setattr(self, "_before", t))
        self.box.activated.connect(self._picked)
        lay.addWidget(self.box)

    def _picked(self, i: int):
        from .suggestions import apply
        self._before = apply(self.mode, self._before, self.box.itemData(i))
        self.box.setCurrentIndex(-1)
        self.edit.setText(self._before)

    def text(self) -> str:
        return self.edit.text()


class Card(QFrame):
    def __init__(self, selected: bool = False):
        super().__init__()
        self.setObjectName("Card")
        self.setProperty("selected", "true" if selected else "false")
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(12, 12, 12, 12)
        self.lay.setSpacing(8)

    def add(self, w: QWidget) -> QWidget:
        self.lay.addWidget(w)
        return w


def pixmap(data: bytes) -> QPixmap:
    pm = QPixmap()
    pm.loadFromData(data)
    return pm


def pil_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


class ImageBox(QLabel):
    """Image scaled to a fixed width, keeping its ratio, with rounded look via the card around it."""

    def __init__(self, data: bytes | None, width: int = 280, placeholder: str = "Chưa có ảnh"):
        super().__init__()
        self.setAlignment(Qt.AlignCenter)
        if data:
            pm = pixmap(data)
            self.setPixmap(pm.scaled(width, int(width * 1.25), Qt.KeepAspectRatio, Qt.SmoothTransformation))
        else:
            self.setText(placeholder)
            self.setMinimumSize(width, int(width * 0.6))
            self.setStyleSheet(f"background:{C['canvas']}; border-radius:10px; color:{C['muted']}")
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)


class GridCanvas(QWidget):
    """Light canvas with a faint square grid, like the reference design."""

    def paintEvent(self, _e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(C["canvas"]))
        p.setPen(QPen(QColor(C["grid"]), 1))
        step = 48
        for x in range(0, self.width(), step):
            p.drawLine(x, 0, x, self.height())
        for y in range(0, self.height(), step):
            p.drawLine(0, y, self.width(), y)


class Section(QWidget):
    """Right-panel section: UPPERCASE header with a — / + toggle, collapsible body."""

    def __init__(self, title: str, expanded: bool = True):
        super().__init__()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 6, 0, 6)
        outer.setSpacing(8)
        head = QHBoxLayout()
        self.title = label(tr(title).upper(), name="PanelHeader")
        self.toggle = button("—" if expanded else "+", "ghost", slot=self._flip)
        head.addWidget(self.title)
        head.addStretch(1)
        head.addWidget(self.toggle)
        outer.addLayout(head)
        self.body = QWidget()
        self.lay = QVBoxLayout(self.body)
        self.lay.setContentsMargins(0, 0, 0, 4)
        self.lay.setSpacing(8)
        outer.addWidget(self.body)
        sep = QFrame()
        sep.setObjectName("PanelSep")
        outer.addWidget(sep)
        self.body.setVisible(expanded)

    def _flip(self):
        self.body.setVisible(not self.body.isVisible())
        self.toggle.setText("—" if self.body.isVisible() else "+")

    def add(self, w: QWidget) -> QWidget:
        self.lay.addWidget(w)
        return w


def suffix_field(value: str, suffix: str, placeholder: str = ""):
    """Input with a small grey unit/label inside on the right (like '2'11"  Top' in the reference)."""
    from PySide6.QtWidgets import QLineEdit
    f = QFrame()
    f.setObjectName("Cell")
    lay = QHBoxLayout(f)
    lay.setContentsMargins(10, 0, 10, 0)
    e = QLineEdit(value)
    e.setObjectName("CellEdit")
    e.setPlaceholderText(placeholder)
    s = QLabel(suffix)
    s.setStyleSheet(f"color:{C['muted']}; font-size:11px")
    lay.addWidget(e, 1)
    lay.addWidget(s)
    f.setFixedHeight(36)
    return f, e


def dot_row(color: str, name: str, value: str = "") -> QWidget:
    """'● Doorway 1 ..... 7Ft' style row: colour dot, name, grey value on the right."""
    w = QWidget()
    lay = QHBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    d = QLabel()
    d.setFixedSize(22, 22)
    d.setStyleSheet(f"background:{color}; border-radius:11px; border:1px solid {C['line']}")
    n = QLabel(name)
    n.setStyleSheet("font-weight:600")
    v = QLabel(value)
    v.setStyleSheet(f"color:{C['muted']}")
    lay.addWidget(d)
    lay.addWidget(n, 1)
    lay.addWidget(v)
    return w


def action_row(text: str, slot: Callable, enabled: bool = True, tip: str = "") -> QPushButton:
    b = button(f"＋   {text}", slot=slot, enabled=enabled, tip=tip)
    b.setObjectName("ActionRow")
    return b


def grid(widgets: list[QWidget], cols: int) -> QWidget:
    w = QWidget()
    g = QGridLayout(w)
    g.setContentsMargins(0, 0, 0, 0)
    g.setHorizontalSpacing(14)
    g.setVerticalSpacing(14)
    for i, x in enumerate(widgets):
        g.addWidget(x, i // cols, i % cols, Qt.AlignTop | Qt.AlignLeft)
    g.setColumnStretch(cols, 1)
    return w


# ------------------------------------------------------------------------------------------ background work
class _Signals(QObject):
    done = Signal(object)
    failed = Signal(object)


class _Job(QRunnable):
    def __init__(self, fn, args, kw):
        super().__init__()
        self.fn, self.args, self.kw = fn, args, kw
        self.signals = _Signals()

    def run(self):
        try:
            out = self.fn(*self.args, **self.kw)
        except Exception as exc:  # noqa: BLE001 - reported to the UI
            exc.__traceback_text__ = traceback.format_exc()
            self.signals.failed.emit(exc)
        else:
            self.signals.done.emit(out)


class Runner(QObject):
    """Runs pipeline calls one at a time off the UI thread so the window stays responsive during API calls.
    sync=True runs inline (tests, screenshots)."""
    busy_changed = Signal(bool, str)

    def __init__(self, sync: bool = False):
        super().__init__()
        self.sync = sync
        self.pool = QThreadPool()
        self.pool.setMaxThreadCount(1)
        self.busy = False
        self._current = None

    def submit(self, label_: str, fn, args, kw, on_done, on_error):
        if self.busy:
            return False
        if self.sync:
            try:
                out = fn(*args, **kw)
            except Exception as exc:  # noqa: BLE001
                on_error(exc)
            else:
                on_done(out)
            return True
        self.busy = True
        self.busy_changed.emit(True, label_)
        job = _Job(fn, args, kw)
        self._current = (job, on_done, on_error)
        # Bound slots of this QObject (main thread) => queued delivery back on the UI thread, never in the worker.
        job.signals.done.connect(self._ok)
        job.signals.failed.connect(self._err)
        self.pool.start(job)
        return True

    @Slot(object)
    def _ok(self, value):
        self._finish(1, value)

    @Slot(object)
    def _err(self, exc):
        self._finish(2, exc)

    def _finish(self, which: int, value):
        job, on_done, on_error = self._current
        self._current = None
        self.busy = False
        self.busy_changed.emit(False, "")
        (on_done if which == 1 else on_error)(value)


class Toast(QLabel):
    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("Toast")
        self.setWordWrap(True)
        self.setMaximumWidth(520)
        self.hide()
        self._t = QTimer(self)
        self._t.setSingleShot(True)
        self._t.timeout.connect(self.hide)

    def show_text(self, text: str, tone: str = "ok", ms: int = 3500):
        self.setProperty("tone", tone)
        self.style().unpolish(self)
        self.style().polish(self)
        self.setText(tr(text))
        self.adjustSize()
        p = self.parentWidget()
        self.move((p.width() - self.width()) // 2, 70)
        self.raise_()
        self.show()
        self._t.start(ms if tone != "error" else max(ms, 7000))
