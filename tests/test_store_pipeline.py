import json
import sqlite3
import zipfile
import io

import pytest
from PIL import Image

from render_ai import demo
from render_ai.errors import ExportBlocked, ImageError, StateError, TransientError, UncertainTimeout, ProviderError
from render_ai.images import encode_png
from render_ai.store import Store
from tests.conftest import make_pipe
from tests.helpers import BRIEF, LIGHT, build_project


# ------------------------------------------------------------------------------------------ store
def test_rollback_removes_written_file(cfg):
    s = Store(cfg.db_path, cfg.blob_dir)
    pid = s.create_project("p")
    data = demo.lineart_png("front")
    with pytest.raises(RuntimeError):
        with s.tx():
            s.add_image(pid, data, "lineart", width=960, height=640)
            raise RuntimeError("boom")
    assert [p for p in cfg.blob_dir.rglob("*") if p.is_file()] == []
    assert s.q("SELECT * FROM images") == []


def test_failed_row_insert_cleans_file(cfg):
    s = Store(cfg.db_path, cfg.blob_dir)
    with pytest.raises(sqlite3.IntegrityError):  # unknown project -> FK violation
        with s.tx():
            s.add_image("prj_missing", demo.lineart_png("front"), "lineart", width=1, height=1)
    assert [p for p in cfg.blob_dir.rglob("*") if p.is_file()] == []


def test_active_job_unique_index(cfg):
    s = Store(cfg.db_path, cfg.blob_dir)
    pid = s.create_project("p")
    s.insert("jobs", id="j1", project_id=pid, kind="k", target="t", dedupe_key="k:t", status="running",
             created_at="x", updated_at="x")
    with pytest.raises(sqlite3.IntegrityError):
        s.insert("jobs", id="j2", project_id=pid, kind="k", target="t", dedupe_key="k:t", status="queued",
                 created_at="x", updated_at="x")
    s.update("jobs", "j1", status="done")
    s.insert("jobs", id="j3", project_id=pid, kind="k", target="t", dedupe_key="k:t", status="queued",
             created_at="x", updated_at="x")


# ------------------------------------------------------------------------------------ concepts
def test_concepts_three_directions_constraints_and_modes(pipe, log):
    pid = pipe.create_project("p")
    pipe.save_brief(pid, BRIEF)
    dids = pipe.propose_directions(pid)
    assert len(dids) == 3 and len({pipe.direction(d)["name"] for d in dids}) == 3
    assert pipe.constraints(pid) == BRIEF["must_keep"]
    # text-only path -> generate
    a = pipe.generate_concept(dids[0])
    assert [c["kind"] for c in log.calls if c["kind"].startswith("concept")] == ["concept.generate"]
    # with a sketch + sample reference -> edit with the sketch first
    pipe.add_reference(pid, demo.sample_png(), "material-sample")
    pipe.add_reference(pid, demo.lineart_png("front"), "sketch")
    b = pipe.generate_concept(dids[1])
    assert log.calls[-1]["kind"] == "concept.edit" and log.calls[-1]["roles"] == ["sketch", "material-sample"]
    # edit keeps a parent link
    c = pipe.edit_concept(b, "warmer")
    assert pipe.artifact(c)["parent_id"] == b
    assert pipe.artifact(a)["run_status"] == "done"
    with pytest.raises(StateError):
        pipe.select_directions(pid, dids + dids)  # more than 3


def test_manual_direction_and_import(pipe):
    pid = pipe.create_project("p")
    pipe.save_brief(pid, BRIEF)
    did = pipe.add_manual_direction(pid, {"name": "mine", "intent": "x", "palette": ["#111"], "materials": [],
                                          "surfaces": [], "lighting": "", "assumptions": [], "open_questions": []})
    assert pipe.direction(did)["name"] == "mine"
    aid = pipe.import_concept(pid, demo.sample_png())
    assert pipe.artifact(aid)["run_status"] == "imported"
    pipe.set_materials(pid, {"a": 1})
    pipe.approve(aid)
    assert pipe.approved_concept(pid)["id"] == aid


def test_failed_direction_rerun_only_that_one(pipe, log):
    pid = pipe.create_project("p")
    pipe.save_brief(pid, BRIEF)
    d = pipe.propose_directions(pid)
    log.fail_next = [ProviderError("bad request")]
    a = pipe.generate_concept(d[0])
    b = pipe.generate_concept(d[1])
    assert pipe.artifact(a)["run_status"] == "failed" and pipe.artifact(b)["run_status"] == "done"
    n_before = len(pipe.artifacts(pid, "concept"))
    a2 = pipe.generate_concept(d[0], retry_of=a)
    assert pipe.artifact(a2)["run_status"] == "done" and pipe.artifact(a2)["retry_of"] == a
    assert len(pipe.artifacts(pid, "concept")) == n_before + 1


def test_cannot_approve_without_material_or_unfinished(pipe, log):
    pid = pipe.create_project("p")
    pipe.save_brief(pid, BRIEF)
    d = pipe.propose_directions(pid)
    log.fail_next = [ProviderError("x")]
    a = pipe.generate_concept(d[0])
    pipe.set_materials(pid, {"a": 1})
    with pytest.raises(StateError):
        pipe.approve(a)  # run failed: run state is separate from review state
    assert pipe.artifact(a)["review_status"] == "pending"


# ------------------------------------------------------------------------------ failure handling
def test_text_only_and_corrupt_responses_make_no_image(pipe, log):
    pid = pipe.create_project("p")
    pipe.save_brief(pid, BRIEF)
    d = pipe.propose_directions(pid)
    for flag in ("text_only_next", "corrupt_next"):
        setattr(log, flag, 1)
        a = pipe.generate_concept(d[0], retry_of=None)
        art = pipe.artifact(a)
        assert art["run_status"] == "failed" and art["image_id"] is None and art["error"]
        pipe.store.ex("UPDATE jobs SET status='failed' WHERE status<>'failed'")
    assert pipe.store.q("SELECT * FROM images WHERE kind='concept'") == []


def test_rate_limit_retried_with_retry_after_then_succeeds(pipe, log, sleeps):
    pid = pipe.create_project("p")
    pipe.save_brief(pid, BRIEF)
    d = pipe.propose_directions(pid)
    log.fail_next = [TransientError("429", retry_after=9), TransientError("429")]
    a = pipe.generate_concept(d[0])
    assert pipe.artifact(a)["run_status"] == "done"
    assert sleeps[0] == 9 and len(sleeps) == 2
    assert pipe.store.one("SELECT attempts FROM jobs WHERE id=?", (pipe.artifact(a)["job_id"],))["attempts"] == 3


def test_rate_limit_exhausted_fails(pipe, log):
    pid = pipe.create_project("p")
    pipe.save_brief(pid, BRIEF)
    d = pipe.propose_directions(pid)
    log.fail_next = [TransientError("429")] * 5
    a = pipe.generate_concept(d[0])
    assert pipe.artifact(a)["run_status"] == "failed"


def test_uncertain_timeout_waits_for_user_and_blocks_duplicates(pipe, log):
    pid = pipe.create_project("p")
    pipe.save_brief(pid, BRIEF)
    d = pipe.propose_directions(pid)
    log.fail_next = [UncertainTimeout("timeout")]
    a = pipe.generate_concept(d[0])
    assert pipe.artifact(a)["run_status"] == "uncertain"
    n = len(log.calls)
    again = pipe.generate_concept(d[0])  # UI rerun: must NOT bill a second time
    assert again == a and len(log.calls) == n
    assert len(pipe.pending_decisions(pid)) == 1
    new = pipe.resolve_job(pipe.artifact(a)["job_id"], "rerun")
    assert pipe.artifact(new)["run_status"] == "done" and pipe.artifact(a)["run_status"] == "abandoned"
    assert pipe.pending_decisions(pid) == []


def test_abandon_uncertain(pipe, log):
    pid = pipe.create_project("p")
    pipe.save_brief(pid, BRIEF)
    d = pipe.propose_directions(pid)
    log.fail_next = [UncertainTimeout("t")]
    a = pipe.generate_concept(d[0])
    assert pipe.resolve_job(pipe.artifact(a)["job_id"], "abandon") is None
    assert pipe.artifact(a)["run_status"] == "abandoned"


def test_session_loss_marks_running_jobs_interrupted(cfg, log, sleeps):
    p1 = make_pipe(cfg, log, sleeps)
    pid = p1.create_project("p")
    p1.save_brief(pid, BRIEF)
    d = p1.propose_directions(pid)
    # simulate a crash: job + artifact left in 'running'
    jid, aid, _ = p1._create_job(pid, "concept", f"{d[0]}:", dict(kind="concept", direction_id=d[0]))
    p1.store.update("jobs", jid, status="running")
    p1.store.update("artifacts", aid, run_status="running")
    p1.store.close()
    p2 = make_pipe(cfg, log, sleeps)  # reopen app
    assert p2.artifact(aid)["run_status"] == "interrupted"
    assert [r["id"] for r in p2.pending_decisions(pid)] == [jid]
    assert p2.generate_concept(d[0]) == aid  # still blocked until the user decides
    new = p2.resolve_job(jid, "rerun")
    assert p2.artifact(new)["run_status"] == "done"


def test_bad_upload_rejected_without_side_effects(pipe):
    pid = pipe.create_project("p")
    with pytest.raises(ImageError):
        pipe.add_view(pid, "front", b"not an image")
    with pytest.raises(ImageError):
        pipe.add_reference(pid, demo.lineart_png("front")[:100], "sketch")
    assert pipe.views(pid) == [] and pipe.store.q("SELECT * FROM images") == []


# --------------------------------------------------------------------------------- full flow
def test_end_to_end_three_views_and_zip(pipe, log):
    ids = build_project(pipe)
    pid = ids["pid"]
    # lineart goes first, concept second, then only crops, on every render
    renders = [c for c in log.calls if c["kind"] == "render.edit"]
    assert all(c["roles"][:2] == ["lineart-target", "concept"] for c in renders)
    assert any(r.startswith("sample-") for r in renders[1]["roles"])  # non-primary views use crops
    assert pipe.export_blockers(pid) == []
    eid = pipe.export(pid, "final")
    z = zipfile.ZipFile(io.BytesIO(pipe.export_zip(eid)))
    assert sorted(z.namelist()) == ["front.png", "left.png", "manifest.json", "right.png"]
    m = json.loads(z.read("manifest.json"))
    assert {v["view"] for v in m["views"]} == {"front", "left", "right"}
    v0 = m["views"][0]
    for key in ("image_id", "camera", "light", "steps", "inputs", "render_image_id"):
        assert key in v0
    assert m["material"]["n"] == 1 and m["design_version"]["n"] == 1
    assert sorted(m["approved_image_ids"]) == sorted(pipe.store.one("SELECT image_ids i FROM exports")["i"] and
                                                     json.loads(pipe.store.one("SELECT image_ids i FROM exports")["i"]))
    Image.open(io.BytesIO(z.read("front.png"))).verify()
    # history: reopen the exact set after changes
    pipe.set_light(pid, "shopfront", {"time": "09:00"})
    assert pipe.export_blockers(pid)
    z2 = zipfile.ZipFile(io.BytesIO(pipe.export_zip(pipe.reexport(eid))))
    assert z2.read("front.png") == z.read("front.png")


def test_export_blocked_when_view_missing_or_not_joint(pipe):
    ids = build_project(pipe, views=("front", "left"), joint=False)
    pid = ids["pid"]
    assert any("joint review" in b for b in pipe.export_blockers(pid))
    pipe.add_view(pid, "right", demo.lineart_png("right"), light_group="shopfront")
    with pytest.raises(ExportBlocked) as e:
        pipe.export(pid)
    assert any("'right'" in r for r in e.value.reasons)


def test_rerun_single_view_keeps_others_and_needs_new_approval(pipe):
    ids = build_project(pipe)
    pid = ids["pid"]
    left = ids["views"]["left"]
    new = pipe.render_view(left)
    assert pipe.artifact(new)["review_status"] == "pending"
    assert pipe.artifact(ids["renders"]["left"])["review_status"] == "approved"  # old kept in history
    # the new render is not approved, the old post was built from the old render -> export blocked
    pipe.approve(new)
    assert any("post-processed" in b for b in pipe.export_blockers(pid))
    pipe.approve(pipe.postprocess_view(left))
    pipe.approve_joint(pid, pipe.shared_detail_codes(pid))
    assert pipe.export_blockers(pid) == []


def test_changing_concept_flags_renders_and_posts(pipe):
    ids = build_project(pipe)
    pid = ids["pid"]
    other = [a for a in pipe.artifacts(pid, "concept") if a["id"] != ids["concept"] and a["image_id"]][0]
    pipe.approve_concept(other["id"])
    stale = {a["id"] for a in pipe.artifacts(pid) if a["stale"]}
    assert set(ids["renders"].values()) <= stale and set(ids["posts"].values()) <= stale
    assert pipe.export_blockers(pid)
    with pytest.raises(StateError):
        pipe.approve(ids["renders"]["left"])  # stale cannot be approved, only regenerated or accepted


def test_changing_materials_flags_everything(pipe):
    ids = build_project(pipe)
    pid = ids["pid"]
    pipe.set_materials(pid, {"COUNTER": "marble"})
    assert pipe.artifact(ids["concept"])["stale"] == 1
    assert all(pipe.artifact(a)["stale"] for a in ids["renders"].values())
    with pytest.raises(StateError):
        pipe.render_view(ids["views"]["left"])  # concept must be re-approved first
    pipe.approve_concept(ids["concept"])
    assert pipe.artifact(ids["concept"])["stale"] == 0


def test_changing_light_flags_only_post_of_that_group(pipe):
    ids = build_project(pipe)
    pid = ids["pid"]
    pipe.set_light(pid, "shopfront", {"time": "08:00"})
    assert all(pipe.artifact(a)["stale"] for a in ids["posts"].values())
    assert not any(pipe.artifact(a)["stale"] for a in ids["renders"].values())
    pipe.set_light(pid, "other", {"time": "x"})  # unrelated group: nothing new flagged
    # regenerate + approve posts with the new light -> export possible again after joint review
    for vid in ids["views"].values():
        pipe.approve(pipe.postprocess_view(vid))
    pipe.approve_joint(pid, pipe.shared_detail_codes(pid))
    assert pipe.export_blockers(pid) == []


def test_replacing_lineart_flags_view_and_crop_consumers(pipe):
    ids = build_project(pipe)
    pid = ids["pid"]
    pipe.replace_lineart(ids["views"]["front"], demo.lineart_png("front"))
    # the front view itself and the views that consumed crops cut from front are flagged
    assert pipe.view(ids["views"]["front"])["stale"] == 1
    assert pipe.artifact(ids["renders"]["front"])["stale"] == 1
    for name in ("left", "right"):
        assert pipe.artifact(ids["renders"][name])["stale"] == 1
        assert pipe.artifact(ids["posts"][name])["stale"] == 1
        assert pipe.view(ids["views"][name])["stale"] == 1
    assert pipe.crops(pid) == []
    assert pipe.export_blockers(pid)


def test_replacing_unrelated_lineart_does_not_touch_primary_chain(pipe):
    ids = build_project(pipe)
    pipe.replace_lineart(ids["views"]["right"], demo.lineart_png("right"))
    assert pipe.artifact(ids["renders"]["right"])["stale"] == 1
    assert pipe.artifact(ids["renders"]["front"])["stale"] == 0
    assert pipe.artifact(ids["renders"]["left"])["stale"] == 0


def test_new_design_version_requires_review_of_all_views(pipe):
    ids = build_project(pipe)
    pid = ids["pid"]
    pipe.new_design_version(pid, "v2")
    assert pipe.current_design(pid)["n"] == 2
    views = pipe.views(pid)
    assert {v["name"] for v in views} == {"front", "left", "right"} and all(v["stale"] for v in views)
    blockers = pipe.export_blockers(pid)
    assert len(blockers) >= 3 and all("line art" in b for b in blockers)
    assert len(pipe.views(pid, all_versions=True)) == 6  # history kept


def test_render_fallback_is_explicit_and_recorded(pipe):
    ids = build_project(pipe)
    pid = ids["pid"]
    pipe.set_light(pid, "shopfront", {"time": "10:00"})  # all posts now stale
    assert pipe.export_blockers(pid)
    for vid in ids["views"].values():
        pipe.set_render_fallback(vid, True)
    pipe.approve_joint(pid, pipe.shared_detail_codes(pid))
    eid = pipe.export(pid)
    m = json.loads(pipe.store.one("SELECT manifest FROM exports WHERE id=?", (eid,))["manifest"])
    assert {v["step"] for v in m["views"]} == {"render_fallback"}


def test_joint_review_bound_to_exact_set(pipe):
    ids = build_project(pipe)
    pid = ids["pid"]
    assert pipe.export_blockers(pid) == []
    pipe.approve(pipe.postprocess_view(ids["views"]["left"]))  # new approved post replaces the reviewed one
    assert any("joint review" in b for b in pipe.export_blockers(pid))
    with pytest.raises(StateError):
        pipe.approve_joint(pid, ["A"])  # shared details not all reviewed


def test_primary_must_be_approved_before_cropping(pipe):
    pid = pipe.create_project("p")
    pipe.save_brief(pid, BRIEF)
    pipe.set_materials(pid, {"a": 1})
    pipe.approve_concept(pipe.generate_concepts(pid, pipe.propose_directions(pid)[:1])[0])
    vid = pipe.add_view(pid, "front", demo.lineart_png("front"), primary=True)
    r = pipe.render_view(vid)
    with pytest.raises(StateError):
        pipe.crop_samples(r)


def test_changed_sample_flags_dependents(pipe):
    ids = build_project(pipe)
    pid = ids["pid"]
    left = ids["views"]["left"]
    # X1 is hidden in the primary view, so it only has a loose (stand-alone) sample
    pipe.add_region(left, "X1", "Hidden shelf", material="walnut", visibility="partial", box=(0.1, 0.1, 0.2, 0.2))
    pipe.add_loose_sample(pid, "X1", demo.sample_png((90, 60, 30)))
    new = pipe.render_view(left)
    assert any(i.get("role") == "sample-X1" for i in json.loads(pipe.artifact(new)["inputs"])["images"])
    pipe.approve(new)
    pipe.add_loose_sample(pid, "X1", demo.sample_png((120, 80, 40)))  # approved sample replaced
    assert pipe.artifact(new)["stale"] == 1 and pipe.view(left)["stale"] == 1
    assert pipe.artifact(ids["renders"]["right"])["stale"] == 0  # views not using X1 are untouched


def test_primary_crop_preferred_over_loose_sample(pipe):
    ids = build_project(pipe)
    pid = ids["pid"]
    pipe.add_loose_sample(pid, "C01", demo.sample_png((200, 0, 0)))
    new = pipe.render_view(ids["views"]["left"])
    imgs = {i["role"]: i for i in json.loads(pipe.artifact(new)["inputs"])["images"]}
    crop = pipe.store.one("SELECT source FROM crops WHERE id=?", (imgs["sample-C01"]["crop_id"],))
    assert crop["source"] == "primary_crop"


def test_canvas_padding_roundtrip_through_render(pipe):
    pid = pipe.create_project("p")
    pipe.save_brief(pid, BRIEF)
    pipe.set_materials(pid, {"a": 1})
    pipe.approve_concept(pipe.generate_concepts(pid, pipe.propose_directions(pid)[:1])[0])
    vid = pipe.add_view(pid, "front", demo.lineart_png("front"), primary=True, canvas=(1024, 1024))
    a = pipe.render_view(vid)
    out = pipe.store.image_row(pipe.artifact(a)["image_id"])
    assert (out["width"], out["height"]) == (960, 640)  # restored to the export frame
    assert json.loads(pipe.artifact(a)["inputs"])["frame"]["canvas_w"] == 1024


# ------------------------------------------------------------------ review fixes (regressions)
def test_editing_surfaces_flags_view_and_blocks_export(pipe):
    ids = build_project(pipe)
    pid, left = ids["pid"], ids["views"]["left"]
    rows = [{"code": r["code"], "name": r["name"], "material": "CHANGED" if r["code"] == "COUNTER" else r["material"],
             "visibility": r["visibility"], "box": json.loads(r["box"]) if r["box"] else None,
             "shared": bool(r["shared"])} for r in pipe.regions(left)]
    pipe.set_regions(left, rows)
    assert pipe.view(left)["stale"] == 1 and pipe.artifact(ids["renders"]["left"])["stale"] == 1
    assert pipe.artifact(ids["posts"]["left"])["stale"] == 1
    assert pipe.export_blockers(pid)


def test_material_or_concept_change_invalidates_primary_crops(pipe):
    ids = build_project(pipe)
    pid = ids["pid"]
    assert pipe.crops(pid)
    pipe.set_materials(pid, {"COUNTER": "marble"})
    assert [c for c in pipe.crops(pid) if c["source"] == "primary_crop"] == []
    pipe.approve_concept(ids["concept"])
    new = pipe.render_view(ids["views"]["left"])
    roles = [i["role"] for i in json.loads(pipe.artifact(new)["inputs"])["images"]]
    assert not any(r.startswith("sample-") for r in roles)  # no stale samples sent


def test_rerun_replays_edit_instruction_and_crop_choice(pipe, log):
    pid = pipe.create_project("p")
    pipe.save_brief(pid, BRIEF)
    d = pipe.propose_directions(pid)
    base = pipe.generate_concept(d[0])
    log.fail_next = [UncertainTimeout("t")]
    edit = pipe.edit_concept(base, "warmer")
    assert pipe.artifact(edit)["run_status"] == "uncertain"
    new = pipe.resolve_job(pipe.artifact(edit)["job_id"], "rerun")
    a = pipe.artifact(new)
    assert a["parent_id"] == base and "warmer" in a["prompt"]
    # render: use_crops=False survives a rerun
    pipe.set_materials(pid, {"a": 1})
    pipe.approve_concept(base)
    vid = pipe.add_view(pid, "front", demo.lineart_png("front"), primary=True)
    log.fail_next = [UncertainTimeout("t")]
    r = pipe.render_view(vid, use_crops=False)
    r2 = pipe.resolve_job(pipe.artifact(r)["job_id"], "rerun")
    assert json.loads(pipe.artifact(r2)["inputs"])["use_crops"] is False


def test_post_from_other_light_group_cannot_be_kept_into_export(pipe):
    ids = build_project(pipe)
    pid, left = ids["pid"], ids["views"]["left"]
    pipe.set_light(pid, "other", dict(LIGHT))
    pipe.set_light_group(left, "other")
    assert pipe.artifact(ids["posts"]["left"])["stale"] == 1
    pipe.accept_stale(ids["posts"]["left"])  # user keeps it, but it was built for another group
    assert any("'left'" in b for b in pipe.export_blockers(pid))


def test_render_on_old_lineart_cannot_be_kept_into_export(pipe):
    ids = build_project(pipe)
    pid, right = ids["pid"], ids["views"]["right"]
    pipe.replace_lineart(right, demo.lineart_png("right"))
    for key in ("renders", "posts"):
        pipe.accept_stale(ids[key]["right"])
    pipe.store.update("views", right, stale=0, stale_reason=None)
    assert any("older line art" in b for b in pipe.export_blockers(pid))


def test_connection_error_is_uncertain_not_auto_retried():
    from render_ai.providers.base import map_sdk_error

    class APIConnectionError(Exception):
        pass

    assert isinstance(map_sdk_error(APIConnectionError("reset")), UncertainTimeout)
    assert isinstance(map_sdk_error(ConnectionResetError("reset")), UncertainTimeout)


def test_store_is_safe_across_threads(cfg):
    import threading
    s = Store(cfg.db_path, cfg.blob_dir)
    pid = s.create_project("p")
    errs = []

    def worker(i):
        try:
            for k in range(20):
                s.add_version(pid, f"k{i}", {"k": k})
        except Exception as e:  # noqa: BLE001
            errs.append(e)

    ts = [threading.Thread(target=worker, args=(i,)) for i in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert not errs
    assert all(s.current_version(pid, f"k{i}")[0] == 20 for i in range(4))
    # a rollback in one thread never undoes another thread's committed work
    with pytest.raises(RuntimeError):
        with s.tx():
            s.add_version(pid, "rb", {})
            raise RuntimeError
    assert s.current_version(pid, "rb") is None
