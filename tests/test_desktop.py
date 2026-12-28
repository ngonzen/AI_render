"""Desktop (PySide6) UI smoke tests, run headless with the offscreen Qt platform and stub providers."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from render_ai.desktop.settings import Settings, mask  # noqa: E402


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("RENDER_AI_HOME", str(tmp_path / "home"))
    monkeypatch.chdir(tmp_path)
    for k in ("OPENAI_API_KEY", "GEMINI_API_KEY", "RENDER_AI_LIVE"):
        monkeypatch.delenv(k, raising=False)
    return tmp_path / "home"


def test_settings_roundtrip_and_config(home):
    s = Settings.load()
    assert not s.live and s.openai_api_key == ""
    s.openai_api_key, s.gemini_api_key, s.live, s.timeout_s = "sk-test-1234567890", "AIza-xyz-987654", True, 60
    s.render_model = "my-render"
    path = s.save()
    assert path.parent == home and path.is_file()
    t = Settings.load()
    assert (t.openai_api_key, t.gemini_api_key, t.live, t.timeout_s, t.render_model) == (
        "sk-test-1234567890", "AIza-xyz-987654", True, 60, "my-render")
    cfg = t.to_config()
    assert cfg.live_ready and cfg.render_model == "my-render" and cfg.data_dir == home / "data"
    assert t.missing_for_live() == []
    t.gemini_api_key = ""
    assert t.missing_for_live() == ["thiếu Gemini key"] and not t.to_config().live_ready
    assert mask("sk-test-1234567890") == "sk-…7890"


def test_first_run_takes_keys_from_dotenv(home):
    (home.parent / ".env").write_text("OPENAI_API_KEY=sk-from-env\nRENDER_AI_LIVE=1\n", encoding="utf-8")
    s = Settings.load()
    assert s.openai_api_key == "sk-from-env" and s.live
    s.save()
    (home.parent / ".env").write_text("OPENAI_API_KEY=other\n", encoding="utf-8")
    assert Settings.load().openai_api_key == "sk-from-env"  # saved settings win afterwards


@pytest.fixture
def app():
    from render_ai.desktop.main_window import make_app
    return make_app([])


def _window(cfg, log, sleeps, home, build=True):
    from render_ai.desktop.main_window import MainWindow
    from tests.conftest import make_pipe
    from tests.helpers import build_project
    pipe = make_pipe(cfg, log, sleeps)
    ids = build_project(pipe) if build else None
    w = MainWindow(Settings(), pipe, sync=True)
    w.resize(1440, 900)
    return w, pipe, ids


def test_window_renders_every_step(app, cfg, log, sleeps, home):
    w, pipe, ids = _window(cfg, log, sleeps, home)
    assert w.pid == ids["pid"] and w.mode.text() == "● OFFLINE"
    for i in range(5):
        w.go(i)
        assert w.rail_buttons[i].isChecked()
        assert w.bottom.isVisibleTo(w)
    w.set_ptab(1)
    w.set_zoom(+1)
    w.go(2)
    w.set_overlay(True)
    assert w.toggle.isVisibleTo(w)


def test_actions_run_and_errors_are_translated(app, cfg, log, sleeps, home):
    w, pipe, ids = _window(cfg, log, sleeps, home)
    pid = ids["pid"]
    w.go(4)
    assert not pipe.export_blockers(pid)
    w.run("x", pipe.export, pid, "final", ok="Đã xuất.")
    assert len(pipe.exports(pid)) == 1 and w.toaster.text() == "Đã xuất."
    pipe.set_light(pid, "shopfront", {"time": "06:00"})
    w.run("x", pipe.export, pid, "again")
    assert w.toaster.property("tone") == "error" and "Không thể xuất" in w.toaster.text()


def test_empty_state_and_new_project(app, cfg, log, sleeps, home, monkeypatch):
    from PySide6.QtWidgets import QInputDialog
    w, pipe, _ = _window(cfg, log, sleeps, home, build=False)
    assert w.pid is None and not w.rail_buttons[0].isEnabled()
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: ("Demo", True)))
    w.new_project()
    assert w.pid and w.picker.currentText() == "Demo" and w.rail_buttons[0].isEnabled()


def test_background_runner_keeps_ui_and_refreshes(app, cfg, log, sleeps, home):
    from PySide6.QtTest import QTest

    from render_ai.desktop.main_window import MainWindow
    from tests.conftest import make_pipe
    from tests.helpers import build_project
    pipe = make_pipe(cfg, log, sleeps)
    ids = build_project(pipe)
    w = MainWindow(Settings(), pipe, sync=False)
    w.go(4)
    QTest.qWait(50)
    assert w.rail_buttons[4].isChecked()
    w.run("Đang xuất", pipe.export, ids["pid"], "bg", ok="Đã xuất.")
    assert w.runner.busy and not w.bottom.isEnabled()
    w.run("again", pipe.export, ids["pid"], "bg2")  # refused while busy
    import threading
    main = threading.get_ident()
    seen = []
    w.runner.busy_changed.connect(lambda *_: seen.append(threading.get_ident()))
    for _ in range(400):
        if not w.runner.busy:
            break
        QTest.qWait(50)
    assert seen and set(seen) == {main}  # completion handled on the UI thread
    assert not w.runner.busy and w.bottom.isEnabled() and len(pipe.exports(ids["pid"])) == 1


def test_bottom_bar_has_size_right_after_rebuild(app, cfg, log, sleeps, home):
    """Regression: widgets added to a visible bar are shown lazily; sizing the bar before that collapsed it to a
    tiny box on Windows (buttons and hint invisible)."""
    w, pipe, ids = _window(cfg, log, sleeps, home)
    w.show()
    app.processEvents()
    for step in (1, 2, 3, 4, 0):
        w.go(step)  # no event processing in between, like a real click
        assert w.bottom.width() > 200 and w.bottom.height() > 30, (step, w.bottom.size())


def test_brief_suggestions_pick_or_type(app, cfg, log, sleeps, home):
    from render_ai.desktop import suggestions as sg
    from render_ai.desktop.widgets import SuggestBox
    # data
    for key in sg.BRIEF:
        labels = [v for _, v in sg.items(key)]
        assert len(labels) >= 5 and len(set(labels)) == len(labels), key
    assert sg.apply("replace", "cũ", "mới") == "mới"
    assert sg.apply("append", "gỗ sồi", "inox") == "gỗ sồi, inox"
    assert sg.apply("append", "gỗ sồi, inox", "inox") == "gỗ sồi, inox"
    assert sg.apply_line("a\nb", "c") == "a\nb\nc" and sg.apply_line("a", "a") == "a"
    # widget: free typing stays, a pick replaces (single) or appends (list)
    single = SuggestBox("tự gõ", sg.items("style"), "replace")
    single.edit.textEdited.emit("tự gõ tay")
    single.box.activated.emit(0)
    assert single.text() == sg.items("style")[0][1]
    many = SuggestBox("gỗ sồi", sg.items("materials"), "append")
    many.box.activated.emit(3)
    assert many.text() == "gỗ sồi, " + sg.items("materials")[3][1]
    many.edit.textEdited.emit("gỗ sồi, đá lạ")  # typed text is kept, then extended by a pick
    many.box.activated.emit(0)
    assert many.text() == "gỗ sồi, đá lạ"  # "gỗ sồi" is already in the list: no duplicate


def test_brief_panel_saves_suggested_values(app, cfg, log, sleeps, home):
    from PySide6.QtWidgets import QPushButton
    w, pipe, ids = _window(cfg, log, sleeps, home, build=False)
    w.pid = pipe.create_project("P")
    w.refresh()
    from render_ai.desktop.widgets import SuggestBox
    boxes = w.panel_scroll.widget().findChildren(SuggestBox)
    assert len(boxes) == 7  # 5 single + colours + materials
    boxes[0].box.activated.emit(0)
    boxes[6].box.activated.emit(1)
    next(b for b in w.panel_scroll.widget().findChildren(QPushButton) if b.text() == "Lưu brief").click()
    brief = pipe.brief(w.pid)
    assert brief["building_type"] == "tiệm bánh mì" and brief["materials"] == ["gỗ óc chó"]


# ------------------------------------------------------------------------------------ delete / language / theme
VI = "àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ"


def _vietnamese_left(w):
    """Texts still containing Vietnamese letters in the whole window (project names/user data aside)."""
    from PySide6.QtWidgets import QAbstractButton, QComboBox, QLabel
    found = []
    for x in [w, *w.findChildren(QLabel), *w.findChildren(QAbstractButton), *w.findChildren(QComboBox)]:
        texts = [x.toolTip()]
        if isinstance(x, (QLabel, QAbstractButton)):
            texts.append(x.text())
        if isinstance(x, QComboBox) and x.objectName() != "ProjectPicker":
            texts += [x.itemText(i) for i in range(x.count())]
        found += [t for t in texts if any(c in VI for c in t.lower()) and "\n💡" not in t and not t.startswith("Constraints:")]  # stub data
    return found


def test_delete_project_from_window(app, cfg, log, sleeps, home, monkeypatch):
    w, pipe, ids = _window(cfg, log, sleeps, home)
    other = pipe.create_project("Other")
    w.pid = ids["pid"]
    folder = pipe.store.blob_dir / ids["pid"]
    assert folder.is_dir()
    monkeypatch.setattr(type(w), "confirm", lambda self, text: False)
    w.delete_project()
    assert pipe.store.one("SELECT 1 FROM projects WHERE id=?", (ids["pid"],))  # declined: nothing happens
    monkeypatch.setattr(type(w), "confirm", lambda self, text: True)
    w.delete_project()
    assert pipe.store.one("SELECT 1 FROM projects WHERE id=?", (ids["pid"],)) is None
    assert not folder.exists() and w.pid == other and w.toaster.text() == "Đã xoá dự án."
    for t in ("views", "artifacts", "images", "versions", "directions", "design_versions", "exports", "jobs"):
        assert pipe.store.one(f"SELECT 1 FROM {t} WHERE project_id=?", (ids["pid"],)) is None, t
    monkeypatch.setattr(type(w), "confirm", lambda self, text: True)
    w.delete_project()  # last project -> empty state
    assert w.pid is None and not w.del_btn.isEnabled()


def test_delete_refused_while_job_pending(app, cfg, log, sleeps, home, monkeypatch):
    from render_ai.errors import StateError
    w, pipe, ids = _window(cfg, log, sleeps, home)
    s = pipe.store
    s.insert("jobs", id="job_x", project_id=ids["pid"], kind="render", target="t", dedupe_key="k", status="uncertain",
             created_at="2026-01-01", updated_at="2026-01-01")
    with pytest.raises(StateError):
        s.delete_project(ids["pid"])
    assert s.one("SELECT 1 FROM projects WHERE id=?", (ids["pid"],))
    monkeypatch.setattr(type(w), "confirm", lambda self, text: True)
    w.delete_project()
    assert "Không xoá được" in w.toaster.text() and w.toaster.property("tone") == "error"


def test_settings_language_and_theme_roundtrip(home):
    s = Settings.load()
    assert (s.language, s.theme) == ("vi", "light")
    s.language, s.theme = "en", "dark"
    s.save()
    t = Settings.load()
    assert (t.language, t.theme) == ("en", "dark")
    s.language, s.theme = "xx", "neon"
    s.save()
    assert (Settings.load().language, Settings.load().theme) == ("vi", "light")


def test_i18n_phrases_and_fragments():
    from render_ai import i18n
    assert i18n.tr("Lưu brief") == "Lưu brief"  # Vietnamese mode: unchanged
    i18n.set_language("en")
    assert i18n.tr("Lưu brief") == "Save brief"
    assert i18n.tr("Đã render 3 góc. ") == "Rendered 3 views. "
    assert i18n.tr("Còn 2 chi tiết chưa xác nhận") == "Still 2 shared details unconfirmed"
    assert i18n.tr("Bakery Q1") == "Bakery Q1"  # unknown text and user data pass through
    from render_ai.ui_text import translate
    assert translate("No brief saved yet.") == "No brief saved yet."  # pipeline English kept in English mode
    i18n.set_language("vi")
    assert translate("No brief saved yet.") == "Chưa lưu brief."


def test_dark_theme_palette_and_qss():
    from render_ai.desktop import style
    style.set_theme("dark")
    q = style.qss()
    assert style.DARK["canvas"] in q and "{" in q and "{canvas}" not in q and style.LIGHT["panel"] not in q.replace("#ffffff", "")
    assert style.C["panel"] == style.DARK["panel"]
    style.set_theme("light")
    assert style.C["panel"] == style.LIGHT["panel"] and style.LIGHT["canvas"] in style.qss()


def test_english_window_has_no_vietnamese_left(app, cfg, log, sleeps, home):
    from render_ai import i18n
    from render_ai.desktop.main_window import MainWindow
    from tests.conftest import make_pipe
    from tests.helpers import build_project
    pipe = make_pipe(cfg, log, sleeps)
    build_project(pipe)
    w = MainWindow(Settings(language="en"), pipe, sync=True)
    w.resize(1440, 900)
    assert i18n.language() == "en"
    leftovers = []
    for i in range(5):
        w.go(i)
        leftovers += [(i, t) for t in _vietnamese_left(w)]
    w.set_ptab(1)
    leftovers += [("steps", t) for t in _vietnamese_left(w)]
    assert not leftovers, leftovers


def test_switch_language_and_theme_rebuilds_window(app, cfg, log, sleeps, home):
    from render_ai import i18n
    from render_ai.desktop import style
    w, pipe, ids = _window(cfg, log, sleeps, home)
    assert w.ptab_props.text() == "Thuộc tính"
    w.settings = Settings(language="en", theme="dark")
    w.apply_look(rebuild=True)
    w.refresh()
    assert i18n.language() == "en" and style.C["panel"] == style.DARK["panel"]
    assert w.ptab_props.text() == "Properties" and w.mode.text() == "● OFFLINE"
    w.settings = Settings(language="vi", theme="light")
    w.apply_look(rebuild=True)
    w.refresh()
    assert w.ptab_props.text() == "Thuộc tính" and style.C["panel"] == style.LIGHT["panel"]


def test_short_words_only_translate_as_whole_text():
    from render_ai import i18n
    i18n.set_language("en")
    assert i18n.tr("kính") == "glass" and i18n.tr("Giữ") == "Keep"
    assert i18n.tr("Tiệm bánh mì góc phố") == "Tiệm bánh mì góc phố"
    assert i18n.tr("Mặt tiền có kính") == "Mặt tiền có kính"
    assert i18n.tr("sàn", exact=False) == "sàn"


def test_sketchup_dialog_imports_latest_export(app, cfg, log, sleeps, home, monkeypatch):
    from render_ai.desktop import dialogs
    from tests.test_sketchup import write_export
    write_export(home / "inbox" / "a", names=("front", "left"))
    w, pipe, _ = _window(cfg, log, sleeps, home, build=False)
    w.pid = pipe.create_project("P")
    w.go(1)
    monkeypatch.setattr(dialogs.SketchUpDialog, "exec", lambda self: True)
    from render_ai.desktop.pages import CameraPage
    CameraPage(w).import_sketchup()
    assert [v["name"] for v in pipe.views(w.pid)] == ["front", "left"]
    assert "2 góc mới" in w.toaster.text()
