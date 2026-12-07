"""Desktop (PySide6) UI smoke tests, run headless with the offscreen Qt platform and stub providers."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from render_ai.desktop.settings import Settings, mask  # noqa: E402


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("RENDER_AI_HOME", str(tmp_path / "home"))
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
