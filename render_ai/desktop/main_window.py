"""Main window: top bar, left step rail, grid canvas, right properties panel, floating bottom action bar."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QFont, QIcon, QPixmap
from PySide6.QtWidgets import (QApplication, QComboBox, QFrame, QHBoxLayout, QInputDialog, QLabel, QMainWindow,
                               QMessageBox, QScrollArea, QVBoxLayout, QWidget)

from .. import i18n, update
from ..errors import ExportBlocked, RenderAIError
from ..finishing import Finish
from ..pipeline import Pipeline
from ..providers import build_providers
from ..store import Store
from ..i18n import tr
from ..ui_text import JOB_KIND, next_step, run_label, translate, with_tab, workflow
from .pages import PAGES, plain
from .settings import Settings
from .style import C
from .translate_ui import retranslate
from .widgets import GridCanvas, Runner, Toast, badges_row, banner, button, hbox, label

CARD_SIZES = [200, 260, 320, 400]
ASSETS = Path(__file__).resolve().parent / "assets"


def build_pipeline(settings: Settings, providers=None) -> Pipeline:
    cfg = settings.to_config()
    return Pipeline(cfg, Store(cfg.db_path, cfg.blob_dir), providers or build_providers(cfg))


class MainWindow(QMainWindow):
    def __init__(self, settings: Settings | None = None, pipeline: Pipeline | None = None, sync: bool = False):
        super().__init__()
        self.settings = settings or Settings.load()
        self.pipe = pipeline or build_pipeline(self.settings)
        self.pipe.recover()
        self.runner = Runner(sync=sync)
        self.runner.busy_changed.connect(self._busy)
        self.update_runner = Runner(sync=sync)  # separate: checking must not lock the window
        self.pid: str | None = None
        self.step = 0
        self.zoom = 1
        self.overlay = False
        self.sel_dirs: set[str] = set()
        self.sel_view: str | None = None
        self.use_crops: dict[str, bool] = {}
        self.joint_ok: set[str] = set()
        self.export_name = "final"
        self.finish = Finish()
        self.setWindowTitle("Render AI")
        self.resize(1440, 900)
        self.setMinimumSize(1100, 700)
        i18n.set_language(self.settings.language)
        self._build()
        self.toaster = Toast(self.centralWidget())
        projects = self.pipe.store.list_projects()
        self.pid = projects[0]["id"] if projects else None
        self.refresh()

    # ------------------------------------------------------------------------------------------- layout
    def _build(self):
        root = QWidget()
        root.setObjectName("Root")
        v = QVBoxLayout(root)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        # top bar
        top = QFrame()
        self.top = top
        top.setObjectName("TopBar")
        top.setFixedHeight(58)
        t = QHBoxLayout(top)
        t.setContentsMargins(20, 0, 16, 0)
        mark = QLabel()
        mark.setPixmap(QPixmap(str(ASSETS / "logo.png")).scaled(30, 30, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        t.addWidget(mark)
        t.addSpacing(6)
        logo = QLabel(f'render<span style="color:{C["accent"]}">.</span>')
        logo.setObjectName("Logo")
        logo.setTextFormat(Qt.RichText)
        t.addWidget(logo)
        t.addStretch(1)
        self.picker = QComboBox()
        self.picker.setObjectName("ProjectPicker")
        self.picker.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self.picker.activated.connect(self._pick_project)
        t.addWidget(self.picker)
        self.meta = label("", name="ProjectMeta")
        t.addWidget(self.meta)
        t.addWidget(button("✎", "ghost", tip="Đổi phiên bản thiết kế ở bước Camera", slot=lambda: self.go(1)))
        t.addStretch(1)
        self.mode = QLabel()
        self.mode.setObjectName("ModePill")
        self.mode.setFixedHeight(26)
        t.addWidget(self.mode, 0, Qt.AlignVCenter)
        t.addSpacing(8)
        t.addWidget(button("＋ Dự án", "primary", slot=self.new_project))
        t.addSpacing(6)
        self.del_btn = button("🗑", "round", tip="Xoá dự án", slot=self.delete_project)
        t.addWidget(self.del_btn)
        t.addSpacing(6)
        t.addWidget(button("⚙", "round", tip="Cài đặt: API key, model", slot=self.open_settings))
        v.addWidget(top)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        # canvas with floating overlays
        self.canvas = GridCanvas()
        cv = QVBoxLayout(self.canvas)
        cv.setContentsMargins(0, 0, 0, 0)
        cv.setSpacing(0)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        cv.addWidget(self.scroll)

        self.rail = QWidget(self.canvas)
        rl = QVBoxLayout(self.rail)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(14)
        self.rail_buttons = []
        for i, P in enumerate(PAGES):
            b = button(P.icon, "rail", tip=P.title, slot=lambda i=i: self.go(i))
            b.setCheckable(True)
            rl.addWidget(b)
            self.rail_buttons.append(b)
        self.rail_label = label("", name="RailLabel")
        self.rail_label.setParent(self.canvas)
        self.rail_label.hide()
        self.canvas.installEventFilter(self)
        if hasattr(self, "rail_timer"):  # rebuild after a language/theme change: drop the timer of the old label
            self.rail_timer.stop()
            self.rail_timer.deleteLater()
        self.rail_timer = QTimer(self)
        self.rail_timer.setSingleShot(True)
        self.rail_timer.timeout.connect(self.rail_label.hide)

        self.top_chips = QWidget(self.canvas)
        tc = QHBoxLayout(self.top_chips)
        tc.setContentsMargins(0, 0, 0, 0)
        tc.setSpacing(8)
        tc.addWidget(button("↶", "round", tip="Bước trước", slot=lambda: self.go(max(0, self.step - 1))))
        tc.addWidget(button("↷", "round", tip="Bước sau", slot=lambda: self.go(min(len(PAGES) - 1, self.step + 1))))
        zoom = QFrame()
        zoom.setObjectName("Chip")
        z = QHBoxLayout(zoom)
        z.setContentsMargins(6, 2, 6, 2)
        z.addWidget(button("−", "ghost", tip="Thu nhỏ ảnh", slot=lambda: self.set_zoom(-1)))
        self.zoom_label = label("100%")
        z.addWidget(self.zoom_label)
        z.addWidget(button("+", "ghost", tip="Phóng to ảnh", slot=lambda: self.set_zoom(+1)))
        tc.addWidget(zoom)

        self.toggle = QFrame(self.canvas)
        self.toggle.setObjectName("Toggle")
        tg = QHBoxLayout(self.toggle)
        tg.setContentsMargins(3, 3, 3, 3)
        tg.setSpacing(0)
        self.t_img = button("Ảnh", slot=lambda: self.set_overlay(False))
        self.t_line = button("Nét", tip="Chồng ảnh nét lên render để kiểm tra camera", slot=lambda: self.set_overlay(True))
        for b in (self.t_img, self.t_line):
            b.setCheckable(True)
            tg.addWidget(b)

        self.bottom = QFrame(self.canvas)
        self.bottom.setObjectName("BottomBar")
        self.bottom_lay = QHBoxLayout(self.bottom)
        self.bottom_lay.setContentsMargins(10, 6, 10, 6)
        self.bottom_lay.setSpacing(6)

        body.addWidget(self.canvas, 1)

        # right panel
        self.panel = QFrame()
        self.panel.setObjectName("Panel")
        self.panel.setFixedWidth(340)
        pv = QVBoxLayout(self.panel)
        pv.setContentsMargins(20, 6, 20, 12)
        pv.setSpacing(4)
        tabs = QWidget()
        tabs.setObjectName("PanelTabs")
        tl = QHBoxLayout(tabs)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(18)
        self.ptab_props = button("Thuộc tính", slot=lambda: self.set_ptab(0))
        self.ptab_steps = button("Tiến độ", slot=lambda: self.set_ptab(1))
        for b in (self.ptab_props, self.ptab_steps):
            b.setCheckable(True)
            tl.addWidget(b)
        tl.addStretch(1)
        pv.addWidget(tabs)
        self.panel_scroll = QScrollArea()
        self.panel_scroll.setObjectName("PanelScroll")
        self.panel_scroll.setWidgetResizable(True)
        pv.addWidget(self.panel_scroll, 1)
        self.ptab = 0
        body.addWidget(self.panel)

        bw = QWidget()
        bw.setLayout(body)
        v.addWidget(bw, 1)
        self.setCentralWidget(root)

    def eventFilter(self, obj, ev):
        if obj is self.canvas and ev.type() == QEvent.Resize:
            self._place()  # overlays are positioned against the canvas's real size
        return super().eventFilter(obj, ev)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._place()

    def _place(self):
        cw, ch = self.canvas.width(), self.canvas.height()
        self.rail.adjustSize()
        self.rail.move(22, max(80, (ch - self.rail.height()) // 2))
        b = self.rail_buttons[self.step]
        self.rail_label.adjustSize()
        self.rail_label.move(22 + 52, self.rail.y() + b.y() + (b.height() - self.rail_label.height()) // 2)
        self.top_chips.adjustSize()
        self.top_chips.move(22, 18)
        self.toggle.adjustSize()
        self.toggle.move(cw - self.toggle.width() - 26, 18)
        self.bottom.layout().activate()
        self.bottom.adjustSize()
        self.bottom.move((cw - self.bottom.width()) // 2, ch - self.bottom.height() - 22)
        for w in (self.rail, self.rail_label, self.top_chips, self.toggle, self.bottom):
            w.raise_()
        if hasattr(self, "toaster"):
            self.toaster.raise_()

    # ------------------------------------------------------------------------------------------- state
    @property
    def card_w(self) -> int:
        return CARD_SIZES[self.zoom]

    def canvas_w(self) -> int:
        return max(300, self.canvas.width() - 110 - 40)

    def cols(self) -> int:
        return max(1, (self.canvas_w() + 14) // (self.card_w + 40))

    def _soon(self):
        """Rebuild after the current signal returns: the widget that emitted it is deleted by the rebuild."""
        if self.runner.sync:
            self.refresh()
        else:
            QTimer.singleShot(0, self.refresh)

    def go(self, i: int):
        self.step = i
        self._soon()
        self.rail_label.show()
        self.rail_timer.start(1600)

    def set_zoom(self, d: int):
        self.zoom = max(0, min(len(CARD_SIZES) - 1, self.zoom + d))
        self._soon()

    def set_overlay(self, on: bool):
        self.overlay = on
        self._soon()

    def set_ptab(self, i: int):
        self.ptab = i
        self._soon()

    def toggle_dir(self, did: str, on: bool):
        (self.sel_dirs.add if on else self.sel_dirs.discard)(did)
        self._soon()

    def toggle_joint(self, code: str, on: bool):
        (self.joint_ok.add if on else self.joint_ok.discard)(code)
        if self.runner.sync:
            self.refresh(keep_panel=True)
        else:
            QTimer.singleShot(0, lambda: self.refresh(keep_panel=True))

    def select_view(self, vid: str):
        self.sel_view = vid
        self._soon()

    def _pick_project(self, idx: int):
        self.pid = self.picker.itemData(idx)
        self.sel_dirs.clear()
        self.joint_ok.clear()
        self.sel_view = None
        self._soon()

    # ------------------------------------------------------------------------------------------- actions
    def run(self, text: str, fn, *args, ok: str | None = None, on_done=None, **kw):
        def done(out):
            if ok:
                self.toast(ok)
            if on_done:
                on_done(out)
            self.refresh()

        def fail(exc):
            if isinstance(exc, ExportBlocked):
                msg = "Không thể xuất:\n" + "\n".join(f"• {plain(with_tab(r))}" for r in exc.reasons)
            elif isinstance(exc, RenderAIError):
                msg = translate(str(exc))
            elif isinstance(exc, (KeyError, ValueError)):
                msg = f"Dữ liệu không hợp lệ: {exc}"
            else:
                msg = f"Lỗi: {exc}"
            self.toast(msg, "error")
            self.refresh()
        if not self.runner.submit(text, fn, args, kw, done, fail):
            self.toast("Đang bận, đợi việc hiện tại xong rồi thử lại.", "error")

    def toast(self, text: str, tone: str = "ok"):
        self.toaster.show_text(text, tone)

    def _busy(self, on: bool, text: str):
        for w in (self.scroll, self.panel, self.bottom, self.rail, self.top, self.top_chips, self.toggle):
            w.setEnabled(not on)
        if on:
            self.toaster.show_text(text + "…", "ok", 600000)
        else:
            self.toaster.hide()

    def new_project(self):
        name, ok = QInputDialog.getText(self, tr("Dự án mới"), tr("Tên dự án (VD: Tiệm bánh mì Q1)"))
        if ok and name.strip():
            def made(pid):
                self.pid = pid
            self.run("Đang tạo", self.pipe.create_project, name.strip(), ok=f"Đã tạo '{name.strip()}'.",
                     on_done=made)

    def confirm(self, text: str) -> bool:
        box = QMessageBox(QMessageBox.Warning, tr("Xoá dự án này?"), tr(text), QMessageBox.NoButton, self)
        yes = box.addButton(tr("Xoá"), QMessageBox.DestructiveRole)
        box.addButton(tr("Huỷ"), QMessageBox.RejectRole)
        box.exec()
        return box.clickedButton() is yes

    def delete_project(self):
        if not self.pid:
            return
        row = self.pipe.store.one("SELECT name FROM projects WHERE id=?", (self.pid,))
        name = row["name"] if row else ""
        if not self.confirm(f"Xoá vĩnh viễn dự án '{name}' cùng toàn bộ ảnh, render và lịch sử xuất? Không thể hoàn tác."):
            return
        gone = self.pid

        def done(_):
            rest = [p["id"] for p in self.pipe.store.list_projects() if p["id"] != gone]
            self.pid = rest[0] if rest else None
            self.sel_dirs.clear()
            self.joint_ok.clear()
            self.sel_view = None
            self.step = 0
        self.run("Đang xoá", self.pipe.delete_project, gone, ok="Đã xoá dự án.", on_done=done)

    def apply_look(self, rebuild: bool):
        """Apply the language and theme from the settings; rebuild the static widgets when they changed."""
        from .style import qss, set_theme
        i18n.set_language(self.settings.language)
        set_theme(self.settings.theme)
        QApplication.instance().setStyleSheet(qss())
        if rebuild:
            self._build()
            self.toaster = Toast(self.centralWidget())

    # ------------------------------------------------------------------------------------------- update
    def check_update(self, silent: bool = True):
        """Look for a newer release in the background; `silent` says nothing unless there is one."""
        def found(release):
            if release:
                self.offer_update(release)
            elif not silent:
                self.toast("Bạn đang dùng bản mới nhất.")

        def failed(exc):
            if not silent:
                self.toast(translate(str(exc)), "error")
        if not self.update_runner.submit("", update.check, (), {}, found, failed) and not silent:
            self.toast("Đang kiểm tra, đợi một chút.", "error")

    def offer_update(self, release):
        installable = sys.platform == "win32" and getattr(sys, "frozen", False)
        box = QMessageBox(QMessageBox.Information, tr("Có bản mới"),
                          tr("Render AI") + f" {release.version}", QMessageBox.NoButton, self)
        if not installable:
            box.setInformativeText(release.url)
        yes = box.addButton(tr("Cập nhật") if installable else tr("Đóng"), QMessageBox.AcceptRole)
        if installable:
            box.addButton(tr("Để sau"), QMessageBox.RejectRole)
        box.exec()
        if installable and box.clickedButton() is yes:
            self.run("Đang tải bản mới", update.download, release, on_done=self.start_installer)

    def start_installer(self, path):
        try:
            os.startfile(path)  # noqa: S606 - Windows only, a file this app just downloaded and verified
        except OSError:
            self.toast("Không chạy được bộ cài.", "error")
            return
        QApplication.instance().quit()

    def open_settings(self):
        from .dialogs import SettingsDialog
        if self.runner.busy:
            self.toast("Đợi việc hiện tại xong rồi mới đổi cài đặt.", "error")
            return
        d = SettingsDialog(self, self.settings)
        accepted = d.exec()
        if d.wants_update_check:
            self.check_update(silent=False)
        if not accepted:
            return
        new = d.result_settings()
        new.save()
        old_dir = self.settings.resolved_data_dir()
        for c in self.pipe.store._all:
            try:
                c.close()
            except Exception:  # noqa: BLE001 - closing best effort
                pass
        look_changed = (new.language, new.theme) != (self.settings.language, self.settings.theme)
        self.settings = new
        if look_changed:
            self.apply_look(rebuild=True)
        self.pipe = build_pipeline(new)
        self.pipe.recover()
        if new.resolved_data_dir() != old_dir:
            projects = self.pipe.store.list_projects()
            self.pid = projects[0]["id"] if projects else None
        self.toast("Đã lưu cài đặt." + ("" if self.pipe.p.live else
                                         " Đang chạy giả lập (chưa bật API thật hoặc thiếu key)."))
        self.refresh()

    # ------------------------------------------------------------------------------------------- render
    def refresh(self, keep_panel: bool = False):
        pipe = self.pipe
        live = pipe.p.live
        self.del_btn.setEnabled(self.pid is not None)
        self.mode.setText("● LIVE" if live else "● OFFLINE")
        self.mode.setProperty("live", "true" if live else "false")
        self.mode.setToolTip("Đang gọi API thật, có tính phí" if live else "Giả lập, không gọi API. Mở ⚙ Cài đặt.")
        self.mode.style().unpolish(self.mode)
        self.mode.style().polish(self.mode)
        projects = pipe.store.list_projects()
        self.picker.blockSignals(True)
        self.picker.clear()
        for p in projects:
            self.picker.addItem(p["name"], p["id"])
        if self.pid:
            self.picker.setCurrentIndex(max(0, self.picker.findData(self.pid)))
        self.picker.blockSignals(False)
        self.zoom_label.setText(f"{int(self.card_w / CARD_SIZES[1] * 100)}%")
        self.t_img.setChecked(not self.overlay)
        self.t_line.setChecked(self.overlay)
        self.toggle.setVisible(self.step == 2 and self.pid is not None)

        if not self.pid:
            self.picker.addItem("Chưa có dự án")
            self.meta.setText("")
            empty = QWidget()
            lay = QVBoxLayout(empty)
            lay.addStretch(1)
            lay.addWidget(label("Tạo dự án đầu tiên", name="SectionTitle"), 0, Qt.AlignCenter)
            lay.addWidget(label("Brief, concept → ảnh nét camera → render → hậu kỳ, duyệt → xuất ZIP", muted=True),
                          0, Qt.AlignCenter)
            lay.addWidget(button("＋ Dự án mới", "primary", slot=self.new_project), 0, Qt.AlignCenter)
            lay.addStretch(2)
            self.scroll.setWidget(empty)
            self.panel_scroll.setWidget(QWidget())
            self._fill_bottom([], "")
            for b in self.rail_buttons:
                b.setEnabled(False)
            retranslate(self)
            self._place()
            return
        for b in self.rail_buttons:
            b.setEnabled(True)

        design = pipe.current_design(self.pid)
        steps = workflow(pipe, self.pid)
        self.meta.setText(f"·  thiết kế {design['code']}  ·  {len(pipe.views(self.pid))} góc")
        for i, (b, s) in enumerate(zip(self.rail_buttons, steps)):
            b.setChecked(i == self.step)
            b.setToolTip(f"{PAGES[i].title} · " + ("xong" if s.state == "done" else s.hint))
        self.rail_label.setText(PAGES[self.step].title + (" ✓" if steps[self.step].state == "done" else ""))

        page = PAGES[self.step](self)
        content = QWidget()
        cl = QVBoxLayout(content)
        cl.setContentsMargins(96, 76, 40, 110)
        cl.setSpacing(14)
        pending = pipe.pending_decisions(self.pid)
        if pending:
            cl.addWidget(banner(f"{len(pending)} tác vụ chưa rõ kết quả. Chạy lại có thể tính phí lần nữa.", "warn"))
            for j in pending:
                cl.addWidget(hbox(badges_row(f":gray-badge[{JOB_KIND.get(j['kind'], j['kind'])}] "
                                             + run_label(j["status"])),
                                  button("Chạy lại", slot=lambda j=j: self.run(
                                      "Đang chạy lại", pipe.resolve_job, j["id"], "rerun", ok="Đã chạy lại.")),
                                  button("Bỏ", slot=lambda j=j: self.run(
                                      "Đang bỏ", pipe.resolve_job, j["id"], "abandon", ok="Đã bỏ tác vụ.")), None))
        cl.addWidget(page.canvas())
        v = self.scroll.verticalScrollBar().value()
        self.scroll.setWidget(content)
        self.scroll.verticalScrollBar().setValue(v)

        if not keep_panel or self.ptab == 1:
            self.ptab_props.setChecked(self.ptab == 0)
            self.ptab_steps.setChecked(self.ptab == 1)
            pw = QWidget()
            pl = QVBoxLayout(pw)
            pl.setContentsMargins(0, 4, 0, 0)
            pl.setSpacing(2)
            if self.ptab == 0:
                for sec in page.panel():
                    pl.addWidget(sec)
            else:
                for i, s in enumerate(steps):
                    icon = {"done": "✓", "current": "●", "todo": "○"}[s.state]
                    row = button(f"{icon}   {PAGES[i].title}", "ghost", slot=lambda i=i: self.go(i))
                    row.setStyleSheet("text-align:left; padding:10px 0; font-weight:600")
                    pl.addWidget(row)
                    if s.state != "done":
                        pl.addWidget(label(s.hint, muted=True, wrap=True))
            pl.addStretch(1)
            pv = self.panel_scroll.verticalScrollBar().value()
            self.panel_scroll.setWidget(pw)
            self.panel_scroll.verticalScrollBar().setValue(pv)

        nxt = next_step(steps)
        hint = getattr(page, "hint", None)
        text = hint() if callable(hint) else ""
        if not text:
            cur = steps[self.step]
            if cur.state != "done":
                text = cur.hint
            elif nxt:
                text = f"Bước này xong. Tiếp: {PAGES[nxt.tab].title}"
            else:
                text = "✓ Đã xuất bộ ảnh"
        self._fill_bottom(page.actions(), text)
        retranslate(self)  # before _place: English text has other widths, the floating bar is sized from it
        self._place()

    def _fill_bottom(self, actions, hint: str):
        while self.bottom_lay.count():
            it = self.bottom_lay.takeAt(0)
            wd = it.widget()
            if wd:
                wd.hide()
                wd.setParent(None)
                wd.deleteLater()
        h = label(hint)
        h.setMaximumWidth(420)
        icon = label("💬")
        self.bottom_lay.addWidget(icon)
        self.bottom_lay.addWidget(h)
        shown = [icon, h]
        for text, slot, enabled, primary, tip in actions:
            sep = QFrame()
            sep.setObjectName("BottomSep")
            sep.setFixedHeight(22)
            btn = button(text, "primary" if primary else "", tip=tip, slot=slot, enabled=enabled)
            self.bottom_lay.addWidget(sep)
            self.bottom_lay.addWidget(btn)
            shown += [sep, btn]
        for wd in shown:  # children of a visible parent are shown lazily; the bar must be sized with them visible
            wd.show()
        self.bottom_lay.activate()
        self.bottom.setVisible(bool(actions) or bool(hint))


def make_app(argv=None):
    from PySide6.QtWidgets import QApplication

    from .style import FONT, qss, set_theme
    app = QApplication.instance() or QApplication(argv or [])
    st = Settings.load()
    i18n.set_language(st.language)
    set_theme(st.theme)
    app.setApplicationName("Render AI")
    app.setWindowIcon(QIcon(str(ASSETS / "logo.png")))
    app.setFont(QFont(FONT, 10))
    app.setStyleSheet(qss())
    return app


__all__ = ["MainWindow", "build_pipeline", "make_app"]
