"""Streamlit UI. All logic lives in render_ai.pipeline; this file only wires widgets to it."""
from __future__ import annotations

import json

import streamlit as st
from PIL import Image

from render_ai.config import Config
from render_ai.errors import ExportBlocked, RenderAIError
from render_ai.images import lineart_overlay, load_image
from render_ai.pipeline import Pipeline
from render_ai.providers import build_providers
from render_ai.store import Store

st.set_page_config(page_title="Render AI", layout="wide")


@st.cache_resource
def get_pipeline() -> Pipeline:
    cfg = Config.from_env()
    return Pipeline(cfg, Store(cfg.db_path, cfg.blob_dir), build_providers(cfg))


pipe = get_pipeline()
S = pipe.store


def act(label: str, fn, *args, **kw):
    """Run a pipeline action, show errors instead of crashing the page."""
    try:
        with st.spinner(label):
            out = fn(*args, **kw)
        return out
    except ExportBlocked as exc:
        st.error("Export blocked:\n- " + "\n- ".join(exc.reasons))
    except RenderAIError as exc:
        st.error(str(exc))
    except (KeyError, ValueError) as exc:
        st.error(f"Invalid input: {exc}")
    return None


def img(image_id: str | None, caption: str = "", **kw):
    if image_id:
        st.image(S.image_bytes(image_id), caption=caption, **kw)


def badges(a) -> str:
    parts = [f"run: **{a['run_status']}**", f"review: **{a['review_status']}**"]
    if a["stale"]:
        parts.append(f":orange[STALE: {a['stale_reason']}]")
    return " · ".join(parts)


# ------------------------------------------------------------------------------------------ sidebar
st.sidebar.title("Render AI")
if pipe.p.live:
    st.sidebar.success("LIVE mode: real API calls")
else:
    st.sidebar.warning("OFFLINE mode: stub providers (no API calls). Images are placeholders.")

projects = S.list_projects()
names = {p["id"]: p["name"] for p in projects}
pid = st.sidebar.selectbox("Project", list(names), format_func=names.get) if names else None
with st.sidebar.form("new_project", clear_on_submit=True):
    new_name = st.text_input("New project name")
    if st.form_submit_button("Create") and new_name.strip():
        pid = act("Creating", pipe.create_project, new_name.strip())
        st.rerun()
if not pid:
    st.info("Create a project in the sidebar to start.")
    st.stop()

design = pipe.current_design(pid)
st.sidebar.caption(f"Design version: {design['code']} (#{design['n']})")
pending = pipe.pending_decisions(pid)
if pending:
    st.sidebar.error(f"{len(pending)} job(s) need your decision (timeout or app closed). The result is unknown "
                     "and a rerun may be billed again.")
    for j in pending:
        c1, c2 = st.sidebar.columns(2)
        c1.caption(f"{j['kind']} · {j['status']}")
        if c1.button("Rerun", key=f"rr{j['id']}"):
            act("Rerunning", pipe.resolve_job, j["id"], "rerun")
            st.rerun()
        if c2.button("Abandon", key=f"ab{j['id']}"):
            act("Abandoning", pipe.resolve_job, j["id"], "abandon")
            st.rerun()

t1, t2, t3, t4, t5 = st.tabs(["1 · Brief & concept", "2 · Cameras", "3 · Material render", "4 · Post & review",
                              "5 · Export & history"])

# ================================================================================= 1 · brief & concept
with t1:
    cur = S.current_version(pid, "brief")
    b = cur[1] if cur else {}
    st.subheader("Brief" + (f" (version {cur[0]})" if cur else ""))
    with st.form("brief"):
        c1, c2 = st.columns(2)
        bt = c1.text_input("Building type", b.get("building_type", ""))
        space = c2.text_input("Space", b.get("space", ""))
        style = c1.text_input("Style", b.get("style", ""))
        brand = c2.text_input("Brand colours (comma separated)", ", ".join(b.get("brand_colors", [])))
        mats = c1.text_input("Materials", ", ".join(b.get("materials", [])))
        light = c2.text_input("Lighting", b.get("lighting", ""))
        budget = c1.text_input("Budget (optional)", b.get("budget", ""))
        keep = st.text_area("Details that must be kept (one per line)", "\n".join(b.get("must_keep", [])))
        if st.form_submit_button("Save brief"):
            act("Saving", pipe.save_brief, pid, {
                "building_type": bt, "space": space, "style": style, "budget": budget, "lighting": light,
                "brand_colors": [x.strip() for x in brand.split(",") if x.strip()],
                "materials": [x.strip() for x in mats.split(",") if x.strip()],
                "must_keep": [x.strip() for x in keep.splitlines() if x.strip()]})
            st.rerun()

    st.subheader("Reference images")
    up = st.file_uploader("Add images (material sample, style, or SketchUp line image of the main view)",
                          type=["png", "jpg", "jpeg"], accept_multiple_files=True, key="refs")
    roles = {}
    for i, f in enumerate(up or []):
        roles[i] = st.selectbox(f"Role of {f.name}", ["sketch", "material-sample", "style"], key=f"role{i}")
    if up and st.button("Add references"):
        for i, f in enumerate(up):
            act("Adding", pipe.add_reference, pid, f.getvalue(), roles[i], f.name)
        st.rerun()
    cols = st.columns(6)
    for i, r in enumerate(pipe.references(pid)):
        with cols[i % 6]:
            img(r["id"], r["role"])

    st.subheader("Directions")
    if cur:
        st.caption("Original constraints (apply to every direction): " + "; ".join(pipe.constraints(pid)))
    if st.button("Propose 3 directions with AI", disabled=not cur):
        act("Asking the text model", pipe.propose_directions, pid)
        st.rerun()
    with st.expander("Add a direction manually (also the fallback when the API fails)"):
        with st.form("manual_dir", clear_on_submit=True):
            n_ = st.text_input("Name")
            intent = st.text_area("Intent")
            pal = st.text_input("Palette (comma separated)")
            mats_ = st.text_input("Materials by location (e.g. quầy: gỗ sồi; khung: thép đỏ)")
            lt = st.text_input("Lighting")
            if st.form_submit_button("Add") and n_.strip():
                act("Adding", pipe.add_manual_direction, pid, {
                    "name": n_, "intent": intent, "palette": [x.strip() for x in pal.split(",") if x.strip()] or ["#ccc"],
                    "materials": [{"location": x.split(":")[0].strip(), "material": x.split(":")[-1].strip()}
                                  for x in mats_.split(";") if x.strip()],
                    "surfaces": [], "lighting": lt, "assumptions": [], "open_questions": []})
                st.rerun()
    picked = []
    for d in pipe.directions(pid):
        data = json.loads(d["data"])
        with st.container(border=True):
            c1, c2 = st.columns([1, 6])
            if c1.checkbox("Use", key=f"sel{d['id']}"):
                picked.append(d["id"])
            with c2:
                st.markdown(f"**{data['name']}** ({d['source']})  \n{data['intent']}")
                st.caption(f"Palette {', '.join(data['palette'])} · light: {data['lighting']}")
                st.caption("Materials: " + "; ".join(f"{m['location']}: {m['material']}" for m in data["materials"]))
                st.caption("Assumptions: " + "; ".join(data["assumptions"]) + " · Open questions: "
                           + "; ".join(data["open_questions"]))
                new_intent = st.text_input("Edit intent", data["intent"], key=f"int{d['id']}")
                if new_intent != data["intent"] and st.button("Save edit", key=f"sv{d['id']}"):
                    act("Saving", pipe.update_direction, d["id"], {**data, "intent": new_intent})
                    st.rerun()
    if picked:
        st.info(f"{pipe.generation_count(picked)} image generation call(s) will be made.")
        if len(picked) > 3:
            st.error("Pick at most 3 directions.")
        elif st.button("Generate concept images"):
            act("Generating", pipe.generate_concepts, pid, picked)
            st.rerun()

    st.subheader("Material table")
    mcur = S.current_version(pid, "material")
    rows = [{"zone": k, "material": v} for k, v in (mcur[1] if mcur else {}).items()] or [{"zone": "", "material": ""}]
    edited = st.data_editor(rows, num_rows="dynamic", key="mat_editor", use_container_width=True)
    if st.button("Save material table"):
        act("Saving", pipe.set_materials, pid, {r["zone"]: r["material"] for r in edited if r.get("zone")})
        st.rerun()

    st.subheader("Concepts")
    up2 = st.file_uploader("Import an existing concept image", type=["png", "jpg", "jpeg"], key="impc")
    if up2 and st.button("Import concept"):
        act("Importing", pipe.import_concept, pid, up2.getvalue(), up2.name)
        st.rerun()
    concepts = pipe.artifacts(pid, "concept")
    cols = st.columns(3)
    for i, a in enumerate(concepts):
        with cols[i % 3], st.container(border=True):
            img(a["image_id"])
            st.markdown(badges(a) + (f"  \n:red[{a['error']}]" if a["error"] else ""))
            if a["parent_id"]:
                st.caption(f"edit of {a['parent_id']}")
            b1, b2, b3 = st.columns(3)
            if b1.button("Approve", key=f"ac{a['id']}", disabled=a["run_status"] not in ("done", "imported")):
                act("Approving", pipe.approve, a["id"])
                st.rerun()
            if b2.button("Reject", key=f"rc{a['id']}"):
                act("Rejecting", pipe.reject, a["id"])
                st.rerun()
            if a["run_status"] == "failed" and b3.button("Retry", key=f"rt{a['id']}"):
                act("Retrying", pipe.generate_concept, a["direction_id"], retry_of=a["id"])
                st.rerun()
            if a["image_id"]:
                ins = st.text_input("Edit instruction", key=f"ei{a['id']}")
                if ins and st.button("Apply edit", key=f"ae{a['id']}"):
                    act("Editing", pipe.edit_concept, a["id"], ins)
                    st.rerun()
    done = [a for a in concepts if a["image_id"]]
    if len(done) >= 2:
        pair = st.multiselect("Compare side by side", [a["id"] for a in done], max_selections=3)
        for col, aid in zip(st.columns(max(1, len(pair))), pair):
            with col:
                img(pipe.artifact(aid)["image_id"], aid)

# ================================================================================= 2 · cameras
with t2:
    st.subheader("Design version")
    c1, c2 = st.columns([3, 1])
    code = c1.text_input("New design version code (when the SketchUp model changed)", key="newdesign")
    if c2.button("Create version") and code.strip():
        act("Creating", pipe.new_design_version, pid, code.strip())
        st.rerun()
    st.subheader("Add a camera view")
    with st.form("addview", clear_on_submit=True):
        vf = st.file_uploader("Line image (PNG/JPG) exported from one SketchUp camera", type=["png", "jpg", "jpeg"])
        vname = st.text_input("View name (e.g. front, left, right)")
        vprimary = st.checkbox("Primary view")
        vgroup = st.text_input("Light group", "default")
        vcanvas = st.checkbox("Pad to a square 1024 canvas (frame is restored afterwards)")
        if st.form_submit_button("Add / replace view") and vf and vname.strip():
            act("Importing", pipe.add_view, pid, vname.strip(), vf.getvalue(), primary=vprimary, light_group=vgroup,
                canvas=(1024, 1024) if vcanvas else None)
            st.rerun()
    for v in pipe.views(pid):
        with st.expander(f"{v['name']}" + (" ★ primary" if v["is_primary"] else "") +
                         (f"  ⚠ {v['stale_reason']}" if v["stale"] else ""), expanded=bool(v["stale"])):
            c1, c2 = st.columns([2, 3])
            with c1:
                img(v["lineart_image_id"])
                rp = st.file_uploader("Replace line art", type=["png", "jpg", "jpeg"], key=f"rl{v['id']}")
                if rp and st.button("Replace", key=f"rlb{v['id']}"):
                    act("Replacing", pipe.replace_lineart, v["id"], rp.getvalue())
                    st.rerun()
                st.checkbox("Requested in export", bool(v["requested"]), key=f"rq{v['id']}",
                            on_change=lambda vid=v["id"]: pipe.set_requested(vid, st.session_state[f"rq{vid}"]))
            with c2:
                st.caption("Surfaces / objects: code, name, material, colour, finish, visibility "
                           "(clear / partial / out), box x0 y0 x1 y1 (0..1), shared detail")
                regs = [{"code": r["code"], "name": r["name"], "material": r["material"], "color": r["color"],
                         "finish": r["finish"], "visibility": r["visibility"],
                         "x0": (json.loads(r["box"])[0] if r["box"] else None), "y0": (json.loads(r["box"])[1] if r["box"] else None),
                         "x1": (json.loads(r["box"])[2] if r["box"] else None), "y1": (json.loads(r["box"])[3] if r["box"] else None),
                         "shared": bool(r["shared"])} for r in pipe.regions(v["id"])]
                ed = st.data_editor(regs or [{"code": "", "visibility": "clear"}], num_rows="dynamic", key=f"reg{v['id']}",
                                    use_container_width=True)
                if st.button("Save surfaces", key=f"sr{v['id']}"):
                    rows = []
                    for r in ed:
                        if not r.get("code"):
                            continue
                        box = [r.get(k) for k in ("x0", "y0", "x1", "y1")]
                        rows.append({**r, "box": box if all(x is not None for x in box) else None})
                    act("Saving", pipe.set_regions, v["id"], rows)
                    st.rerun()

# ================================================================================= 3 · render
with t3:
    concept = pipe.approved_concept(pid)
    if concept is None:
        st.warning("Approve a concept (tab 1) before rendering views.")
    else:
        img(concept["image_id"], "Approved concept", width=260)
        if concept["stale"]:
            st.error(f"Concept is stale: {concept['stale_reason']}. Approve it again.")
    views = pipe.views(pid)
    if st.button("Render all views", disabled=concept is None or not views):
        # primary first so its approved crops can serve the other views
        for v in views:
            if v["lineart_image_id"] and v["is_primary"]:
                act("Rendering " + v["name"], pipe.render_view, v["id"])
        st.rerun()
    st.subheader("Hidden-material samples")
    codes = sorted({r["code"] for v in views for r in pipe.regions(v["id"])})
    if codes:
        c1, c2, c3 = st.columns([1, 2, 1])
        scode = c1.selectbox("Surface code", codes)
        sf = c2.file_uploader("Approved loose sample", type=["png", "jpg", "jpeg"], key="loose")
        if sf and c3.button("Add sample"):
            act("Adding", pipe.add_loose_sample, pid, scode, sf.getvalue())
            st.rerun()
    cols = st.columns(max(1, len(views)))
    for col, v in zip(cols, views):
        with col:
            st.markdown(f"### {v['name']}" + (" ★" if v["is_primary"] else ""))
            if v["stale"]:
                st.warning(v["stale_reason"])
            use_crops = st.checkbox("Use material crops", True, key=f"uc{v['id']}", disabled=bool(v["is_primary"]))
            if st.button("Render this view", key=f"rv{v['id']}", disabled=concept is None or not v["lineart_image_id"]):
                act("Rendering", pipe.render_view, v["id"], use_crops=use_crops and not v["is_primary"])
                st.rerun()
            for a in reversed(pipe.artifacts(pid, "render", v["id"])):
                with st.container(border=True):
                    if a["image_id"]:
                        op = st.slider("Line overlay", 0.0, 1.0, 0.0, 0.05, key=f"op{a['id']}")
                        base = load_image(S.image_bytes(a["image_id"]), max_bytes=10**9, max_side=10**5)
                        st.image(lineart_overlay(base, pipe.lineart(v["id"]), op) if op else base)
                    st.markdown(badges(a) + (f"  \n:red[{a['error']}]" if a["error"] else ""))
                    b1, b2 = st.columns(2)
                    if b1.button("Approve", key=f"ar{a['id']}", disabled=a["run_status"] != "done"):
                        act("Approving", pipe.approve, a["id"])
                        st.rerun()
                    if b2.button("Reject", key=f"rr_{a['id']}"):
                        act("Rejecting", pipe.reject, a["id"])
                        st.rerun()
                    if v["is_primary"] and a["review_status"] == "approved" and not a["stale"]:
                        if st.button("Crop material samples", key=f"cs{a['id']}"):
                            act("Cropping", pipe.crop_samples, a["id"])
                            st.rerun()
                    if a["stale"] and st.button("Keep anyway", key=f"ka{a['id']}"):
                        act("Accepting", pipe.accept_stale, a["id"])
                        st.rerun()
    st.caption(f"{len(pipe.crops(pid))} valid material sample(s)")

# ================================================================================= 4 · post & review
with t4:
    groups = sorted({v["light_group"] for v in pipe.views(pid)})
    for g in groups:
        lc = S.current_version(pid, f"light:{g}")
        with st.container(border=True):
            st.markdown(f"#### Light group `{g}`" + (f" (version {lc[0]})" if lc else " (not set)"))
            txt = st.text_area("Lighting settings (JSON: time, warmth, direction...)",
                               json.dumps(lc[1] if lc else {"time": "17:00", "warmth": "warm"}, ensure_ascii=False),
                               key=f"lt{g}")
            c1, c2 = st.columns(2)
            if c1.button("Save lighting", key=f"sl{g}"):
                try:
                    act("Saving", pipe.set_light, pid, g, json.loads(txt))
                except ValueError:
                    st.error("Lighting settings must be valid JSON.")
                st.rerun()
            if c2.button("Post-process approved renders of this group", key=f"pg{g}", disabled=lc is None):
                act("Post-processing", pipe.postprocess_group, pid, g)
                st.rerun()
    cols = st.columns(max(1, len(pipe.views(pid))))
    for col, v in zip(cols, pipe.views(pid)):
        with col:
            st.markdown(f"### {v['name']}")
            fr = pipe.final_render(v["id"])
            if fr:
                img(fr["image_id"], "approved render")
            for a in reversed(pipe.artifacts(pid, "post", v["id"])):
                with st.container(border=True):
                    img(a["image_id"], "post-processed")
                    st.markdown(badges(a) + (f"  \n:red[{a['error']}]" if a["error"] else ""))
                    b1, b2 = st.columns(2)
                    if b1.button("Approve", key=f"ap{a['id']}", disabled=a["run_status"] != "done"):
                        act("Approving", pipe.approve, a["id"])
                        st.rerun()
                    if b2.button("Reject", key=f"rp{a['id']}"):
                        act("Rejecting", pipe.reject, a["id"])
                        st.rerun()
            if fr and st.checkbox("If post-processing fails, export the approved render instead",
                                  bool(v["use_render_fallback"]), key=f"fb{v['id']}"):
                if not v["use_render_fallback"]:
                    act("Saving", pipe.set_render_fallback, v["id"], True)
                    st.rerun()
            elif v["use_render_fallback"]:
                act("Saving", pipe.set_render_fallback, v["id"], False)
                st.rerun()
    st.subheader("Joint review of shared details")
    shared = pipe.shared_detail_codes(pid)
    ok = [c for c in shared if st.checkbox(f"{c} is consistent across views", key=f"jr{c}")]
    if st.button("Approve the set"):
        act("Saving", pipe.approve_joint, pid, ok)
        st.rerun()
    if not shared:
        st.caption("No detail is marked shared across 2+ views (mark surfaces as shared in tab 2).")

# ================================================================================= 5 · export
with t5:
    blockers = pipe.export_blockers(pid)
    if blockers:
        st.error("Export is blocked:\n- " + "\n- ".join(blockers))
    else:
        st.success("The set is complete, current and approved.")
    name = st.text_input("Set name", "final")
    if st.button("Export ZIP", disabled=bool(blockers)):
        act("Exporting", pipe.export, pid, name)
        st.rerun()
    st.subheader("History")
    for e in pipe.exports(pid):
        m = json.loads(e["manifest"])
        c1, c2, c3 = st.columns([4, 1, 1])
        c1.markdown(f"**{e['name']}** · {e['created_at']} · design {m['design_version']['code']} · "
                    f"{len(m['views'])} views · {len(m['approved_image_ids'])} approved images")
        c2.download_button("ZIP", pipe.export_zip(e["id"]), f"{e['name']}_{e['id']}.zip", key=f"dl{e['id']}")
        if c3.button("Rebuild", key=f"rb{e['id']}"):
            act("Rebuilding", pipe.reexport, e["id"])
            st.rerun()
