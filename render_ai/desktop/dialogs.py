"""Modal dialogs: settings (API keys), material table, regions, new view, manual direction."""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QLabel,
                               QLineEdit, QPlainTextEdit, QScrollArea, QSpinBox, QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget)

from .. import __version__
from ..errors import RenderAIError
from ..i18n import LANGUAGES, tr
from ..sketchup import load_export
from ..ui_text import translate
from .settings import Settings, app_dir
from .widgets import banner, button, hbox, label


class _Base(QDialog):
    def __init__(self, parent, title: str, width: int = 460):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(width)
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(22, 20, 22, 18)
        self.lay.setSpacing(12)
        head = label(title, name="SectionTitle")
        self.lay.addWidget(head)

    def showEvent(self, e):
        from .translate_ui import retranslate
        retranslate(self)
        super().showEvent(e)

    def finish(self, ok_text: str = "Lưu") -> None:
        bb = QDialogButtonBox()
        ok = bb.addButton(ok_text, QDialogButtonBox.AcceptRole)
        ok.setProperty("kind", "primary")
        bb.addButton("Huỷ", QDialogButtonBox.RejectRole)
        bb.accepted.connect(self.try_accept)
        bb.rejected.connect(self.reject)
        self.lay.addWidget(bb)

    def try_accept(self):
        self.accept()


# ------------------------------------------------------------------------------------------------ settings
class SettingsDialog(_Base):
    """API keys for the AI providers, model names and run options."""

    def __init__(self, parent, s: Settings):
        super().__init__(parent, "Cài đặt", 560)
        self.s = s
        self.lay.addWidget(label("API key được lưu trong hồ sơ Windows của bạn, chỉ dùng để gọi đúng nhà cung cấp.",
                                 muted=True, wrap=True))
        form = QFormLayout()
        form.setSpacing(8)
        form.setLabelAlignment(Qt.AlignRight)

        def key_field(value: str, ph: str) -> tuple[QLineEdit, QWidget]:
            e = QLineEdit(value)
            e.setEchoMode(QLineEdit.Password)
            e.setPlaceholderText(ph)
            eye = button("👁", "ghost", tip="Hiện / ẩn")
            eye.setCheckable(True)
            eye.toggled.connect(lambda on: e.setEchoMode(QLineEdit.Normal if on else QLineEdit.Password))
            return e, hbox(e, eye, spacing=4)

        self.openai, row = key_field(s.openai_api_key, "sk-…")
        form.addRow("OpenAI (ChatGPT)", row)
        self.gemini, row = key_field(s.gemini_api_key, "AIza…")
        form.addRow("Google Gemini", row)
        form.addRow(QLabel(""))
        self.models = {}
        for name, lab in [("text_model", "Model đề xuất hướng"), ("concept_model", "Model concept"),
                          ("render_model", "Model render"), ("post_model", "Model hậu kỳ")]:
            e = QLineEdit(getattr(s, name))
            form.addRow(lab, e)
            self.models[name] = e
        self.live = QCheckBox("Gọi API thật (có tính phí)")
        self.live.setChecked(s.live)
        form.addRow("Chế độ", self.live)
        form.addRow("", label("Tắt = chạy giả lập, không gọi API, để thử luồng.", muted=True))
        self.data_dir = QLineEdit(s.data_dir)
        self.data_dir.setPlaceholderText(str(app_dir() / "data"))
        pick = button("…", tip="Chọn thư mục", slot=self.pick_dir)
        form.addRow("Thư mục dữ liệu", hbox(self.data_dir, pick, spacing=4))
        self.timeout = QSpinBox()
        self.timeout.setButtonSymbols(QSpinBox.NoButtons)
        self.timeout.setRange(10, 1800)
        self.timeout.setValue(s.timeout_s)
        self.timeout.setSuffix(" giây")
        form.addRow("Timeout", self.timeout)
        self.retries = QSpinBox()
        self.retries.setButtonSymbols(QSpinBox.NoButtons)
        self.retries.setRange(0, 10)
        self.retries.setValue(s.max_retries)
        form.addRow("Thử lại", self.retries)
        self.lang = QComboBox()
        for code, name in LANGUAGES.items():
            self.lang.addItem(name, code)
        self.lang.setCurrentIndex(max(0, self.lang.findData(s.language)))
        form.addRow("Ngôn ngữ", self.lang)
        self.theme = QComboBox()
        self.theme.addItem("Sáng", "light")
        self.theme.addItem("Tối", "dark")
        self.theme.setCurrentIndex(max(0, self.theme.findData(s.theme)))
        form.addRow("Giao diện", self.theme)
        box = QWidget()
        box.setLayout(form)
        self.lay.addWidget(box)
        self.warn = banner("", "warn")
        self.warn.hide()
        self.lay.addWidget(self.warn)
        for w in (self.openai, self.gemini):
            w.textChanged.connect(self.check)
        self.live.toggled.connect(self.check)
        self.check()
        self.wants_update_check = False
        self.lay.addWidget(hbox(label(f"v{__version__}", muted=True),
                                button("Kiểm tra cập nhật", "ghost", slot=self.ask_update), None))
        self.finish("Lưu cài đặt")

    def ask_update(self):
        self.wants_update_check = True
        self.reject()

    def pick_dir(self):
        d = QFileDialog.getExistingDirectory(self, tr("Thư mục dữ liệu"), self.data_dir.text() or str(app_dir()))
        if d:
            self.data_dir.setText(d)

    def result_settings(self) -> Settings:
        s = Settings(openai_api_key=self.openai.text().strip(), gemini_api_key=self.gemini.text().strip(),
                     live=self.live.isChecked(), data_dir=self.data_dir.text().strip(),
                     timeout_s=self.timeout.value(), max_retries=self.retries.value(),
                     language=self.lang.currentData(), theme=self.theme.currentData())
        for name, e in self.models.items():
            setattr(s, name, e.text().strip() or getattr(Settings, name))
        return s

    def check(self):
        s = self.result_settings()
        miss = s.missing_for_live()
        if s.live and miss:
            self.warn.setText(tr("Chạy thật cần đủ hai key (" + ", ".join(miss) + "). Thiếu key thì app vẫn chạy giả lập."))
            self.warn.show()
        else:
            self.warn.hide()


# ------------------------------------------------------------------------------------------------ tables
class _TableDialog(_Base):
    def __init__(self, parent, title: str, headers: list[str], rows: list[list], width: int = 640):
        super().__init__(parent, title, width)
        self.t = QTableWidget(0, len(headers))
        self.t.setHorizontalHeaderLabels(headers)
        self.t.horizontalHeader().setStretchLastSection(True)
        self.t.verticalHeader().setVisible(False)
        for r in rows:
            self._add(r)
        self._add(["" for _ in headers])
        self.t.setMinimumHeight(260)
        self.lay.addWidget(self.t)
        self.lay.addWidget(hbox(button("＋ Dòng", slot=lambda: self._add(["" for _ in headers])),
                                button("− Xoá dòng chọn", slot=self._del), None))

    def _add(self, values):
        r = self.t.rowCount()
        self.t.insertRow(r)
        for c, v in enumerate(values):
            self.t.setItem(r, c, QTableWidgetItem("" if v is None else str(v)))

    def _del(self):
        for r in sorted({i.row() for i in self.t.selectedIndexes()}, reverse=True):
            self.t.removeRow(r)

    def values(self) -> list[list[str]]:
        out = []
        for r in range(self.t.rowCount()):
            row = [(self.t.item(r, c).text().strip() if self.t.item(r, c) else "") for c in range(self.t.columnCount())]
            if row[0]:
                out.append(row)
        return out


class MaterialsDialog(_TableDialog):
    def __init__(self, parent, table: dict):
        super().__init__(parent, "Bảng vật liệu", ["Mã vùng", "Vật liệu"], [[k, v] for k, v in table.items()], 480)
        self.finish()

    def table(self) -> dict:
        return {r[0]: r[1] for r in self.values()}


class RegionsDialog(_TableDialog):
    HEAD = ["Mã", "Tên", "Vật liệu", "Màu", "Hoàn thiện", "Hiển thị", "x0", "y0", "x1", "y1", "Chung"]

    def __init__(self, parent, view_name: str, regions):
        rows = []
        for r in regions:
            box = json.loads(r["box"]) if r["box"] else [None] * 4
            rows.append([r["code"], r["name"], r["material"], r["color"], r["finish"], r["visibility"], *box,
                         "x" if r["shared"] else ""])
        super().__init__(parent, f"Bề mặt · {view_name}", self.HEAD, rows, 900)
        self.lay.insertWidget(1, label("Hiển thị: clear = rõ, partial = một phần, out = ngoài khung. Khung x0..y1 "
                                       "theo tỉ lệ 0..1. Cột Chung: gõ x nếu chi tiết xuất hiện ở nhiều góc.",
                                       muted=True, wrap=True))
        self.err = banner("", "error")
        self.err.hide()
        self.lay.addWidget(self.err)
        self.finish()

    def rows(self) -> list[dict]:
        out = []
        for r in self.values():
            r = r + [""] * (len(self.HEAD) - len(r))
            nums = [float(x) if x else None for x in r[6:10]]
            out.append({"code": r[0], "name": r[1], "material": r[2], "color": r[3], "finish": r[4],
                        "visibility": r[5] or "clear",
                        "box": nums if all(x is not None for x in nums) else None,
                        "shared": r[10].lower() in ("x", "1", "true", "có", "co")})
        return out

    def try_accept(self):
        try:
            rows = self.rows()
        except ValueError:
            self.err.setText(tr("x0, y0, x1, y1 phải là số từ 0 đến 1."))
            self.err.show()
            return
        bad = [r["code"] for r in rows if r["visibility"] not in ("clear", "partial", "out")]
        if bad:
            self.err.setText(tr("Hiển thị phải là clear, partial hoặc out: ") + ", ".join(bad))
            self.err.show()
            return
        self.accept()


# ------------------------------------------------------------------------------------------------ forms
class SketchUpDialog(_Base):
    """Pick which scenes of a SketchUp export become camera views."""

    def __init__(self, parent, manifest: Path | None, primary: str | None, has_views: bool, max_bytes: int):
        super().__init__(parent, "Nhập từ SketchUp")
        self.primary_name, self.max_bytes = primary, max_bytes
        self.export = None
        self.checks: list[QCheckBox] = []
        self.file = button("Chọn manifest.json…", slot=self.pick)
        self.lay.addWidget(self.file)
        scenes = QWidget()
        self.scene_box = QVBoxLayout(scenes)
        self.scene_box.setContentsMargins(0, 0, 0, 0)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setWidget(scenes)
        area.setFixedHeight(180)
        self.lay.addWidget(area)
        form = QFormLayout()
        form.setSpacing(8)
        self.main = QComboBox()
        self.main.setObjectName("ProjectPicker")  # scene names are user data: never translated
        form.addRow("Góc chính ★", self.main)
        self.group = QLineEdit("default")
        self.group.setToolTip("Áp dụng cho góc mới; góc đã có giữ nhóm cũ")
        form.addRow("Nhóm sáng", self.group)
        self.square = QCheckBox("Đệm khung vuông 1024 (khung gốc được khôi phục sau)")
        form.addRow("", self.square)
        self.version = QLineEdit()
        self.version.setPlaceholderText("để trống nếu mô hình không đổi")
        self.version.setVisible(has_views)
        if has_views:
            form.addRow("Phiên bản mới", self.version)
        box = QWidget()
        box.setLayout(form)
        self.lay.addWidget(box)
        self.err = banner("", "error")
        self.err.hide()
        self.lay.addWidget(self.err)
        self.finish("Nhập")
        if manifest:
            self.load(manifest)

    def pick(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("Bản xuất SketchUp"), "", "manifest.json (*.json)")
        if path:
            self.load(Path(path))

    def load(self, manifest: Path):
        for c in self.checks:
            c.setParent(None)
            c.deleteLater()
        self.checks = []
        self.main.clear()
        self.err.hide()
        try:
            self.export = load_export(manifest, max_bytes=self.max_bytes)
        except RenderAIError as exc:
            self.export = None
            self.fail(translate(str(exc)))
            return
        self.file.setText(f"{self.export.model} · {manifest.parent.name}")
        for sc in self.export.scenes:
            c = QCheckBox(sc.name.replace("&", "&&"))
            c.setObjectName("SceneCheck")
            c.setChecked(True)
            self.scene_box.addWidget(c)
            self.checks.append(c)
            self.main.addItem(sc.name, sc.name)
        if self.primary_name and self.main.findData(self.primary_name) < 0:
            self.main.insertItem(0, f"{self.primary_name} ({tr('giữ')})", None)  # not in this export: keep it
        self.main.setCurrentIndex(max(0, self.main.findData(self.primary_name)))

    def fail(self, text: str):
        self.err.setText(tr(text))
        self.err.show()

    def selected(self) -> list:
        return [sc for sc, c in zip(self.export.scenes if self.export else [], self.checks) if c.isChecked()]

    def try_accept(self):
        chosen = self.selected()
        if not chosen:
            self.fail("Chọn ít nhất một scene.")
        elif self.main.currentData() is not None and self.main.currentData() not in [sc.name for sc in chosen]:
            self.fail("Góc chính phải nằm trong các scene được chọn.")
        else:
            self.accept()

    def values(self) -> dict:
        return {"scenes": self.selected(), "primary": self.main.currentData(),
                "group": self.group.text().strip() or "default", "square": self.square.isChecked(),
                "new_version": self.version.text().strip() or None}


class AddViewDialog(_Base):
    def __init__(self, parent, primary_default: bool):
        super().__init__(parent, "Thêm / thay góc camera")
        self.data: bytes | None = None
        form = QFormLayout()
        form.setSpacing(8)
        self.file = button("Chọn ảnh nét SketchUp…", slot=self.pick)
        form.addRow("Ảnh nét", self.file)
        self.name = QLineEdit()
        self.name.setPlaceholderText("front, left, right")
        form.addRow("Tên góc", self.name)
        self.group = QLineEdit("default")
        self.group.setToolTip("Các góc cùng nhóm dùng chung ánh sáng khi hậu kỳ")
        form.addRow("Nhóm sáng", self.group)
        self.primary = QCheckBox("Góc chính ★ (render trước, cắt mẫu cho góc khác)")
        self.primary.setChecked(primary_default)
        form.addRow("", self.primary)
        self.square = QCheckBox("Đệm khung vuông 1024 (khung gốc được khôi phục sau)")
        form.addRow("", self.square)
        box = QWidget()
        box.setLayout(form)
        self.lay.addWidget(box)
        self.err = banner("", "error")
        self.err.hide()
        self.lay.addWidget(self.err)
        self.finish("Thêm")

    def pick(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("Ảnh nét"), "", tr("Ảnh (*.png *.jpg *.jpeg)"))
        if path:
            self.data = Path(path).read_bytes()
            self.file.setText(Path(path).name)
            if not self.name.text():
                self.name.setText(Path(path).stem)

    def try_accept(self):
        if not self.data or not self.name.text().strip():
            self.err.setText(tr("Cần chọn ảnh nét và nhập tên góc."))
            self.err.show()
            return
        self.accept()

    def values(self) -> dict:
        return {"data": self.data, "name": self.name.text().strip(), "group": self.group.text().strip() or "default",
                "primary": self.primary.isChecked(), "square": self.square.isChecked()}


class DirectionDialog(_Base):
    def __init__(self, parent):
        super().__init__(parent, "Thêm hướng thủ công")
        form = QFormLayout()
        self.name = QLineEdit()
        form.addRow("Tên hướng", self.name)
        self.intent = QPlainTextEdit()
        self.intent.setFixedHeight(80)
        form.addRow("Ý tưởng", self.intent)
        self.palette = QLineEdit()
        self.palette.setPlaceholderText("#c0392b, #ffffff")
        form.addRow("Bảng màu", self.palette)
        self.mats = QLineEdit()
        self.mats.setPlaceholderText("quầy: gỗ sồi; khung: thép đỏ")
        form.addRow("Vật liệu", self.mats)
        self.light = QLineEdit()
        form.addRow("Ánh sáng", self.light)
        box = QWidget()
        box.setLayout(form)
        self.lay.addWidget(box)
        self.err = banner("Cần đặt tên cho hướng thiết kế.", "error")
        self.err.hide()
        self.lay.addWidget(self.err)
        self.finish("Thêm hướng")

    def try_accept(self):
        if not self.name.text().strip():
            self.err.show()
            return
        self.accept()

    def data(self) -> dict:
        pal = [x.strip() for x in self.palette.text().split(",") if x.strip()]
        return {"name": self.name.text().strip(), "intent": self.intent.toPlainText().strip(),
                "palette": pal or ["#ccc"],
                "materials": [{"location": x.split(":")[0].strip(), "material": x.split(":")[-1].strip()}
                              for x in self.mats.text().split(";") if x.strip()],
                "surfaces": [], "lighting": self.light.text().strip(), "assumptions": [], "open_questions": []}


__all__ = ["SettingsDialog", "MaterialsDialog", "RegionsDialog", "AddViewDialog", "DirectionDialog"]
