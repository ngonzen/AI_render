"""Apply the UI language to a widget tree (the source strings are Vietnamese, see render_ai.i18n)."""
from __future__ import annotations

from PySide6.QtWidgets import (QAbstractButton, QComboBox, QDialog, QLabel, QLineEdit, QPlainTextEdit, QSpinBox,
                               QTableWidget, QWidget)

from ..i18n import language, tr


def retranslate(root: QWidget) -> None:
    if language() != "en":
        return
    widgets = [root, *root.findChildren(QWidget)]
    for w in widgets:
        tip = w.toolTip()
        if tip and tr(tip, False) != tip:
            w.setToolTip(tr(tip, False))
        if isinstance(w, QLabel):
            t = w.text()
            if t and tr(t) != t:
                w.setText(tr(t))
        elif isinstance(w, QAbstractButton) and w.objectName() != "SceneCheck":
            t = w.text()
            if t and tr(t) != t:
                w.setText(tr(t))
        elif isinstance(w, (QLineEdit, QPlainTextEdit)):
            t = w.placeholderText()
            if t and tr(t) != t:
                w.setPlaceholderText(tr(t))
        elif isinstance(w, QComboBox) and w.objectName() != "ProjectPicker":
            for i in range(w.count()):
                t = w.itemText(i)
                if tr(t) != t:
                    w.setItemText(i, tr(t))
        elif isinstance(w, QSpinBox):
            if tr(w.suffix()) != w.suffix():
                w.setSuffix(tr(w.suffix()))
        elif isinstance(w, QTableWidget):
            for c in range(w.columnCount()):
                it = w.horizontalHeaderItem(c)
                if it and tr(it.text()) != it.text():
                    it.setText(tr(it.text()))
        if isinstance(w, QDialog) and tr(w.windowTitle()) != w.windowTitle():
            w.setWindowTitle(tr(w.windowTitle()))
