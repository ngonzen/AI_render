"""Streamlit UI. All logic lives in render_ai.pipeline; this file only wires widgets to it.
Vietnamese text and workflow guidance come from render_ai.ui_text (pure, unit-tested)."""
from __future__ import annotations

import json

import streamlit as st

from render_ai.config import Config
from render_ai.errors import ExportBlocked, RenderAIError
from render_ai.images import lineart_overlay, load_image
from render_ai.pipeline import Pipeline
from render_ai.providers import build_providers
from render_ai.store import Store
from render_ai.ui_text import (ICON, JOB_KIND, ROLE, SOURCE, TABS, next_step, review_label, run_label, translate,
                               with_tab, workflow)

st.set_page_config(page_title="Render AI", page_icon="🏗️", layout="wide")


@st.cache_resource
def get_pipeline() -> Pipeline:
    cfg = Config.from_env()
    return Pipeline(cfg, Store(cfg.db_path, cfg.blob_dir), build_providers(cfg))


pipe = get_pipeline()
S = pipe.store
FLASH = "_flash"


# ------------------------------------------------------------------------------------------ helpers
def flash(kind: str, text: str) -> None:
    """Messages survive the st.rerun() that follows every action (otherwise errors vanish instantly)."""
    st.session_state.setdefault(FLASH, []).append((kind, text))


def act(label: str, fn, *args, ok: str | None = None, **kw):
    """Run a pipeline action; record success or a Vietnamese error instead of crashing the page."""
    try:
        with st.spinner(label + "…"):
            out = fn(*args, **kw)
    except ExportBlocked as exc:
        flash("error", "Không thể xuất:\n" + "\n".join(f"- {with_tab(r)}" for r in exc.reasons))
    except RenderAIError as exc:
        flash("error", translate(str(exc)))
    except (KeyError, ValueError) as exc:
        flash("error", f"Dữ liệu không hợp lệ: {exc}")
    else:
        if ok:
            flash("ok", ok)
        return out
    return None


def do(label: str, fn, *args, ok: str | None = None, **kw):
    """act() then rerun so the page shows the new state."""
    act(label, fn, *args, ok=ok, **kw)
    st.rerun()


def show_flash() -> None:
    for kind, text in st.session_state.pop(FLASH, []):
        if kind == "error":
            st.error(text, icon="🚫")
        else:
            st.toast(text, icon="✅")


def img(image_id: str | None, caption: str = "", **kw):
    if image_id:
        st.image(S.image_bytes(image_id), caption=caption or None, **kw)


def badges(a) -> str:
    parts = [run_label(a["run_status"]), review_label(a["review_status"])]
    if a["stale"]:
        parts.append(f":orange[⚠ Lỗi thời: {translate(a['stale_reason'] or '')}]")
    out = " · ".join(parts)
    if a["error"]:
        out += f"  \n:red[{translate(a['error'])}]"
    return out


def review_buttons(a, prefix: str, approvable: bool, retry: bool = True) -> None:
    """Approve / reject / retry / keep-stale row shared by concept, render and post cards."""
    b1, b2, b3 = st.columns(3)
    if a["review_status"] == "approved" and not a["stale"]:
        b1.button("✓ Đã duyệt", key=f"a{prefix}{a['id']}", disabled=True, width="stretch")
    elif b1.button("Duyệt", key=f"a{prefix}{a['id']}", type="primary", disabled=not approvable,
                   width="stretch"):
        do("Đang duyệt", pipe.approve, a["id"], ok="Đã duyệt.")
    if b2.button("Loại", key=f"r{prefix}{a['id']}", disabled=a["review_status"] == "rejected",
                 width="stretch"):
        do("Đang loại", pipe.reject, a["id"], ok="Đã loại.")
    if retry and a["run_status"] == "failed" and b3.button("Chạy lại", key=f"t{prefix}{a['id']}",
                                                           width="stretch"):
        do("Đang chạy lại", pipe.retry, a["id"], ok="Đã chạy lại.")
    if a["stale"] and a["image_id"] and b3.button("Vẫn giữ", key=f"k{prefix}{a['id']}",
                                                  help="Bỏ cờ lỗi thời nếu thay đổi không ảnh hưởng ảnh này",
                                                  width="stretch"):
        do("Đang lưu", pipe.accept_stale, a["id"], ok="Đã giữ ảnh.")


def split(text: str) -> list[str]:
    return [x.strip() for x in text.split(",") if x.strip()]


# ------------------------------------------------------------------------------------------ sidebar
st.sidebar.title("🏗️ Render AI")
if pipe.p.live:
    st.sidebar.success("Chế độ LIVE: gọi API thật (có tính phí).")
else:
    st.sidebar.warning("Chế độ OFFLINE: dùng provider giả lập, không gọi API. Ảnh chỉ là ảnh minh hoạ.")

projects = S.list_projects()
names = {p["id"]: p["name"] for p in projects}
pid = st.sidebar.selectbox("Dự án", list(names), format_func=names.get) if names else None
with st.sidebar.form("new_project", clear_on_submit=True):
    new_name = st.text_input("Tên dự án mới", placeholder="VD: Tiệm bánh mì Q1")
    if st.form_submit_button("Tạo dự án"):
        if new_name.strip():
            act("Đang tạo", pipe.create_project, new_name.strip(), ok=f"Đã tạo dự án '{new_name.strip()}'.")
        else:
            flash("error", "Nhập tên dự án trước khi tạo.")
        st.rerun()

show_flash()
if not pid:
    st.title("Chào mừng đến Render AI")
    st.info("Tạo dự án đầu tiên ở thanh bên trái để bắt đầu.", icon="👈")
    st.markdown("**Quy trình:** 1) brief và concept → 2) ảnh nét các góc camera từ SketchUp → 3) render vật liệu "
                "→ 4) hậu kỳ và duyệt chung → 5) xuất bộ ZIP.")
    st.stop()

design = pipe.current_design(pid)
st.sidebar.caption(f"Phiên bản thiết kế: **{design['code']}** (#{design['n']})")

steps = workflow(pipe, pid)
st.sidebar.markdown("#### Tiến độ")
st.sidebar.markdown("  \n".join(f"{ICON[s.state]} {i + 1}. {s.title}" for i, s in enumerate(steps)))
nxt = next_step(steps)
if nxt:
    st.sidebar.info(f"**Bước tiếp theo** (tab {TABS[nxt.tab]}): {nxt.hint}")
else:
    st.sidebar.success("Đã hoàn tất và xuất bộ ảnh.")

pending = pipe.pending_decisions(pid)
if pending:
    st.sidebar.error(f"{len(pending)} tác vụ cần bạn quyết định (hết thời gian chờ hoặc app bị đóng). Kết quả "
                     "không rõ và chạy lại có thể bị tính phí lần nữa.")
    for j in pending:
        c1, c2 = st.sidebar.columns(2)
        c1.caption(f"{JOB_KIND.get(j['kind'], j['kind'])} · {run_label(j['status'])}")
        if c1.button("Chạy lại", key=f"rr{j['id']}"):
            do("Đang chạy lại", pipe.resolve_job, j["id"], "rerun", ok="Đã chạy lại.")
        if c2.button("Bỏ", key=f"ab{j['id']}"):
            do("Đang bỏ", pipe.resolve_job, j["id"], "abandon", ok="Đã bỏ tác vụ.")

st.title(names[pid])
if nxt:
    st.caption(f"👉 Bước tiếp theo: **{nxt.title}** — {nxt.hint} (tab {TABS[nxt.tab]})")

t1, t2, t3, t4, t5 = st.tabs([f"{ICON[s.state]} {t}" for s, t in zip(steps, TABS)])

# ================================================================================= 1 · brief & concept
with t1:
    cur = S.current_version(pid, "brief")
    b = cur[1] if cur else {}
    with st.expander("📝 Brief" + (f" (phiên bản {cur[0]})" if cur else " — chưa lưu"), expanded=cur is None):
        with st.form("brief"):
            c1, c2 = st.columns(2)
            bt = c1.text_input("Loại công trình", b.get("building_type", ""), placeholder="VD: tiệm bánh mì")
            space = c2.text_input("Không gian", b.get("space", ""), placeholder="VD: mặt tiền")
            style = c1.text_input("Phong cách", b.get("style", ""), placeholder="VD: ấm, công nghiệp nhẹ")
            brand = c2.text_input("Màu thương hiệu (cách nhau bởi dấu phẩy)", ", ".join(b.get("brand_colors", [])),
                                  placeholder="#c0392b, #f5f5f5")
            mats = c1.text_input("Vật liệu (cách nhau bởi dấu phẩy)", ", ".join(b.get("materials", [])),
                                 placeholder="gỗ sồi, thép sơn đỏ")
            light = c2.text_input("Ánh sáng", b.get("lighting", ""), placeholder="VD: nắng chiều")
            budget = c1.text_input("Ngân sách (không bắt buộc)", b.get("budget", ""))
            keep = st.text_area("Chi tiết bắt buộc giữ nguyên (mỗi dòng một ý)", "\n".join(b.get("must_keep", [])))
            if st.form_submit_button("Lưu brief", type="primary"):
                do("Đang lưu", pipe.save_brief, pid, {
                    "building_type": bt, "space": space, "style": style, "budget": budget, "lighting": light,
                    "brand_colors": split(brand), "materials": split(mats),
                    "must_keep": [x.strip() for x in keep.splitlines() if x.strip()]}, ok="Đã lưu brief.")

    refs = pipe.references(pid)
    with st.expander(f"🖼️ Ảnh tham chiếu ({len(refs)})", expanded=False):
        up = st.file_uploader("Thêm ảnh (mẫu vật liệu, phong cách, hoặc ảnh nét SketchUp của góc chính)",
                              type=["png", "jpg", "jpeg"], accept_multiple_files=True, key="refs")
        roles = {}
        for i, f in enumerate(up or []):
            roles[i] = st.selectbox(f"Vai trò của {f.name}", list(ROLE), format_func=ROLE.get, key=f"role{i}")
        if up and st.button("Thêm ảnh tham chiếu"):
            added = sum(bool(act("Đang thêm " + f.name, pipe.add_reference, pid, f.getvalue(), roles[i], f.name))
                        for i, f in enumerate(up))
            if added:
                flash("ok", f"Đã thêm {added}/{len(up)} ảnh.")
            st.rerun()
        if refs:
            cols = st.columns(6)
            for i, r in enumerate(refs):
                with cols[i % 6]:
                    img(r["id"], ROLE.get(r["role"], r["role"]))
        else:
            st.caption("Chưa có ảnh tham chiếu (không bắt buộc).")

    st.subheader("Hướng thiết kế")
    if cur:
        st.caption("Ràng buộc gốc (áp dụng cho mọi hướng): " + "; ".join(pipe.constraints(pid)))
    else:
        st.caption("Lưu brief trước để AI đề xuất hướng thiết kế.")
    c1, c2 = st.columns([1, 2])
    if c1.button("✨ Đề xuất 3 hướng bằng AI", disabled=not cur, type="primary" if cur else "secondary"):
        do("Đang hỏi mô hình văn bản", pipe.propose_directions, pid, ok="Đã có hướng thiết kế mới.")
    with st.expander("Thêm hướng thủ công (cũng là phương án dự phòng khi API lỗi)"):
        with st.form("manual_dir", clear_on_submit=True):
            n_ = st.text_input("Tên hướng")
            intent = st.text_area("Ý tưởng")
            pal = st.text_input("Bảng màu (cách nhau bởi dấu phẩy)")
            mats_ = st.text_input("Vật liệu theo vị trí (VD: quầy: gỗ sồi; khung: thép đỏ)")
            lt = st.text_input("Ánh sáng")
            if st.form_submit_button("Thêm hướng"):
                if not n_.strip():
                    flash("error", "Cần đặt tên cho hướng thiết kế.")
                    st.rerun()
                do("Đang thêm", pipe.add_manual_direction, pid, {
                    "name": n_, "intent": intent, "palette": split(pal) or ["#ccc"],
                    "materials": [{"location": x.split(":")[0].strip(), "material": x.split(":")[-1].strip()}
                                  for x in mats_.split(";") if x.strip()],
                    "surfaces": [], "lighting": lt, "assumptions": [], "open_questions": []}, ok="Đã thêm hướng.")
    directions = pipe.directions(pid)
    dname = {d["id"]: json.loads(d["data"])["name"] for d in directions}
    if not directions and cur:
        st.info("Chưa có hướng nào. Bấm '✨ Đề xuất 3 hướng bằng AI' hoặc thêm thủ công.")
    picked = []
    for d in directions:
        data = json.loads(d["data"])
        with st.container(border=True):
            c1, c2 = st.columns([1, 8])
            if c1.checkbox("Chọn", key=f"sel{d['id']}"):
                picked.append(d["id"])
            with c2:
                st.markdown(f"**{data['name']}** · _{SOURCE.get(d['source'], d['source'])}_  \n{data['intent']}")
                st.caption(f"Bảng màu {', '.join(data['palette'])} · ánh sáng: {data['lighting']}")
                st.caption("Vật liệu: " + ("; ".join(f"{m['location']}: {m['material']}" for m in data["materials"])
                                           or "—"))
                if data["assumptions"] or data["open_questions"]:
                    st.caption("Giả định: " + ("; ".join(data["assumptions"]) or "—") + " · Câu hỏi mở: "
                               + ("; ".join(data["open_questions"]) or "—"))
                with st.popover("Sửa ý tưởng"):
                    new_intent = st.text_area("Ý tưởng", data["intent"], key=f"int{d['id']}")
                    if st.button("Lưu", key=f"sv{d['id']}", disabled=new_intent == data["intent"]):
                        do("Đang lưu", pipe.update_direction, d["id"], {**data, "intent": new_intent},
                           ok="Đã lưu ý tưởng.")
    if directions:
        if not picked:
            st.caption("Tick 'Chọn' ở 1 đến 3 hướng để tạo ảnh concept.")
        elif len(picked) > 3:
            st.error("Chỉ chọn tối đa 3 hướng.")
        else:
            n_calls = pipe.generation_count(picked)
            if st.button(f"🎨 Tạo ảnh concept ({n_calls} lần gọi tạo ảnh)", type="primary"):
                do(f"Đang tạo {n_calls} ảnh concept", pipe.generate_concepts, pid, picked, ok="Đã tạo concept.")

    st.subheader("Bảng vật liệu")
    mcur = S.current_version(pid, "material")
    st.caption("Mã vùng → vật liệu. Cần lưu trước khi duyệt concept; đổi bảng sẽ làm concept đã duyệt lỗi thời."
               + (f" Phiên bản hiện tại: {mcur[0]}." if mcur else " :orange[Chưa lưu.]"))
    rows = [{"zone": k, "material": v} for k, v in (mcur[1] if mcur else {}).items()] or [{"zone": "", "material": ""}]
    edited = st.data_editor(rows, num_rows="dynamic", key="mat_editor", width="stretch",
                            column_config={"zone": st.column_config.TextColumn("Mã vùng"),
                                           "material": st.column_config.TextColumn("Vật liệu")})
    if st.button("Lưu bảng vật liệu"):
        do("Đang lưu", pipe.set_materials, pid, {r["zone"]: r["material"] for r in edited if r.get("zone")},
           ok="Đã lưu bảng vật liệu.")

    st.subheader("Concept")
    with st.expander("Nhập ảnh concept có sẵn"):
        up2 = st.file_uploader("Ảnh concept", type=["png", "jpg", "jpeg"], key="impc")
        if up2 and st.button("Nhập concept"):
            do("Đang nhập", pipe.import_concept, pid, up2.getvalue(), up2.name, ok="Đã nhập concept.")
    concepts = pipe.artifacts(pid, "concept")

    def concept_label(a) -> str:
        base = dname.get(a["direction_id"], "Concept nhập") if a["direction_id"] else "Concept nhập"
        return base + (" (bản sửa)" if a["parent_id"] else "")

    if not concepts:
        st.info("Chưa có concept. Chọn hướng thiết kế ở trên rồi bấm '🎨 Tạo ảnh concept', hoặc nhập ảnh có sẵn.")
    cols = st.columns(3)
    for i, a in enumerate(concepts):
        with cols[i % 3], st.container(border=True):
            st.markdown(f"**{concept_label(a)}**")
            img(a["image_id"])
            st.markdown(badges(a))
            review_buttons(a, "c", a["run_status"] in ("done", "imported"))
            if a["image_id"]:
                with st.popover("✏️ Sửa concept bằng AI"):
                    ins = st.text_input("Yêu cầu sửa", key=f"ei{a['id']}", placeholder="VD: đổi quầy sang gỗ óc chó")
                    if st.button("Áp dụng", key=f"ae{a['id']}", disabled=not ins):
                        do("Đang sửa", pipe.edit_concept, a["id"], ins, ok="Đã tạo bản sửa.")
    done = [a for a in concepts if a["image_id"]]
    if len(done) >= 2:
        st.subheader("So sánh song song")
        labels = {a["id"]: f"{concept_label(a)} · {a['id'][-6:]}" for a in done}
        pair = st.multiselect("Chọn 2–3 concept để so sánh", list(labels), format_func=labels.get, max_selections=3)
        for col, aid in zip(st.columns(max(1, len(pair))), pair):
            with col:
                img(pipe.artifact(aid)["image_id"], labels[aid])

# ================================================================================= 2 · cameras
with t2:
    st.caption("Mỗi góc camera là một ảnh nét xuất từ SketchUp. Góc chính (★) được render trước; mẫu vật liệu cắt từ "
               "góc chính sẽ giúp các góc khác đồng bộ.")
    with st.expander(f"Phiên bản thiết kế (hiện tại: {design['code']})"):
        st.caption("Tạo phiên bản mới khi mô hình SketchUp thay đổi. Mọi góc sẽ cần nhập lại ảnh nét.")
        c1, c2 = st.columns([3, 1])
        code = c1.text_input("Mã phiên bản mới", key="newdesign", placeholder="VD: v2")
        if c2.button("Tạo phiên bản") and code.strip():
            do("Đang tạo", pipe.new_design_version, pid, code.strip(), ok=f"Đã tạo phiên bản {code.strip()}.")
    views = pipe.views(pid)
    with st.expander("➕ Thêm góc camera", expanded=not views):
        with st.form("addview", clear_on_submit=True):
            vf = st.file_uploader("Ảnh nét (PNG/JPG) xuất từ một camera SketchUp", type=["png", "jpg", "jpeg"])
            c1, c2 = st.columns(2)
            vname = c1.text_input("Tên góc (VD: front, left, right)")
            vgroup = c2.text_input("Nhóm ánh sáng", "default",
                                   help="Các góc cùng nhóm dùng chung cấu hình ánh sáng khi hậu kỳ")
            vprimary = st.checkbox("Góc chính ★", value=not any(v["is_primary"] for v in views))
            vcanvas = st.checkbox("Đệm thành khung vuông 1024 (khung gốc được khôi phục sau)")
            if st.form_submit_button("Thêm / thay góc", type="primary"):
                if not vf or not vname.strip():
                    flash("error", "Cần chọn ảnh nét và nhập tên góc.")
                    st.rerun()
                do("Đang nhập", pipe.add_view, pid, vname.strip(), vf.getvalue(), primary=vprimary,
                   light_group=vgroup.strip() or "default", canvas=(1024, 1024) if vcanvas else None,
                   ok=f"Đã thêm góc '{vname.strip()}'.")
    if not views:
        st.info("Chưa có góc camera. Thêm ảnh nét xuất từ SketchUp ở trên (xem docs/huong-dan-xuat-sketchup.md).")
    for v in views:
        title = v["name"] + (" ★ chính" if v["is_primary"] else "") + f" · nhóm sáng `{v['light_group']}`"
        if v["stale"]:
            title += f"  ⚠ {translate(v['stale_reason'] or '')}"
        if not v["requested"]:
            title += " · không xuất"
        with st.expander(title, expanded=bool(v["stale"])):
            c1, c2 = st.columns([2, 3])
            with c1:
                if v["lineart_image_id"]:
                    img(v["lineart_image_id"])
                else:
                    st.warning("Góc này chưa có ảnh nét.")
                rp = st.file_uploader("Thay ảnh nét", type=["png", "jpg", "jpeg"], key=f"rl{v['id']}")
                if rp and st.button("Thay", key=f"rlb{v['id']}"):
                    do("Đang thay", pipe.replace_lineart, v["id"], rp.getvalue(), ok="Đã thay ảnh nét.")
                st.checkbox("Có trong bộ xuất", bool(v["requested"]), key=f"rq{v['id']}",
                            on_change=lambda vid=v["id"]: pipe.set_requested(vid, st.session_state[f"rq{vid}"]))
            with c2:
                st.caption("Bề mặt / vật thể của góc này. Khung x0 y0 x1 y1 theo tỉ lệ 0..1. Tick 'Dùng chung' cho "
                           "chi tiết xuất hiện ở nhiều góc để duyệt chung ở tab 4.")
                regs = [{"code": r["code"], "name": r["name"], "material": r["material"], "color": r["color"],
                         "finish": r["finish"], "visibility": r["visibility"],
                         **dict(zip(("x0", "y0", "x1", "y1"), json.loads(r["box"]) if r["box"] else [None] * 4)),
                         "shared": bool(r["shared"])} for r in pipe.regions(v["id"])]
                ed = st.data_editor(
                    regs or [{"code": "", "visibility": "clear"}], num_rows="dynamic", key=f"reg{v['id']}",
                    width="stretch",
                    column_config={
                        "code": st.column_config.TextColumn("Mã"), "name": st.column_config.TextColumn("Tên"),
                        "material": st.column_config.TextColumn("Vật liệu"),
                        "color": st.column_config.TextColumn("Màu"),
                        "finish": st.column_config.TextColumn("Bề mặt hoàn thiện"),
                        "visibility": st.column_config.SelectboxColumn(
                            "Hiển thị", options=["clear", "partial", "out"],
                            help="clear = rõ, partial = một phần, out = ngoài khung"),
                        "x0": st.column_config.NumberColumn("x0", min_value=0.0, max_value=1.0),
                        "y0": st.column_config.NumberColumn("y0", min_value=0.0, max_value=1.0),
                        "x1": st.column_config.NumberColumn("x1", min_value=0.0, max_value=1.0),
                        "y1": st.column_config.NumberColumn("y1", min_value=0.0, max_value=1.0),
                        "shared": st.column_config.CheckboxColumn("Dùng chung")})
                if st.button("Lưu bề mặt", key=f"sr{v['id']}"):
                    rows = []
                    for r in ed:
                        if not r.get("code"):
                            continue
                        box = [r.get(k) for k in ("x0", "y0", "x1", "y1")]
                        rows.append({**r, "box": box if all(x is not None for x in box) else None})
                    do("Đang lưu", pipe.set_regions, v["id"], rows, ok="Đã lưu bề mặt.")

# ================================================================================= 3 · render
with t3:
    concept = pipe.approved_concept(pid)
    views = pipe.views(pid)
    if concept is None:
        st.warning("Cần duyệt một concept (tab 1) trước khi render các góc.")
    else:
        c1, c2 = st.columns([1, 3])
        with c1:
            img(concept["image_id"], "Concept đã duyệt", width="stretch")
        with c2:
            if concept["stale"]:
                st.error(f"Concept đã lỗi thời: {translate(concept['stale_reason'] or '')}. Hãy duyệt lại ở tab 1.")
            plan, why = pipe.render_plan(pid)
            vname = {v["id"]: v["name"] for v in views}
            if why == "primary_waiting":
                st.info("Render góc chính đang chạy hoặc chờ duyệt. Duyệt nó (bên dưới), cắt mẫu vật liệu, rồi render "
                        "các góc còn lại.")
            elif why == "primary_first":
                st.info("Render tất cả sẽ chạy **góc chính trước**. Sau khi duyệt render góc chính, bấm 'Cắt mẫu vật "
                        "liệu' rồi bấm lại để render các góc còn lại cho đồng bộ.")
            elif why == "no_crops":
                st.warning("Chưa có mẫu vật liệu cắt từ góc chính: các góc phụ sẽ chỉ dựa vào concept và mẫu rời.")
            if plan:
                label = f"▶ Render tất cả ({len(plan)} lần gọi: {', '.join(vname[x] for x in plan)})"
            else:
                label = "▶ Render tất cả"
            if st.button(label, type="primary", disabled=not plan or bool(concept["stale"])):
                with st.status("Đang render…", expanded=True) as status:
                    good = 0
                    for i, vid in enumerate(plan, 1):
                        st.write(f"{i}/{len(plan)} · {vname[vid]}")
                        aid = act("Đang render " + vname[vid], pipe.render_view, vid)
                        good += bool(aid) and pipe.artifact(aid)["run_status"] == "done"
                    status.update(label="Render xong", state="complete")
                if good:
                    flash("ok", f"Đã render {good}/{len(plan)} góc.")
                if good < len(plan):
                    flash("error", f"{len(plan) - good} góc render lỗi: xem thẻ ảnh bên dưới và bấm 'Chạy lại'.")
                st.rerun()
            if not plan and views:
                st.caption("Không còn góc nào cần render (mọi góc được chọn đã có render đã duyệt).")
    if not views:
        st.info("Chưa có góc camera. Thêm ở tab 2.")

    codes = sorted({r["code"] for v in views for r in pipe.regions(v["id"])})
    crops = pipe.crops(pid)
    with st.expander(f"Mẫu vật liệu ({len(crops)} mẫu hợp lệ) · thêm mẫu cho vùng bị che"):
        if codes:
            c1, c2, c3 = st.columns([1, 2, 1])
            scode = c1.selectbox("Mã bề mặt", codes)
            sf = c2.file_uploader("Mẫu rời đã duyệt", type=["png", "jpg", "jpeg"], key="loose")
            if sf and c3.button("Thêm mẫu"):
                do("Đang thêm", pipe.add_loose_sample, pid, scode, sf.getvalue(), ok="Đã thêm mẫu.")
        else:
            st.caption("Khai báo bề mặt ở tab 2 trước.")
    if views:
        cols = st.columns(len(views))
        for col, v in zip(cols, views):
            with col:
                st.markdown(f"### {v['name']}" + (" ★" if v["is_primary"] else ""))
                if v["stale"]:
                    st.warning(translate(v["stale_reason"] or ""))
                use_crops = st.checkbox("Dùng mẫu vật liệu", True, key=f"uc{v['id']}", disabled=bool(v["is_primary"]),
                                        help="Góc chính không dùng mẫu cắt (mẫu được cắt từ chính nó)")
                if st.button("Render góc này", key=f"rv{v['id']}",
                             disabled=concept is None or not v["lineart_image_id"], width="stretch"):
                    do("Đang render " + v["name"], pipe.render_view, v["id"],
                       use_crops=use_crops and not v["is_primary"], ok=f"Đã render '{v['name']}'.")
                arts = list(reversed(pipe.artifacts(pid, "render", v["id"])))
                if not arts:
                    st.caption("Chưa có render.")
                for a in arts:
                    with st.container(border=True):
                        if a["image_id"]:
                            op = st.slider("Chồng nét để kiểm tra hình học", 0.0, 1.0, 0.0, 0.05, key=f"op{a['id']}")
                            base = load_image(S.image_bytes(a["image_id"]), max_bytes=10**9, max_side=10**5)
                            st.image(lineart_overlay(base, pipe.lineart(v["id"]), op) if op else base)
                        st.markdown(badges(a))
                        review_buttons(a, "r", a["run_status"] == "done")
                        if v["is_primary"] and a["review_status"] == "approved" and not a["stale"]:
                            if st.button("✂ Cắt mẫu vật liệu", key=f"cs{a['id']}", width="stretch"):
                                do("Đang cắt", pipe.crop_samples, a["id"], ok="Đã cắt mẫu vật liệu.")

# ================================================================================= 4 · post & review
with t4:
    views = pipe.views(pid)
    st.caption("Hậu kỳ chỉnh ánh sáng theo nhóm cho các render đã duyệt, rồi duyệt chung các chi tiết dùng chung.")
    groups = sorted({v["light_group"] for v in views})
    if not groups:
        st.info("Chưa có góc camera. Thêm ở tab 2.")
    for g in groups:
        lc = S.current_version(pid, f"light:{g}")
        ready = [v["name"] for v in views if v["light_group"] == g and v["requested"] and pipe.final_render(v["id"])]
        with st.container(border=True):
            st.markdown(f"#### Nhóm ánh sáng `{g}`" + (f" (phiên bản {lc[0]})" if lc else " :orange[(chưa cấu hình)]"))
            txt = st.text_area("Cấu hình ánh sáng (JSON: time, warmth, direction…)",
                               json.dumps(lc[1] if lc else {"time": "17:00", "warmth": "warm"}, ensure_ascii=False),
                               key=f"lt{g}")
            c1, c2 = st.columns(2)
            if c1.button("Lưu ánh sáng", key=f"sl{g}"):
                try:
                    cfg_ = json.loads(txt)
                    if not isinstance(cfg_, dict):
                        raise ValueError
                except ValueError:
                    flash("error", 'Cấu hình ánh sáng phải là một đối tượng JSON, VD: {"time": "17:00"}.')
                else:
                    act("Đang lưu", pipe.set_light, pid, g, cfg_, ok=f"Đã lưu ánh sáng nhóm '{g}'.")
                st.rerun()
            label = f"Hậu kỳ {len(ready)} render đã duyệt" if ready else "Hậu kỳ render đã duyệt"
            if c2.button(label, key=f"pg{g}", disabled=lc is None or not ready, type="primary"):
                do("Đang hậu kỳ", pipe.postprocess_group, pid, g, ok="Đã hậu kỳ.")
            if lc is None:
                st.caption("Lưu cấu hình ánh sáng trước khi hậu kỳ.")
            elif not ready:
                st.caption("Chưa có render đã duyệt trong nhóm này (tab 3).")
    if views:
        cols = st.columns(len(views))
        for col, v in zip(cols, views):
            with col:
                st.markdown(f"### {v['name']}")
                fr = pipe.final_render(v["id"])
                if fr:
                    img(fr["image_id"], "Render đã duyệt")
                else:
                    st.caption("Chưa có render đã duyệt.")
                for a in reversed(pipe.artifacts(pid, "post", v["id"])):
                    with st.container(border=True):
                        img(a["image_id"], "Sau hậu kỳ")
                        st.markdown(badges(a))
                        review_buttons(a, "p", a["run_status"] == "done")
                if fr and st.checkbox("Nếu hậu kỳ lỗi, xuất render đã duyệt thay thế", bool(v["use_render_fallback"]),
                                      key=f"fb{v['id']}"):
                    if not v["use_render_fallback"]:
                        do("Đang lưu", pipe.set_render_fallback, v["id"], True)
                elif v["use_render_fallback"]:
                    do("Đang lưu", pipe.set_render_fallback, v["id"], False)
    st.subheader("Duyệt chung chi tiết dùng chung")
    shared = pipe.shared_detail_codes(pid)
    if not shared:
        st.caption("Không có chi tiết nào được đánh dấu dùng chung ở 2 góc trở lên (đánh dấu 'Dùng chung' ở tab 2). "
                   "Vẫn cần bấm duyệt bộ ảnh để xác nhận cả bộ.")
    ok = [c for c in shared if st.checkbox(f"{c} đồng nhất giữa các góc", key=f"jr{c}")]
    if st.button("✅ Duyệt cả bộ", type="primary", disabled=len(ok) < len(shared)):
        do("Đang lưu", pipe.approve_joint, pid, ok, ok="Đã duyệt cả bộ.")
    if len(ok) < len(shared):
        st.caption(f"Tick xác nhận {len(shared) - len(ok)} chi tiết còn lại để duyệt.")

# ================================================================================= 5 · export
with t5:
    blockers = pipe.export_blockers(pid)
    if blockers:
        st.error("Chưa thể xuất (blocked). Cần xử lý:\n" + "\n".join(f"- {with_tab(r)}" for r in blockers))
    else:
        st.success("Bộ ảnh đã đầy đủ, đúng phiên bản và đã duyệt. Có thể xuất.")
    c1, c2 = st.columns([3, 1])
    name = c1.text_input("Tên bộ ảnh", "final")
    c2.write("")
    if c2.button("📦 Xuất ZIP", disabled=bool(blockers) or not name.strip(), type="primary", width="stretch"):
        do("Đang xuất", pipe.export, pid, name.strip(), ok="Đã xuất. Tải về ở mục Lịch sử bên dưới.")
    st.subheader("Lịch sử xuất")
    exports = pipe.exports(pid)
    if not exports:
        st.caption("Chưa có lần xuất nào.")
    for e in exports:
        m = json.loads(e["manifest"])
        with st.container(border=True):
            c1, c2, c3 = st.columns([4, 1, 1])
            c1.markdown(f"**{e['name']}** · {e['created_at']}  \nThiết kế {m['design_version']['code']} · "
                        f"{len(m['views'])} góc · {len(m['approved_image_ids'])} ảnh đã duyệt")
            c2.download_button("⬇ Tải ZIP", pipe.export_zip(e["id"]), f"{e['name']}_{e['id']}.zip", key=f"dl{e['id']}",
                               width="stretch")
            if c3.button("Tạo lại", key=f"rb{e['id']}", help="Dựng lại ZIP từ đúng các ảnh của lần xuất này",
                         width="stretch"):
                do("Đang dựng lại", pipe.reexport, e["id"], ok="Đã dựng lại bộ xuất.")
