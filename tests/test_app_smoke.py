from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent.parent / "app.py")


def test_app_runs_and_creates_project(tmp_path, monkeypatch):
    monkeypatch.setenv("RENDER_AI_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.chdir(tmp_path)
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    at.sidebar.text_input[0].set_value("Demo")
    at.sidebar.button[0].click().run()
    assert not at.exception
    assert at.sidebar.selectbox[0].value
    assert len(at.tabs) == 5
    assert any("OFFLINE" in w.value for w in at.sidebar.warning)


def test_app_renders_complete_project_without_errors(tmp_path, monkeypatch, cfg, log, sleeps):
    import streamlit as st
    from tests.conftest import make_pipe
    from tests.helpers import build_project

    st.cache_resource.clear()
    monkeypatch.setenv("RENDER_AI_DATA_DIR", str(cfg.data_dir))
    pipe = make_pipe(cfg, log, sleeps)
    ids = build_project(pipe)
    pipe.export(ids["pid"], "final")
    at = AppTest.from_file(APP, default_timeout=120).run()
    assert not at.exception, [e.value for e in at.exception]
    assert any("complete, current and approved" in s.value for s in at.success)
    # make it stale: the export tab must now show the blockers
    pipe.set_light(ids["pid"], "shopfront", {"time": "06:00"})
    at.run()
    assert not at.exception
    assert any("blocked" in e.value for e in at.error)
    st.cache_resource.clear()
