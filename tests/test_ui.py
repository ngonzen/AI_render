"""UI guidance (render_ai.ui_text), the pipeline helpers the UI relies on, and Streamlit AppTest flows."""
import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from render_ai import demo
from render_ai.errors import ProviderError, StateError
from render_ai.ui_text import fix_tab, next_step, translate, with_tab, workflow
from tests.helpers import BRIEF, LIGHT, MATERIALS, build_project

APP = str(Path(__file__).resolve().parent.parent / "app.py")


# ------------------------------------------------------------------------------------- translation
@pytest.mark.parametrize("msg,expect,tab", [
    ("no approved concept", "Chưa duyệt concept nào", 0),
    ("view 'front' has no approved current render", "Góc 'front' chưa có render", 2),
    ("view 'it's' has no line art", "Góc 'it's' chưa có ảnh nét", 1),
    ("view 'left' needs review (line art of 'left' replaced)", "ảnh nét của 'left' đã được thay", 2),
    ("joint review of the whole set is missing or out of date", "Chưa duyệt chung", 3),
    ("Save the material table before approving a concept.", "Lưu bảng vật liệu", 0),
    ("Cannot review jointly yet: no approved concept; no requested views", "Chưa duyệt concept nào; Chưa có góc", 3),
])
def test_translate_known_messages(msg, expect, tab):
    assert expect in translate(msg)
    assert fix_tab(msg) == tab
    assert "→ tab" in with_tab(msg)


@pytest.mark.parametrize("msg,expect", [
    ("material table changed (via render)", "bảng vật liệu đã thay đổi (qua render)"),
    ("light 'shopfront' changed", "ánh sáng nhóm 'shopfront' đã thay đổi"),
    ("Artifact is stale (line art of 'front' replaced): regenerate it or accept the stale state.",
     "Ảnh đã lỗi thời (ảnh nét của 'front' đã được thay)"),
    ("view 'left' needs review (new design version: import line art and review)", "phiên bản thiết kế mới: nhập lại"),
])
def test_stale_reasons_translated(msg, expect):
    assert expect in translate(msg)


def test_real_stale_reasons_after_changes_are_translated(pipe):
    ids = build_project(pipe)
    pipe.set_materials(ids["pid"], {**MATERIALS, "A": "brick"})
    pipe.set_light(ids["pid"], "shopfront", {"time": "06:00"})
    reasons = {a["stale_reason"] for a in pipe.artifacts(ids["pid"]) if a["stale"]}
    reasons |= {v["stale_reason"] for v in pipe.views(ids["pid"]) if v["stale"]}
    reasons |= set(pipe.export_blockers(ids["pid"]))
    assert reasons
    for r in reasons:
        assert translate(r) != r, r


def test_unknown_message_falls_back_to_original():
    assert translate("Something new broke") == "Something new broke"
    assert fix_tab("Something new broke") is None
    assert with_tab("Something new broke") == "Something new broke"


def test_every_real_export_blocker_is_translated(pipe):
    pid = pipe.create_project("P")
    pipe.add_view(pid, "front", demo.lineart_png("front"), primary=True)
    for b in pipe.export_blockers(pid):
        assert translate(b) != b, b


# ------------------------------------------------------------------------------------- workflow
def states(pipe, pid):
    return [s.state for s in workflow(pipe, pid)]


def test_workflow_walks_through_the_brief_flow(pipe):
    pid = pipe.create_project("P")
    assert states(pipe, pid) == ["current", "todo", "todo", "todo", "todo"]
    assert "brief" in next_step(workflow(pipe, pid)).hint
    pipe.save_brief(pid, BRIEF)
    assert "hướng" in next_step(workflow(pipe, pid)).hint
    dids = pipe.propose_directions(pid)
    cid = pipe.generate_concepts(pid, dids[:1])[0]
    assert "bảng vật liệu" in next_step(workflow(pipe, pid)).hint
    pipe.set_materials(pid, MATERIALS)
    pipe.approve_concept(cid)
    step = next_step(workflow(pipe, pid))
    assert step.tab == 1 and "ảnh nét" in step.hint
    vid = pipe.add_view(pid, "front", demo.lineart_png("front"), primary=True, light_group="g")
    assert states(pipe, pid)[:3] == ["done", "done", "current"]
    ra = pipe.render_view(vid)
    pipe.approve(ra)
    assert states(pipe, pid)[:4] == ["done", "done", "done", "current"]
    pipe.set_light(pid, "g", LIGHT)
    pipe.approve(pipe.postprocess_view(vid))
    pipe.approve_joint(pid, pipe.shared_detail_codes(pid))
    assert states(pipe, pid) == ["done"] * 4 + ["current"]
    pipe.export(pid, "x")
    assert next_step(workflow(pipe, pid)) is None


def test_workflow_flags_material_change(pipe):
    ids = build_project(pipe)
    pipe.set_materials(ids["pid"], {**MATERIALS, "A": "brick"})
    step = next_step(workflow(pipe, ids["pid"]))
    assert step.tab == 0 and "duyệt lại" in step.hint


# ------------------------------------------------------------------------------------- pipeline helpers
def _ready_for_render(pipe):
    pid = pipe.create_project("P")
    pipe.save_brief(pid, BRIEF)
    pipe.set_materials(pid, MATERIALS)
    cid = pipe.generate_concepts(pid, pipe.propose_directions(pid)[:1])[0]
    pipe.approve_concept(cid)
    vids = {n: pipe.add_view(pid, n, demo.lineart_png(n), primary=(n == "front")) for n in ("front", "left")}
    for n, vid in vids.items():
        for r in demo.regions(n):
            pipe.add_region(vid, r["code"], r["name"], material=r["material"], visibility=r["visibility"],
                            box=r["box"], shared=r["shared"])
    return pid, vids


def test_render_plan_primary_first_then_others(pipe):
    pid, vids = _ready_for_render(pipe)
    assert pipe.render_plan(pid) == ([vids["front"]], "primary_first")
    ra = pipe.render_view(vids["front"])
    assert pipe.render_plan(pid) == ([], "primary_waiting")  # awaiting review: no second billed render
    pipe.approve(ra)
    assert pipe.render_plan(pid) == ([vids["left"]], "no_crops")
    pipe.crop_samples(ra)
    assert pipe.render_plan(pid) == ([vids["left"]], None)
    left = pipe.render_view(vids["left"])
    assert pipe.render_plan(pid) == ([], None)  # left awaits review
    pipe.approve(left)
    assert pipe.render_plan(pid) == ([], None)  # nothing re-rendered (and billed) once approved


def test_render_plan_skips_unrequested_views(pipe):
    pid, vids = _ready_for_render(pipe)
    pipe.approve(pipe.render_view(vids["front"]))
    pipe.set_requested(vids["left"], False)
    assert pipe.render_plan(pid)[0] == []


def test_retry_replays_original_request(pipe, log):
    pid, vids = _ready_for_render(pipe)
    pipe.approve(pipe.render_view(vids["front"]))
    log.fail_next = [ProviderError("bad request")]
    a = pipe.render_view(vids["left"], use_crops=False)
    assert pipe.artifact(a)["run_status"] == "failed"
    b = pipe.retry(a)
    assert pipe.artifact(b)["run_status"] == "done"
    job = pipe.store.one("SELECT payload FROM jobs WHERE id=?", (pipe.artifact(b)["job_id"],))
    assert json.loads(job["payload"])["use_crops"] is False
    with pytest.raises(StateError):
        pipe.retry(b)


# ------------------------------------------------------------------------------------- AppTest
@pytest.fixture
def app_env(tmp_path, monkeypatch, cfg, log, sleeps):
    import streamlit as st
    from tests.conftest import make_pipe

    st.cache_resource.clear()
    monkeypatch.setenv("RENDER_AI_DATA_DIR", str(cfg.data_dir))
    yield make_pipe(cfg, log, sleeps)
    st.cache_resource.clear()


def test_empty_project_name_shows_error_after_rerun(app_env):
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.sidebar.button[0].click().run()
    assert not at.exception
    assert any("Nhập tên dự án" in e.value for e in at.error)  # not lost by st.rerun()


def test_new_project_shows_next_step_and_progress(app_env):
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert any("Tạo dự án đầu tiên" in i.value for i in at.info)
    at.sidebar.text_input[0].set_value("Demo")
    at.sidebar.button[0].click().run()
    assert not at.exception
    band = [h.proto.body for h in at.get("html") if "rai-band" in h.proto.body and "<style>" not in h.proto.body]
    assert band and "Tiếp theo" in band[0] and "brief" in band[0] and "OFFLINE" in band[0]
    assert any("Chưa có góc camera" in i.value for i in at.info)


def test_pipeline_error_is_translated_and_visible(app_env):
    pid = app_env.create_project("P")
    app_env.save_brief(pid, BRIEF)
    app_env.import_concept(pid, demo.lineart_png("front"), "c.png")
    at = AppTest.from_file(APP, default_timeout=60).run()
    approve = next(b for b in at.button if b.label == "Duyệt" and not b.disabled)
    approve.click().run()
    assert not at.exception
    assert any("Lưu bảng vật liệu trước khi duyệt concept" in e.value for e in at.error)


def test_export_blockers_point_to_tabs(app_env):
    ids = build_project(app_env, joint=False)
    at = AppTest.from_file(APP, default_timeout=120).run()
    assert not at.exception, [e.value for e in at.exception]
    err = next(e.value for e in at.error if "Chưa thể xuất" in e.value)
    assert "Chưa duyệt chung" in err and "→ tab" in err
    for cb in at.checkbox:
        if "đồng nhất" in cb.label:
            cb.check()
    at.run()
    joint = next(b for b in at.button if b.label == "✅ Duyệt cả bộ")
    joint.click().run()
    assert not at.exception
    assert any("đã đầy đủ" in s.value for s in at.success)
    assert ids["pid"]


def test_header_band_escapes_and_marks_mode():
    from render_ai.theme import header_band
    html = header_band("<b>Tiệm</b>", "A", 2, True, None, None)
    assert "&lt;b&gt;Tiệm&lt;/b&gt;" in html and "LIVE" in html and "Đã xuất" in html
    html = header_band("P", "A", 1, False, "Lưu brief", "1 · Concept")
    assert "OFFLINE" in html and "Lưu brief" in html and "1 · Concept" in html
