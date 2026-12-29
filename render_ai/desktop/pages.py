"""The five workflow steps. Each page builds its canvas (centre), its properties panel (right) and its actions
(bottom bar) from the pipeline state; the window rebuilds them after every action."""
from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Callable

from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QFormLayout, QGridLayout, QInputDialog, QLineEdit,
                               QPlainTextEdit, QSpinBox, QVBoxLayout, QWidget)

from ..finishing import SCALES, Finish
from ..i18n import tr
from ..images import lineart_overlay, load_image
from ..sketchup import RBZ_NAME, build_rbz, latest_export
from . import suggestions as sg
from .settings import app_dir
from ..ui_text import ROLE, SOURCE, review_label, run_label, translate, with_tab
from .widgets import (Card, SuggestBox, ImageBox, Section, action_row, badges_row, banner, button, dot_row, grid, hbox, label,
                      pil_bytes, suffix_field)

if TYPE_CHECKING:
    from .main_window import MainWindow

IMG_FILTER = "Ảnh (*.png *.jpg *.jpeg)"
Action = tuple  # (text, slot, enabled, primary, tip)


def split(text: str) -> list[str]:
    return [x.strip() for x in text.split(",") if x.strip()]


def plain(md: str) -> str:
    return md.replace("**", "").replace("→ tab", "→")


class Page:
    title = ""
    icon = ""

    def __init__(self, win: "MainWindow"):
        self.w = win

    # shortcuts
    @property
    def pipe(self):
        return self.w.pipe

    @property
    def pid(self) -> str:
        return self.w.pid

    def img(self, image_id: str | None) -> bytes | None:
        return self.pipe.store.image_bytes(image_id) if image_id else None

    def run(self, text: str, fn: Callable, *args, ok: str | None = None, **kw):
        self.w.run(text, fn, *args, ok=ok, **kw)

    def pick_file(self, title: str) -> tuple[bytes, str] | None:
        path, _ = QFileDialog.getOpenFileName(self.w, tr(title), "", tr(IMG_FILTER))
        return (Path(path).read_bytes(), Path(path).name) if path else None

    def pick_files(self, title: str) -> list[tuple[bytes, str]]:
        paths, _ = QFileDialog.getOpenFileNames(self.w, tr(title), "", tr(IMG_FILTER))
        return [(Path(p).read_bytes(), Path(p).name) for p in paths]

    def badges(self, a) -> QWidget:
        md = run_label(a["run_status"]) + " " + review_label(a["review_status"])
        if a["stale"]:
            md += f" :orange-badge[⚠ {translate(a['stale_reason'] or '')}]"
        return badges_row(md)

    def review_row(self, a, approvable: bool, retry: bool = True) -> QWidget:
        approved = a["review_status"] == "approved" and not a["stale"]
        items = []
        if approved:
            items.append(button("✓ Đã duyệt", enabled=False))
        else:
            items.append(button("Duyệt", "primary", enabled=approvable,
                                slot=lambda: self.run("Đang duyệt", self.pipe.approve, a["id"], ok="Đã duyệt.")))
        items.append(button("Loại", "danger", enabled=a["review_status"] != "rejected",
                            slot=lambda: self.run("Đang loại", self.pipe.reject, a["id"], ok="Đã loại.")))
        if retry and a["run_status"] == "failed":
            items.append(button("Chạy lại", slot=lambda: self.run("Đang chạy lại", self.pipe.retry, a["id"],
                                                                   ok="Đã chạy lại.")))
        if a["stale"] and a["image_id"]:
            items.append(button("Giữ", tip="Bỏ cờ lỗi thời", slot=lambda: self.run(
                "Đang lưu", self.pipe.accept_stale, a["id"], ok="Đã giữ ảnh.")))
        return hbox(*items, None)

    def artifact_card(self, a, title: str, approvable: bool, extra: list[QWidget] = (), image: bytes | None = None
                      ) -> Card:
        c = Card()
        c.add(label(title, name="CardTitle"))
        c.add(ImageBox(image if image is not None else self.img(a["image_id"]), self.w.card_w))
        c.add(self.badges(a))
        if a["error"]:
            c.add(label(translate(a["error"]), wrap=True)).setStyleSheet("color:#d23a4a")
        c.add(self.review_row(a, approvable))
        for x in extra:
            c.add(x)
        c.setFixedWidth(self.w.card_w + 26)
        return c

    def canvas(self) -> QWidget:
        raise NotImplementedError

    def panel(self) -> list[QWidget]:
        return []

    def actions(self) -> list[Action]:
        return []


def column(*widgets) -> QWidget:
    w = QWidget()
    lay = QVBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(14)
    for x in widgets:
        if x is not None:
            lay.addWidget(x)
    lay.addStretch(1)
    return w


# ===================================================================================================== 1 concept
class ConceptPage(Page):
    title, icon = "Concept", "✦"

    def canvas(self):
        pipe, pid = self.pipe, self.pid
        dirs = pipe.directions(pid)
        dname = {d["id"]: json.loads(d["data"])["name"] for d in dirs}
        parts = [label("Hướng thiết kế", name="SectionTitle")]
        if not dirs:
            parts.append(label("Chưa có hướng. Lưu brief rồi bấm 'Đề xuất 3 hướng' ở thanh dưới.", muted=True))
        cards = []
        for d in dirs:
            data = json.loads(d["data"])
            c = Card(selected=d["id"] in self.w.sel_dirs)
            cb = QCheckBox(f"{data['name']} · {SOURCE.get(d['source'], d['source'])}")
            cb.setStyleSheet("font-weight:700")
            cb.setChecked(d["id"] in self.w.sel_dirs)
            cb.toggled.connect(lambda on, i=d["id"]: self.w.toggle_dir(i, on))
            c.add(cb)
            mats = "; ".join(f"{m['location']}: {m['material']}" for m in data["materials"]) or "—"
            c.add(label(f"{data['intent']}\n🎨 {', '.join(data['palette'])}\n💡 {data['lighting']}\n🧱 {mats}",
                        muted=True, wrap=True))
            c.add(hbox(button("Sửa ý tưởng", slot=lambda d=d, data=data: self.edit_intent(d["id"], data)), None))
            c.setFixedWidth(300)
            cards.append(c)
        if cards:
            parts.append(grid(cards, max(1, (self.w.canvas_w() + 14) // 314)))

        concepts = pipe.artifacts(pid, "concept")
        parts.append(label("Concept", name="SectionTitle"))
        if not concepts:
            parts.append(label("Chưa có concept.", muted=True))
        cards = []
        for a in concepts:
            base = dname.get(a["direction_id"], "Concept nhập") if a["direction_id"] else "Concept nhập"
            extra = []
            if a["image_id"]:
                extra.append(hbox(button("✏ Sửa bằng AI", slot=lambda a=a: self.edit_ai(a["id"])), None))
            cards.append(self.artifact_card(a, base + (" (bản sửa)" if a["parent_id"] else ""),
                                            a["run_status"] in ("done", "imported"), extra))
        if cards:
            parts.append(grid(cards, self.w.cols()))
        return column(*parts)

    def edit_intent(self, did, data):
        text, ok = QInputDialog.getMultiLineText(self.w, tr("Sửa ý tưởng"), tr("Ý tưởng"), data["intent"])
        if ok and text != data["intent"]:
            self.run("Đang lưu", self.pipe.update_direction, did, {**data, "intent": text}, ok="Đã lưu ý tưởng.")

    def edit_ai(self, aid):
        text, ok = QInputDialog.getText(self.w, tr("Sửa bằng AI"), tr("Yêu cầu sửa (VD: đổi quầy sang gỗ óc chó)"))
        if ok and text.strip():
            self.run("Đang sửa", self.pipe.edit_concept, aid, text.strip(), ok="Đã tạo bản sửa.")

    def panel(self):
        s = self.pipe.store
        cur = s.current_version(self.pid, "brief")
        b = cur[1] if cur else {}
        brief = Section("Brief" + (f" · v{cur[0]}" if cur else " · chưa lưu"), expanded=cur is None)
        form = QFormLayout()
        form.setSpacing(6)
        fields = {}
        for key, lab, ph in [("building_type", "Công trình", "tiệm bánh mì"), ("space", "Không gian", "mặt tiền"),
                             ("style", "Phong cách", "ấm, công nghiệp nhẹ"), ("lighting", "Ánh sáng", "nắng chiều"),
                             ("budget", "Ngân sách", "không bắt buộc")]:
            e = SuggestBox(b.get(key, ""), sg.items(key), sg.mode(key), ph)
            form.addRow(lab, e)
            fields[key] = e
        brand = SuggestBox(", ".join(b.get("brand_colors", [])), sg.items("brand_colors"), "append", "#c0392b, #f5f5f5")
        form.addRow("Màu", brand)
        mats = SuggestBox(", ".join(b.get("materials", [])), sg.items("materials"), "append", "gỗ sồi, thép đỏ")
        form.addRow("Vật liệu", mats)
        keep = QPlainTextEdit("\n".join(b.get("must_keep", [])))
        keep.setPlaceholderText("Giữ nguyên, mỗi dòng một ý")
        keep.setFixedHeight(70)
        keep_pick = QComboBox()
        keep_pick.addItem("＋ Thêm gợi ý…")
        keep_pick.addItems(sg.must_keep())
        keep_pick.activated.connect(lambda i: (keep.setPlainText(sg.apply_line(keep.toPlainText(), sg.must_keep()[i - 1]))
                                               if i > 0 else None) or keep_pick.setCurrentIndex(0))
        keep_box = QWidget()
        kl = QVBoxLayout(keep_box)
        kl.setContentsMargins(0, 0, 0, 0)
        kl.setSpacing(4)
        kl.addWidget(keep)
        kl.addWidget(keep_pick)
        form.addRow("Giữ", keep_box)
        box = QWidget()
        box.setLayout(form)
        brief.add(box)

        def save_brief():
            data = {k: e.text().strip() for k, e in fields.items()}
            data.update(brand_colors=split(brand.text()), materials=split(mats.text()),
                        must_keep=[x.strip() for x in keep.toPlainText().splitlines() if x.strip()])
            self.run("Đang lưu", self.pipe.save_brief, self.pid, data, ok="Đã lưu brief.")
        brief.add(hbox(None, button("Lưu brief", "primary", slot=save_brief)))

        mcur = s.current_version(self.pid, "material")
        mat = Section("Bảng vật liệu" + (f" · v{mcur[0]}" if mcur else " · chưa lưu"))
        for zone, m in (mcur[1] if mcur else {}).items():
            mat.add(dot_row("#d9d4c7", zone, m))
        mat.add(action_row("Sửa bảng vật liệu", self.edit_materials,
                           tip="Cần trước khi duyệt concept; đổi bảng làm concept đã duyệt lỗi thời"))

        refs = self.pipe.references(self.pid)
        rs = Section(f"Tham chiếu ({len(refs)})", expanded=bool(refs))
        if refs:
            thumbs = []
            for r in refs:
                t = ImageBox(self.img(r["id"]), 84)
                t.setToolTip(ROLE.get(r["role"], r["role"]))
                thumbs.append(column(t, button("✕", "ghost", tip="Bỏ ảnh tham chiếu", slot=lambda i=r["id"]: self.run(
                    "Đang lưu", self.pipe.remove_reference, i, ok="Đã bỏ ảnh tham chiếu."))))
            rs.add(grid(thumbs, 3))
        role = QComboBox()
        for k, v in ROLE.items():
            role.addItem(v, k)
        rs.add(role)
        rs.add(action_row("Thêm ảnh tham chiếu", lambda: self.add_refs(role.currentData())))

        other = Section("Khác")
        other.add(action_row("Thêm hướng thủ công", self.manual_direction))
        other.add(action_row("Nhập ảnh concept", self.import_concept))
        if cur:
            other.add(label("Ràng buộc: " + "; ".join(self.pipe.constraints(self.pid)), muted=True, wrap=True))
        return [brief, mat, rs, other]

    def edit_materials(self):
        from .dialogs import MaterialsDialog
        mcur = self.pipe.store.current_version(self.pid, "material")
        d = MaterialsDialog(self.w, mcur[1] if mcur else {})
        if d.exec():
            self.run("Đang lưu", self.pipe.set_materials, self.pid, d.table(), ok="Đã lưu bảng vật liệu.")

    def add_refs(self, role):
        files = self.pick_files("Ảnh tham chiếu")
        if files:
            def add_all():
                with self.pipe.store.tx():  # over the limit: none is added
                    return sum(bool(self.pipe.add_reference(self.pid, data, role, name)) for data, name in files)
            self.run("Đang thêm ảnh", add_all, ok=f"Đã thêm {len(files)} ảnh.")

    def manual_direction(self):
        from .dialogs import DirectionDialog
        d = DirectionDialog(self.w)
        if d.exec():
            self.run("Đang thêm", self.pipe.add_manual_direction, self.pid, d.data(), ok="Đã thêm hướng.")

    def import_concept(self):
        f = self.pick_file("Ảnh concept")
        if f:
            self.run("Đang nhập", self.pipe.import_concept, self.pid, f[0], f[1], ok="Đã nhập concept.")

    def actions(self):
        cur = self.pipe.store.current_version(self.pid, "brief")
        picked = [d for d in self.w.sel_dirs if d in {x["id"] for x in self.pipe.directions(self.pid)}]
        n = self.pipe.generation_count(picked) if picked else 0
        gen_tip = "Chọn 1–3 hướng ở trên" if not picked else ("Tối đa 3 hướng" if len(picked) > 3 else "")
        return [("✨  Đề xuất 3 hướng", lambda: self.run("Đang hỏi mô hình văn bản", self.pipe.propose_directions,
                                                         self.pid, ok="Đã có hướng thiết kế mới."),
                 bool(cur), False, "" if cur else "Lưu brief trước"),
                (f"🎨  Tạo concept ({n} ảnh)" if picked else "🎨  Tạo concept",
                 lambda: self.run(f"Đang tạo {n} ảnh concept", self.pipe.generate_concepts, self.pid, picked,
                                  ok="Đã tạo concept."),
                 0 < len(picked) <= 3, True, gen_tip)]


# ===================================================================================================== 2 camera
class CameraPage(Page):
    title, icon = "Camera", "◎"

    def canvas(self):
        views = self.pipe.views(self.pid)
        parts = [label("Góc camera", name="SectionTitle")]
        if not views:
            parts.append(banner("Chưa có góc camera. Bấm '＋ Thêm góc' ở thanh dưới "
                                "(xem docs/huong-dan-xuat-sketchup.md).", "info"))
        if self.w.sel_view not in {v["id"] for v in views}:
            self.w.sel_view = views[0]["id"] if views else None
        cards = []
        for v in views:
            c = Card(selected=v["id"] == self.w.sel_view)
            c.add(hbox(label(v["name"] + (" ★" if v["is_primary"] else ""), name="CardTitle"), None,
                       label(f"sáng: {v['light_group']}", muted=True)))
            c.add(ImageBox(self.img(v["lineart_image_id"]), self.w.card_w, "Chưa có ảnh nét"))
            md = "" if v["requested"] else ":gray-badge[không xuất]"
            if v["stale"]:
                md += f" :orange-badge[⚠ {translate(v['stale_reason'] or '')}]"
            n = len(self.pipe.regions(v["id"]))
            md += f" :blue-badge[{n} bề mặt]"
            c.add(badges_row(md))
            c.add(hbox(button("Chọn" if v["id"] != self.w.sel_view else "Đang chọn",
                              enabled=v["id"] != self.w.sel_view, slot=lambda v=v: self.w.select_view(v["id"])),
                       None))
            c.setFixedWidth(self.w.card_w + 26)
            cards.append(c)
        if cards:
            parts.append(grid(cards, self.w.cols()))
        return column(*parts)

    def panel(self):
        out = []
        design = self.pipe.current_design(self.pid)
        ver = Section(f"Phiên bản thiết kế · {design['code']}", expanded=False)
        ver.add(label("Khi mô hình SketchUp đổi. Mọi góc phải nhập lại ảnh nét.", muted=True, wrap=True))
        ver.add(action_row("Tạo phiên bản mới", self.new_version))
        views = {v["id"]: v for v in self.pipe.views(self.pid)}
        su = Section("SketchUp", expanded=not views)
        su.add(action_row("Lưu plugin (.rbz)", self.save_plugin,
                          tip="Cài trong SketchUp: Extensions > Extension Manager > Install Extension"))
        v = views.get(self.w.sel_view)
        if v is None:
            return [su, ver]
        info = Section(f"Góc: {v['name']}")
        info.add(dot_row("#5b4cdb" if v["is_primary"] else "#d9d4c7", "Góc chính" if v["is_primary"] else "Góc phụ",
                         f"nhóm sáng {v['light_group']}"))
        req = QCheckBox("Xuất góc này")
        req.setChecked(bool(v["requested"]))
        req.toggled.connect(lambda on: self.run("Đang lưu", self.pipe.set_requested, v["id"], on))
        info.add(req)
        grp = QLineEdit(v["light_group"])
        info.add(hbox(label("Nhóm sáng"), grp, button("Lưu", slot=lambda: self.run(
            "Đang lưu", self.pipe.set_light_group, v["id"], grp.text().strip() or "default", ok="Đã đổi nhóm sáng."))))
        info.add(action_row("Thay ảnh nét", lambda: self.replace(v["id"])))
        out.append(info)

        regs = Section("Bề mặt")
        rows = self.pipe.regions(v["id"])
        for r in rows[:8]:
            regs.add(dot_row(r["color"] or "#d9d4c7", f"{r['code']} · {r['name'] or ''}".strip(" ·"),
                             (r["material"] or "—") + (" · chung" if r["shared"] else "")))
        if len(rows) > 8:
            regs.add(label(f"… và {len(rows) - 8} bề mặt khác", muted=True))
        regs.add(action_row("Sửa bảng bề mặt", lambda: self.edit_regions(v)))
        out.append(regs)
        out.append(su)
        out.append(ver)
        return out

    def new_version(self):
        code, ok = QInputDialog.getText(self.w, tr("Phiên bản thiết kế mới"), tr("Mã phiên bản (VD: v2)"))
        if ok and code.strip():
            self.run("Đang tạo", self.pipe.new_design_version, self.pid, code.strip(),
                     ok=f"Đã tạo phiên bản {code.strip()}.")

    def replace(self, vid):
        f = self.pick_file("Ảnh nét mới")
        if f:
            self.run("Đang thay", self.pipe.replace_lineart, vid, f[0], ok="Đã thay ảnh nét.")

    def edit_regions(self, v):
        from .dialogs import RegionsDialog
        d = RegionsDialog(self.w, v["name"], self.pipe.regions(v["id"]))
        if d.exec():
            self.run("Đang lưu", self.pipe.set_regions, v["id"], d.rows(), ok="Đã lưu bề mặt.")

    def add_view(self):
        from .dialogs import AddViewDialog
        views = self.pipe.views(self.pid)
        d = AddViewDialog(self.w, primary_default=not any(v["is_primary"] for v in views))
        if d.exec():
            f = d.values()
            self.run("Đang nhập", self.pipe.add_view, self.pid, f["name"], f["data"], primary=f["primary"],
                     light_group=f["group"], canvas=(1024, 1024) if f["square"] else None,
                     ok=f"Đã thêm góc '{f['name']}'.")

    def save_plugin(self):
        path, _ = QFileDialog.getSaveFileName(self.w, tr("Lưu plugin SketchUp"), RBZ_NAME, "SketchUp (*.rbz)")
        if path:
            self.run("Đang lưu", build_rbz, Path(path), ok="Đã lưu plugin. Cài bằng Extension Manager của SketchUp.")

    def import_sketchup(self):
        from .dialogs import SketchUpDialog
        views = self.pipe.views(self.pid)
        d = SketchUpDialog(self.w, latest_export(app_dir() / "inbox"),
                           next((v["name"] for v in views if v["is_primary"]), None), bool(views),
                           self.pipe.cfg.max_image_bytes)
        if not d.exec():
            return
        f = d.values()

        def done(res):
            text = (f"Đã nhập: {len(res['added'])} góc mới, {len(res['updated'])} thay ảnh, "
                    f"{len(res['unchanged'])} không đổi.")
            if res["missing"]:
                text += " Không có trong bản xuất: " + ", ".join(res["missing"])
            self.w.toast(text)
        self.w.run("Đang nhập", self.pipe.import_scenes, self.pid, f["scenes"], primary=f["primary"],
                   light_group=f["group"], canvas=(1024, 1024) if f["square"] else None,
                   new_version=f["new_version"], on_done=done)

    def actions(self):
        return [("⇩  Nhập từ SketchUp", self.import_sketchup, True, not self.pipe.views(self.pid),
                 "Nhập mọi scene đã xuất bằng plugin"),
                ("＋  Thêm góc", self.add_view, True, False, "Nhập ảnh nét SketchUp")]


# ===================================================================================================== 3 render
class RenderPage(Page):
    title, icon = "Render", "▣"

    def canvas(self):
        pipe, pid = self.pipe, self.pid
        concept = pipe.approved_concept(pid)
        views = pipe.views(pid)
        parts = []
        if concept is None:
            parts.append(banner("Duyệt một concept (bước Concept) trước khi render.", "warn"))
        elif concept["stale"]:
            parts.append(banner(f"Concept lỗi thời: {translate(concept['stale_reason'] or '')}. Duyệt lại ở "
                                "bước Concept.", "error"))
        if not views:
            parts.append(banner("Chưa có góc camera. Thêm ở bước Camera.", "info"))
        cols = []
        for v in views:
            col = QWidget()
            lay = QVBoxLayout(col)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(10)
            lay.addWidget(hbox(label(v["name"] + (" ★" if v["is_primary"] else ""), name="SectionTitle"), None,
                               button("Render góc này", enabled=concept is not None and bool(v["lineart_image_id"]),
                                      slot=lambda v=v: self.render_one(v))))
            if v["stale"]:
                lay.addWidget(badges_row(f":orange-badge[⚠ {translate(v['stale_reason'] or '')}]"))
            arts = list(reversed(pipe.artifacts(pid, "render", v["id"])))
            if not arts:
                lay.addWidget(label("Chưa có render.", muted=True))
            for a in arts:
                image = None
                if a["image_id"] and self.w.overlay:
                    base = load_image(pipe.store.image_bytes(a["image_id"]), max_bytes=10**9, max_side=10**5)
                    image = pil_bytes(lineart_overlay(base, pipe.lineart(v["id"]), 0.5))
                extra = []
                if a["run_status"] == "done" and not a["stale"]:
                    extra.append(hbox(button("✏ Sửa bằng lời", slot=lambda v=v, a=a: self.edit_words(v, a["id"])),
                                      None))
                if v["is_primary"] and a["review_status"] == "approved" and not a["stale"]:
                    extra.append(hbox(button("✂ Cắt mẫu vật liệu", slot=lambda a=a: self.run(
                        "Đang cắt", pipe.crop_samples, a["id"], ok="Đã cắt mẫu vật liệu.")), None))
                lay.addWidget(self.artifact_card(a, "Render", a["run_status"] == "done", extra, image))
            lay.addStretch(1)
            col.setFixedWidth(self.w.card_w + 26)
            cols.append(col)
        if cols:
            parts.append(hbox(*cols, None, spacing=14))
        return column(*parts)

    def edit_words(self, v, aid):
        text, ok = QInputDialog.getText(self.w, tr("Sửa bằng lời"), tr("Yêu cầu sửa (VD: bỏ chậu cây)"))
        if not ok or not text.strip():
            return
        region = None
        boxed = [r for r in self.pipe.regions(v["id"]) if r["box"]]
        if boxed:
            whole = tr("Cả ảnh")
            names = [whole] + [f"{r['code']} {r['name']}".strip() for r in boxed]
            pick, ok = QInputDialog.getItem(self.w, tr("Sửa bằng lời"), tr("Vùng sửa"), names, 0, False)
            if not ok:
                return
            region = None if pick == whole else boxed[names.index(pick) - 1]["code"]
        self.run("Đang sửa", self.pipe.edit_render, aid, text.strip(), region=region, ok="Đã tạo bản sửa.")

    def render_one(self, v):
        use = self.w.use_crops.get(v["id"], True) and not v["is_primary"]
        ok = f"Đã render '{v['name']}'."
        if use and self.pipe.sync_source(v["id"]) is None:
            ok += " Chưa duyệt góc chính nên góc này chưa đồng bộ."
        self.run("Đang render " + v["name"], self.pipe.render_view, v["id"], use_crops=use, ok=ok)

    def render_all(self, plan, names):
        pipe = self.pipe
        use_crops = dict(self.w.use_crops)

        def work():
            good, errors = 0, []
            for vid in plan:
                try:
                    aid = pipe.render_view(vid, use_crops=use_crops.get(vid, True))
                    good += pipe.artifact(aid)["run_status"] == "done"
                except Exception as exc:  # noqa: BLE001 - shown after the batch
                    errors.append(f"{names[vid]}: {translate(str(exc))}")
            return good, errors

        def done(res):
            good, errors = res
            if errors or good < len(plan):
                self.w.toast(f"Đã render {good}/{len(plan)} góc. " + " ".join(errors) +
                             " Bấm 'Chạy lại' ở thẻ lỗi.", "error")
            else:
                self.w.toast(f"Đã render {good}/{len(plan)} góc.")
        self.w.run("Đang render", work, on_done=done)

    def panel(self):
        pipe, pid = self.pipe, self.pid
        out = []
        concept = pipe.approved_concept(pid)
        cs = Section("Concept đã duyệt")
        cs.add(ImageBox(self.img(concept["image_id"]) if concept else None, 300, "Chưa duyệt concept"))
        out.append(cs)
        views = pipe.views(pid)
        if views:
            us = Section("Đồng bộ theo góc chính")
            for v in views:
                cb = QCheckBox(v["name"] + (" ★ (góc chính, không dùng)" if v["is_primary"] else ""))
                cb.setEnabled(not v["is_primary"])
                cb.setChecked(self.w.use_crops.get(v["id"], True) and not v["is_primary"])
                cb.toggled.connect(lambda on, i=v["id"]: self.w.use_crops.__setitem__(i, on))
                us.add(cb)
            out.append(us)
        crops = pipe.crops(pid)
        codes = sorted({r["code"] for v in views for r in pipe.regions(v["id"])})
        ms = Section(f"Mẫu vật liệu ({len(crops)})", expanded=bool(crops))
        if crops:
            thumbs = []
            for c in crops[:9]:
                t = ImageBox(self.img(c["image_id"]), 84)
                t.setToolTip(c["region_code"])
                thumbs.append(t)
            ms.add(grid(thumbs, 3))
        code = QComboBox()
        for c_ in codes:
            code.addItem(c_, c_)  # data = the real region code; the visible text may be translated
        if codes:
            ms.add(code)
        ms.add(action_row("Thêm mẫu rời (vùng bị che)", lambda: self.loose(code.currentData()), enabled=bool(codes),
                          tip="" if codes else "Khai báo bề mặt ở bước Camera trước"))
        out.append(ms)
        return out

    def loose(self, code):
        f = self.pick_file("Mẫu vật liệu rời")
        if f:
            self.run("Đang thêm", self.pipe.add_loose_sample, self.pid, code, f[0], ok="Đã thêm mẫu.")

    def hint(self) -> str:
        plan, why = self.pipe.render_plan(self.pid)
        return {"primary_waiting": "Góc chính đang chờ duyệt: duyệt, cắt mẫu rồi render tiếp.",
                "primary_first": "Render góc chính trước, duyệt, cắt mẫu rồi bấm lại.",
                "no_crops": "Chưa cắt mẫu từ góc chính."}.get(why, "" if plan else "Mọi góc đã có render đã duyệt.")

    def actions(self):
        concept = self.pipe.approved_concept(self.pid)
        plan, _ = self.pipe.render_plan(self.pid)
        names = {v["id"]: v["name"] for v in self.pipe.views(self.pid)}
        text = f"▶  Render tất cả ({', '.join(names[x] for x in plan)})" if plan else "▶  Render tất cả"
        return [(text, lambda: self.render_all(plan, names),
                 bool(plan) and concept is not None and not concept["stale"], True, self.hint())]


# ===================================================================================================== 4 post
class PostPage(Page):
    title, icon = "Hậu kỳ & duyệt", "☀"

    def canvas(self):
        pipe, pid = self.pipe, self.pid
        views = pipe.views(pid)
        parts = []
        if not views:
            parts.append(banner("Chưa có góc camera. Thêm ở bước Camera.", "info"))
        cols = []
        for v in views:
            col = QWidget()
            lay = QVBoxLayout(col)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(10)
            fr = pipe.final_render(v["id"])
            lay.addWidget(hbox(label(v["name"], name="SectionTitle"), None,
                               label(f"sáng: {v['light_group']}", muted=True)))
            if not fr:
                lay.addWidget(label("Chưa có render đã duyệt.", muted=True))
            arts = list(reversed(pipe.artifacts(pid, "post", v["id"])))
            for a in arts:
                lay.addWidget(self.artifact_card(a, "Hậu kỳ", a["run_status"] == "done"))
            if fr and not arts:
                c = Card()
                c.add(label("Render gốc", name="CardTitle"))
                c.add(ImageBox(self.img(fr["image_id"]), self.w.card_w))
                c.setFixedWidth(self.w.card_w + 26)
                lay.addWidget(c)
            if fr:
                fb = QCheckBox("Dự phòng: xuất render nếu hậu kỳ lỗi")
                fb.setChecked(bool(v["use_render_fallback"]))
                fb.toggled.connect(lambda on, i=v["id"]: self.run("Đang lưu", pipe.set_render_fallback, i, on))
                lay.addWidget(fb)
            lay.addStretch(1)
            col.setFixedWidth(self.w.card_w + 26)
            cols.append(col)
        if cols:
            parts.append(hbox(*cols, None, spacing=14))
        return column(*parts)

    def panel(self):
        pipe, pid = self.pipe, self.pid
        views = pipe.views(pid)
        out = []
        for g in sorted({v["light_group"] for v in views}):
            lc = pipe.store.current_version(pid, f"light:{g}")
            cfg = dict(lc[1]) if lc else {"time": "17:00", "warmth": "warm", "direction": ""}
            sec = Section(f"Ánh sáng · {g}" + (f" · v{lc[0]}" if lc else " · chưa lưu"))
            g_lay = QGridLayout()
            g_lay.setSpacing(8)
            edits = {}
            for i, (k, suffix, ph) in enumerate([("time", "Giờ", "17:00"), ("warmth", "Tông", "warm"),
                                                 ("direction", "Hướng", "from left"), ("weather", "Trời", "nắng")]):
                cell, e = suffix_field(str(cfg.get(k, "")), suffix, ph)
                g_lay.addWidget(cell, i // 2, i % 2)
                edits[k] = e
            box = QWidget()
            box.setLayout(g_lay)
            sec.add(box)
            ready = [v for v in views if v["light_group"] == g and v["requested"] and pipe.final_render(v["id"])]

            def save(g=g, cfg=cfg, edits=edits):
                new = {**cfg, **{k: e.text().strip() for k, e in edits.items() if e.text().strip()}}
                for k, e in edits.items():
                    if not e.text().strip():
                        new.pop(k, None)
                self.run("Đang lưu", pipe.set_light, pid, g, new, ok=f"Đã lưu ánh sáng '{g}'.")
            sec.add(hbox(button("Lưu", slot=save), None,
                         button(f"Hậu kỳ {len(ready)} ảnh" if ready else "Hậu kỳ", "primary",
                                enabled=lc is not None and bool(ready),
                                tip="Lưu ánh sáng trước" if lc is None else ("" if ready else "Chưa có render duyệt"),
                                slot=lambda g=g: self.run("Đang hậu kỳ", pipe.postprocess_group, pid, g,
                                                          ok="Đã hậu kỳ."))))
            out.append(sec)

        shared = pipe.shared_detail_codes(pid)
        js = Section("Duyệt chung")
        if shared:
            js.add(label("Xác nhận chi tiết dùng chung đồng nhất giữa các góc:", muted=True, wrap=True))
        else:
            js.add(label("Không có chi tiết dùng chung (đánh dấu 'chung' ở bước Camera). Vẫn cần duyệt cả bộ.",
                         muted=True, wrap=True))
        boxes = []
        for c in shared:
            cb = QCheckBox(f"{c} đồng nhất")
            cb.setChecked(c in self.w.joint_ok)
            cb.toggled.connect(lambda on, c=c: self.w.toggle_joint(c, on))
            js.add(cb)
            boxes.append(cb)
        out.append(js)
        return out

    def actions(self):
        shared = self.pipe.shared_detail_codes(self.pid)
        ok = [c for c in shared if c in self.w.joint_ok]
        left = len(shared) - len(ok)
        return [("✓  Duyệt cả bộ", lambda: self.run("Đang lưu", self.pipe.approve_joint, self.pid, ok,
                                                   ok="Đã duyệt cả bộ."),
                 left == 0, True, f"Còn {left} chi tiết chưa xác nhận" if left else "")]


# ===================================================================================================== 5 export
class ExportPage(Page):
    title, icon = "Xuất", "⇪"

    def canvas(self):
        pipe, pid = self.pipe, self.pid
        blockers = pipe.export_blockers(pid)
        parts = []
        if blockers:
            parts.append(banner("Chưa thể xuất:\n" + "\n".join(f"• {plain(with_tab(r))}" for r in blockers),
                                "error"))
        else:
            parts.append(banner("Bộ ảnh đã đầy đủ và đã duyệt.", "ok"))
        parts.append(label("Lịch sử xuất", name="SectionTitle"))
        exports = pipe.exports(pid)
        if not exports:
            parts.append(label("Chưa có lần xuất nào.", muted=True))
        for e in exports:
            m = json.loads(e["manifest"])
            c = Card()
            c.add(hbox(label(e["name"], name="CardTitle"),
                       label(f"{e['created_at'][:16].replace('T', ' ')} · {m['design_version']['code']} · "
                             f"{len(m['views'])} góc · {len(m['approved_image_ids'])} ảnh", muted=True), None,
                       button("⬇  Lưu ZIP", "primary", slot=lambda e=e: self.save_zip(e)),
                       button("Tạo lại", tip="Dựng lại ZIP từ đúng các ảnh lần xuất này",
                              slot=lambda e=e: self.run("Đang dựng lại", pipe.reexport, e["id"],
                                                        ok="Đã dựng lại bộ xuất."))))
            c.setMaximumWidth(900)
            parts.append(c)
        return column(*parts)

    def save_zip(self, e):
        path, _ = QFileDialog.getSaveFileName(self.w, tr("Lưu ZIP"), f"{e['name']}_{e['id']}.zip", "ZIP (*.zip)")
        if path:
            Path(path).write_bytes(self.pipe.export_zip(e["id"]))
            self.w.toast(f"Đã lưu {Path(path).name}.")

    def panel(self):
        sec = Section("Bộ ảnh")
        self.name = QLineEdit(self.w.export_name)
        self.name.setPlaceholderText("Tên bộ ảnh")
        self.name.textChanged.connect(lambda t: setattr(self.w, "export_name", t))
        sec.add(hbox(label("Tên"), self.name))
        fin = Section("Hoàn thiện ảnh", expanded=not self.w.finish.is_noop)
        form = QFormLayout()
        form.setSpacing(6)
        scale = QComboBox()
        for k in SCALES:
            scale.addItem(f"×{k}", k)
        scale.setCurrentIndex(max(0, scale.findData(self.w.finish.scale)))
        scale.currentIndexChanged.connect(lambda _: self.set_finish(scale=scale.currentData()))
        form.addRow("Phóng to", scale)
        for key, lab, low, high in [("brightness", "Độ sáng", -50, 50), ("contrast", "Tương phản", -50, 50),
                                    ("saturation", "Bão hoà", -50, 50), ("sharpen", "Làm nét", 0, 100)]:
            box = QSpinBox()
            box.setRange(low, high)
            box.setSingleStep(5)
            box.setSuffix(" %")
            box.setValue(getattr(self.w.finish, key))
            box.valueChanged.connect(lambda v, k=key: self.set_finish(**{k: v}))
            form.addRow(lab, box)
        holder = QWidget()
        holder.setLayout(form)
        fin.add(holder)
        fin.add(label("Áp dụng khi xuất ZIP, ngay trên máy. Phóng to không thêm chi tiết mới.", muted=True, wrap=True))
        return [sec, fin]

    def set_finish(self, **change):
        self.w.finish = replace(self.w.finish, **change)

    def actions(self):
        blockers = self.pipe.export_blockers(self.pid)
        return [("📦  Xuất ZIP", lambda: self.run("Đang xuất", self.pipe.export, self.pid,
                                                 (self.w.export_name or "final").strip(),
                                                 finish=self.w.finish,
                                                 ok="Đã xuất. Lưu ZIP ở Lịch sử."),
                 not blockers, True, "Còn mục chặn xuất" if blockers else "")]


PAGES = [ConceptPage, CameraPage, RenderPage, PostPage, ExportPage]
