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
