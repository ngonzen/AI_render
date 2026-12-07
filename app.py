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
st.html("""<style>
[data-testid="stMainBlockContainer"] {padding-top: 2.5rem; padding-bottom: 2rem}
[data-testid="stSidebarUserContent"] {padding-top: 1rem}
h1 {font-size: 1.7rem !important; padding: 0 0 .25rem 0 !important}
h4 {font-size: 1rem !important; padding: .25rem 0 0 0 !important}
</style>""")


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
        parts.append(f":orange[⚠ {translate(a['stale_reason'] or '')}]")
    out = " · ".join(parts)
    if a["error"]:
        out += f"  \n:red[{translate(a['error'])}]"
    return out


def review_buttons(a, prefix: str, approvable: bool, retry: bool = True) -> None:
    """Approve / reject / retry / keep-stale row shared by concept, render and post cards.
    One column per visible button, so labels are never truncated in narrow cards."""
    approved = a["review_status"] == "approved" and not a["stale"]
    show_retry = retry and a["run_status"] == "failed"
    show_keep = bool(a["stale"] and a["image_id"])
    cols = iter(st.columns(2 + show_retry + show_keep, gap="small"))
    if approved:
        next(cols).button("✓ Đã duyệt", key=f"a{prefix}{a['id']}", disabled=True, width="stretch")
    elif next(cols).button("Duyệt", key=f"a{prefix}{a['id']}", type="primary", disabled=not approvable,
                           width="stretch"):
        do("Đang duyệt", pipe.approve, a["id"], ok="Đã duyệt.")
    if next(cols).button("Loại", key=f"r{prefix}{a['id']}", disabled=a["review_status"] == "rejected",
                         width="stretch"):
        do("Đang loại", pipe.reject, a["id"], ok="Đã loại.")
    if show_retry and next(cols).button("Chạy lại", key=f"t{prefix}{a['id']}", width="stretch"):
        do("Đang chạy lại", pipe.retry, a["id"], ok="Đã chạy lại.")
    if show_keep and next(cols).button("Giữ", key=f"k{prefix}{a['id']}", help="Bỏ cờ lỗi thời",
                                       width="stretch"):
        do("Đang lưu", pipe.accept_stale, a["id"], ok="Đã giữ ảnh.")


def split(text: str) -> list[str]:
    return [x.strip() for x in text.split(",") if x.strip()]


# ------------------------------------------------------------------------------------------ sidebar
st.sidebar.title("🏗️ Render AI")
if pipe.p.live:
    st.sidebar.caption(":green[● LIVE] API thật, có tính phí")
else:
    st.sidebar.caption(":orange[● OFFLINE] giả lập, không gọi API")

projects = S.list_projects()
names = {p["id"]: p["name"] for p in projects}
pid = st.sidebar.selectbox("Dự án", list(names), format_func=names.get, label_visibility="collapsed") if names else None
with st.sidebar.popover("＋ Dự án mới", width="stretch"), st.form("new_project", clear_on_submit=True, border=False):
    new_name = st.text_input("Tên dự án", placeholder="VD: Tiệm bánh mì Q1")
    if st.form_submit_button("Tạo", type="primary"):
        if new_name.strip():
            act("Đang tạo", pipe.create_project, new_name.strip(), ok=f"Đã tạo '{new_name.strip()}'.")
        else:
            flash("error", "Nhập tên dự án.")
        st.rerun()

show_flash()
if not pid:
    st.title("Render AI")
    st.info("Tạo dự án đầu tiên ở thanh bên (＋ Dự án mới).", icon="👈")
    st.caption("Brief, concept → ảnh nét camera → render → hậu kỳ, duyệt → xuất ZIP")
    st.stop()

design = pipe.current_design(pid)
steps = workflow(pipe, pid)
st.sidebar.markdown("  \n".join(f"{ICON[s.state]} {s.title}" for s in steps))
st.sidebar.caption(f"Thiết kế **{design['code']}** (#{design['n']})")
nxt = next_step(steps)

pending = pipe.pending_decisions(pid)
if pending:
    st.sidebar.error(f"{len(pending)} tác vụ chưa rõ kết quả. Chạy lại có thể tính phí lần nữa.")
    for j in pending:
        c1, c2 = st.sidebar.columns(2)
        c1.caption(f"{JOB_KIND.get(j['kind'], j['kind'])} · {run_label(j['status'])}")
        if c1.button("Chạy lại", key=f"rr{j['id']}"):
            do("Đang chạy lại", pipe.resolve_job, j["id"], "rerun", ok="Đã chạy lại.")
        if c2.button("Bỏ", key=f"ab{j['id']}"):
            do("Đang bỏ", pipe.resolve_job, j["id"], "abandon", ok="Đã bỏ tác vụ.")

st.title(names[pid])
st.caption(f"👉 Bước tiếp theo: **{nxt.hint}** (tab {TABS[nxt.tab]})" if nxt else "✅ Đã xuất bộ ảnh.")

t1, t2, t3, t4, t5 = st.tabs([f"{ICON[s.state]} {t}" for s, t in zip(steps, TABS)])

# ================================================================================= 1 · brief & concept
with t1:
    cur = S.current_version(pid, "brief")
    b = cur[1] if cur else {}
    refs = pipe.references(pid)
    mcur = S.current_version(pid, "material")
    c1, c2, c3 = st.columns(3)
    with c1.expander("📝 Brief" + (f" · v{cur[0]}" if cur else " · :orange[chưa lưu]"), expanded=cur is None):
        with st.form("brief", border=False):
            bt = st.text_input("Công trình", b.get("building_type", ""), placeholder="tiệm bánh mì")
            space = st.text_input("Không gian", b.get("space", ""), placeholder="mặt tiền")
            style = st.text_input("Phong cách", b.get("style", ""), placeholder="ấm, công nghiệp nhẹ")
            brand = st.text_input("Màu thương hiệu", ", ".join(b.get("brand_colors", [])),
                                  placeholder="#c0392b, #f5f5f5")
            mats = st.text_input("Vật liệu", ", ".join(b.get("materials", [])), placeholder="gỗ sồi, thép đỏ")
            light = st.text_input("Ánh sáng", b.get("lighting", ""), placeholder="nắng chiều")
            budget = st.text_input("Ngân sách", b.get("budget", ""), placeholder="không bắt buộc")
            keep = st.text_area("Giữ nguyên (mỗi dòng một ý)", "\n".join(b.get("must_keep", [])), height=90)
            if st.form_submit_button("Lưu brief", type="primary"):
                do("Đang lưu", pipe.save_brief, pid, {
                    "building_type": bt, "space": space, "style": style, "budget": budget, "lighting": light,
                    "brand_colors": split(brand), "materials": split(mats),
                    "must_keep": [x.strip() for x in keep.splitlines() if x.strip()]}, ok="Đã lưu brief.")

    with c2.expander("🧱 Bảng vật liệu" + (f" · v{mcur[0]}" if mcur else " · :orange[chưa lưu]"),
                     expanded=bool(cur) and mcur is None):
        rows = [{"zone": k, "material": v} for k, v in (mcur[1] if mcur else {}).items()] or [{"zone": "",
                                                                                                "material": ""}]
        edited = st.data_editor(rows, num_rows="dynamic", key="mat_editor", width="stretch",
                                column_config={"zone": st.column_config.TextColumn("Mã vùng"),
                                               "material": st.column_config.TextColumn("Vật liệu")})
        if st.button("Lưu bảng", help="Cần trước khi duyệt concept; đổi bảng làm concept đã duyệt lỗi thời"):
            do("Đang lưu", pipe.set_materials, pid, {r["zone"]: r["material"] for r in edited if r.get("zone")},
               ok="Đã lưu bảng vật liệu.")

    with c3.expander(f"🖼️ Tham chiếu ({len(refs)})"):
        up = st.file_uploader("Thêm ảnh", type=["png", "jpg", "jpeg"], accept_multiple_files=True, key="refs")
        roles = {}
        for i, f in enumerate(up or []):
            roles[i] = st.selectbox(f"Vai trò: {f.name}", list(ROLE), format_func=ROLE.get, key=f"role{i}")
        if up and st.button("Thêm"):
            added = sum(bool(act("Đang thêm " + f.name, pipe.add_reference, pid, f.getvalue(), roles[i], f.name))
                        for i, f in enumerate(up))
            if added:
                flash("ok", f"Đã thêm {added}/{len(up)} ảnh.")
            st.rerun()
        if refs:
            cols = st.columns(3)
            for i, r in enumerate(refs):
                with cols[i % 3]:
                    img(r["id"], ROLE.get(r["role"], r["role"]))

    st.markdown("#### Hướng thiết kế")
    c1, c2, c3 = st.columns([2, 1.3, 5], vertical_alignment="center")
    if c1.button("✨ Đề xuất 3 hướng", disabled=not cur, type="primary" if cur else "secondary", width="stretch"):
        do("Đang hỏi mô hình văn bản", pipe.propose_directions, pid, ok="Đã có hướng thiết kế mới.")
    with c2.popover("＋ Thủ công", width="stretch"), st.form("manual_dir", clear_on_submit=True, border=False):
        n_ = st.text_input("Tên hướng")
        intent = st.text_area("Ý tưởng", height=80)
        pal = st.text_input("Bảng màu", placeholder="#c0392b, #fff")
        mats_ = st.text_input("Vật liệu", placeholder="quầy: gỗ sồi; khung: thép đỏ")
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
    c3.caption(("Ràng buộc: " + "; ".join(pipe.constraints(pid))) if cur else "Lưu brief trước.")
    directions = pipe.directions(pid)
    dname = {d["id"]: json.loads(d["data"])["name"] for d in directions}
    picked = []
    for start in range(0, len(directions), 3):
        for col, d in zip(st.columns(3), directions[start:start + 3]):
            data = json.loads(d["data"])
            with col, st.container(border=True):
                if st.checkbox(f"**{data['name']}** · _{SOURCE.get(d['source'], d['source'])}_", key=f"sel{d['id']}"):
                    picked.append(d["id"])
                mat_txt = "; ".join(f"{m['location']}: {m['material']}" for m in data["materials"]) or "—"
                extra = ""
                if data["assumptions"] or data["open_questions"]:
                    extra = ("  \nGiả định: " + ("; ".join(data["assumptions"]) or "—") + " · Hỏi: "
                             + ("; ".join(data["open_questions"]) or "—"))
                st.caption(f"{data['intent']}  \n🎨 {', '.join(data['palette'])}  \n💡 {data['lighting']} · 🧱 {mat_txt}{extra}")
                with st.popover("Sửa"):
                    new_intent = st.text_area("Ý tưởng", data["intent"], key=f"int{d['id']}")
                    if st.button("Lưu", key=f"sv{d['id']}", disabled=new_intent == data["intent"]):
                        do("Đang lưu", pipe.update_direction, d["id"], {**data, "intent": new_intent},
                           ok="Đã lưu ý tưởng.")
    if directions:
        if len(picked) > 3:
            st.error("Chọn tối đa 3 hướng.")
        else:
            n_calls = pipe.generation_count(picked) if picked else 0
            label = f"🎨 Tạo concept ({n_calls} ảnh)" if picked else "🎨 Tạo concept (chọn 1–3 hướng)"
            if st.button(label, type="primary", disabled=not picked):
                do(f"Đang tạo {n_calls} ảnh concept", pipe.generate_concepts, pid, picked, ok="Đã tạo concept.")

    concepts = pipe.artifacts(pid, "concept")
    done = [a for a in concepts if a["image_id"]]
    c1, c2, c3 = st.columns([5, 1.3, 1.3], vertical_alignment="center")
    c1.markdown("#### Concept")
    with c2.popover("⬆ Nhập ảnh", width="stretch"):
        up2 = st.file_uploader("Ảnh concept", type=["png", "jpg", "jpeg"], key="impc")
        if up2 and st.button("Nhập concept"):
            do("Đang nhập", pipe.import_concept, pid, up2.getvalue(), up2.name, ok="Đã nhập concept.")

    def concept_label(a) -> str:
        base = dname.get(a["direction_id"], "Concept nhập") if a["direction_id"] else "Concept nhập"
        return base + (" (bản sửa)" if a["parent_id"] else "")

    pair = []
    if len(done) >= 2:
        labels = {a["id"]: f"{concept_label(a)} · {a['id'][-6:]}" for a in done}
        with c3.popover("⇆ So sánh", width="stretch"):
            pair = st.multiselect("Chọn 2–3 concept", list(labels), format_func=labels.get, max_selections=3)
    if not concepts:
        st.caption("Chưa có concept.")
    for start in range(0, len(concepts), 3):
        for col, a in zip(st.columns(3), concepts[start:start + 3]):
            with col, st.container(border=True):
                st.markdown(f"**{concept_label(a)}**")
                img(a["image_id"])
                st.markdown(badges(a))
                review_buttons(a, "c", a["run_status"] in ("done", "imported"))
                if a["image_id"]:
                    with st.popover("✏️ Sửa bằng AI", width="stretch"):
                        ins = st.text_input("Yêu cầu sửa", key=f"ei{a['id']}", placeholder="đổi quầy sang gỗ óc chó")
                        if st.button("Áp dụng", key=f"ae{a['id']}", disabled=not ins):
                            do("Đang sửa", pipe.edit_concept, a["id"], ins, ok="Đã tạo bản sửa.")
    if pair:
        for col, aid in zip(st.columns(len(pair)), pair):
            with col:
                img(pipe.artifact(aid)["image_id"], labels[aid])

# ================================================================================= 2 · cameras
with t2:
    views = pipe.views(pid)
    c1, c2, c3 = st.columns([1.3, 1.6, 5], vertical_alignment="center")
    with c1.popover("➕ Thêm góc", width="stretch", type="primary" if not views else "secondary"), \
            st.form("addview", clear_on_submit=True, border=False):
        vf = st.file_uploader("Ảnh nét SketchUp", type=["png", "jpg", "jpeg"])
        vname = st.text_input("Tên góc", placeholder="front, left, right")
        vgroup = st.text_input("Nhóm sáng", "default", help="Các góc cùng nhóm dùng chung ánh sáng khi hậu kỳ")
        vprimary = st.checkbox("Góc chính ★", value=not any(v["is_primary"] for v in views))
        vcanvas = st.checkbox("Đệm khung vuông 1024", help="Khung gốc được khôi phục sau")
        if st.form_submit_button("Thêm / thay góc", type="primary"):
            if not vf or not vname.strip():
                flash("error", "Cần chọn ảnh nét và nhập tên góc.")
                st.rerun()
            do("Đang nhập", pipe.add_view, pid, vname.strip(), vf.getvalue(), primary=vprimary,
               light_group=vgroup.strip() or "default", canvas=(1024, 1024) if vcanvas else None,
               ok=f"Đã thêm góc '{vname.strip()}'.")
    with c2.popover(f"🔖 Thiết kế {design['code']}", width="stretch"):
        st.caption("Khi mô hình SketchUp đổi. Mọi góc phải nhập lại ảnh nét.")
        code = st.text_input("Mã phiên bản mới", key="newdesign", placeholder="v2")
        if st.button("Tạo phiên bản") and code.strip():
            do("Đang tạo", pipe.new_design_version, pid, code.strip(), ok=f"Đã tạo phiên bản {code.strip()}.")
    c3.caption("★ góc chính render trước; mẫu cắt từ nó giữ các góc khác đồng bộ.")
    if not views:
        st.info("Chưa có góc camera. Bấm ➕ Thêm góc (xem docs/huong-dan-xuat-sketchup.md).")
    for v in views:
        title = f"**{v['name']}**" + (" ★" if v["is_primary"] else "") + f" · sáng `{v['light_group']}`"
        if v["stale"]:
            title += f" · :orange[⚠ {translate(v['stale_reason'] or '')}]"
        if not v["requested"]:
            title += " · không xuất"
        with st.expander(title, expanded=bool(v["stale"])):
            c1, c2 = st.columns([1, 3])
            with c1:
                if v["lineart_image_id"]:
                    img(v["lineart_image_id"])
                else:
                    st.warning("Chưa có ảnh nét.")
                st.checkbox("Xuất góc này", bool(v["requested"]), key=f"rq{v['id']}",
                            on_change=lambda vid=v["id"]: pipe.set_requested(vid, st.session_state[f"rq{vid}"]))
                with st.popover("Thay ảnh nét", width="stretch"):
                    rp = st.file_uploader("Ảnh nét mới", type=["png", "jpg", "jpeg"], key=f"rl{v['id']}")
                    if rp and st.button("Thay", key=f"rlb{v['id']}"):
                        do("Đang thay", pipe.replace_lineart, v["id"], rp.getvalue(), ok="Đã thay ảnh nét.")
            with c2:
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
                        "finish": st.column_config.TextColumn("Hoàn thiện"),
                        "visibility": st.column_config.SelectboxColumn(
                            "Hiển thị", options=["clear", "partial", "out"],
                            help="clear = rõ, partial = một phần, out = ngoài khung"),
                        "x0": st.column_config.NumberColumn("x0", min_value=0.0, max_value=1.0,
                                                            help="Khung theo tỉ lệ 0..1"),
                        "y0": st.column_config.NumberColumn("y0", min_value=0.0, max_value=1.0),
                        "x1": st.column_config.NumberColumn("x1", min_value=0.0, max_value=1.0),
                        "y1": st.column_config.NumberColumn("y1", min_value=0.0, max_value=1.0),
                        "shared": st.column_config.CheckboxColumn(
                            "Chung", help="Xuất hiện ở nhiều góc: duyệt chung ở tab 4")})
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
    codes = sorted({r["code"] for v in views for r in pipe.regions(v["id"])})
    crops = pipe.crops(pid)

    def loose_samples(where) -> None:
        with where.popover(f"🧩 Mẫu vật liệu ({len(crops)})", width="stretch"):
            if codes:
                scode = st.selectbox("Mã bề mặt", codes)
                sf = st.file_uploader("Mẫu rời đã duyệt (cho vùng bị che)", type=["png", "jpg", "jpeg"],
                                      key="loose")
                if sf and st.button("Thêm mẫu"):
                    do("Đang thêm", pipe.add_loose_sample, pid, scode, sf.getvalue(), ok="Đã thêm mẫu.")
            else:
                st.caption("Khai báo bề mặt ở tab 2 trước.")

    if concept is None:
        c1, c2 = st.columns([5, 1.6], vertical_alignment="center")
        c1.warning("Duyệt một concept (tab 1) trước khi render.")
        loose_samples(c2)
    else:
        c1, c2 = st.columns([1, 5])
        with c1:
            img(concept["image_id"], "Concept đã duyệt", width="stretch")
        with c2:
            if concept["stale"]:
                st.error(f"Concept lỗi thời: {translate(concept['stale_reason'] or '')}. Duyệt lại ở tab 1.")
            plan, why = pipe.render_plan(pid)
            vname = {v["id"]: v["name"] for v in views}
            hint = {"primary_waiting": "Góc chính đang chạy/chờ duyệt: duyệt, cắt mẫu rồi render tiếp.",
                    "primary_first": "Chạy **góc chính trước**; duyệt, cắt mẫu rồi bấm lại cho các góc còn lại.",
                    "no_crops": ":orange[Chưa cắt mẫu từ góc chính: góc phụ chỉ dựa vào concept và mẫu rời.]"
                    }.get(why)
            if not plan and views and not hint:
                hint = "Mọi góc đã có render đã duyệt."
            b1, b2, b3 = st.columns([2, 1.6, 3], vertical_alignment="center")
            label = f"▶ Render tất cả ({', '.join(vname[x] for x in plan)})" if plan else "▶ Render tất cả"
            if b1.button(label, type="primary", disabled=not plan or bool(concept["stale"]), width="stretch"):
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
                    flash("error", f"{len(plan) - good} góc lỗi: bấm 'Chạy lại' ở thẻ ảnh.")
                st.rerun()
            loose_samples(b2)
            if hint:
                b3.caption(hint)
    if not views:
        st.info("Chưa có góc camera. Thêm ở tab 2.")
    if views:
        for col, v in zip(st.columns(len(views)), views):
            with col:
                c1, c2 = st.columns([1, 1], vertical_alignment="center")
                c1.markdown(f"**{v['name']}**" + (" ★" if v["is_primary"] else ""))
                if v["stale"]:
                    st.caption(f":orange[⚠ {translate(v['stale_reason'] or '')}]")
                use_crops = c2.checkbox("Dùng mẫu", True, key=f"uc{v['id']}", disabled=bool(v["is_primary"]),
                                        help="Dùng mẫu cắt từ góc chính (góc chính không dùng)")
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
                            op = st.slider("Chồng nét", 0.0, 1.0, 0.0, 0.05, key=f"op{a['id']}",
                                           help="Phủ ảnh nét lên render để kiểm tra hình học")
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
    groups = sorted({v["light_group"] for v in views})
    if not groups:
        st.info("Chưa có góc camera. Thêm ở tab 2.")
    for g in groups:
        lc = S.current_version(pid, f"light:{g}")
        ready = [v["name"] for v in views if v["light_group"] == g and v["requested"] and pipe.final_render(v["id"])]
        with st.container(border=True):
            c0, c1, c2, c3 = st.columns([1.6, 4, 1.2, 1.6], vertical_alignment="center")
            c0.markdown(f"💡 **`{g}`** " + (f"· v{lc[0]}" if lc else ":orange[· chưa lưu]"))
            txt = c1.text_input("Ánh sáng (JSON)",
                                json.dumps(lc[1] if lc else {"time": "17:00", "warmth": "warm"}, ensure_ascii=False),
                                key=f"lt{g}", label_visibility="collapsed")
            if c2.button("Lưu", key=f"sl{g}", width="stretch", help="JSON: time, warmth, direction…"):
                try:
                    cfg_ = json.loads(txt)
                    if not isinstance(cfg_, dict):
                        raise ValueError
                except ValueError:
                    flash("error", 'Ánh sáng phải là đối tượng JSON, VD: {"time": "17:00"}.')
                else:
                    act("Đang lưu", pipe.set_light, pid, g, cfg_, ok=f"Đã lưu ánh sáng '{g}'.")
                st.rerun()
            label = f"Hậu kỳ {len(ready)} ảnh" if ready else "Hậu kỳ"
            help_ = "Lưu ánh sáng trước" if lc is None else (None if ready else "Chưa có render đã duyệt (tab 3)")
            if c3.button(label, key=f"pg{g}", disabled=lc is None or not ready, type="primary", width="stretch",
                         help=help_):
                do("Đang hậu kỳ", pipe.postprocess_group, pid, g, ok="Đã hậu kỳ.")
    if views:
        for col, v in zip(st.columns(len(views)), views):
            with col:
                fr = pipe.final_render(v["id"])
                c1, c2 = st.columns([1, 2], vertical_alignment="center")
                c1.markdown(f"**{v['name']}**")
                if fr:
                    with c2.popover("Render gốc", width="stretch"):
                        img(fr["image_id"])
                else:
                    c2.caption("Chưa có render duyệt")
                for a in reversed(pipe.artifacts(pid, "post", v["id"])):
                    with st.container(border=True):
                        img(a["image_id"])
                        st.markdown(badges(a))
                        review_buttons(a, "p", a["run_status"] == "done")
                if fr and st.checkbox("Dự phòng: xuất render nếu hậu kỳ lỗi", bool(v["use_render_fallback"]),
                                      key=f"fb{v['id']}"):
                    if not v["use_render_fallback"]:
                        do("Đang lưu", pipe.set_render_fallback, v["id"], True)
                elif v["use_render_fallback"]:
                    do("Đang lưu", pipe.set_render_fallback, v["id"], False)
    st.markdown("#### Duyệt chung")
    shared = pipe.shared_detail_codes(pid)
    ok = []
    if shared:
        st.caption("Xác nhận chi tiết dùng chung đồng nhất giữa các góc:")
        cols = st.columns(min(len(shared), 6))
        for i, c in enumerate(shared):
            if cols[i % len(cols)].checkbox(f"{c} đồng nhất", key=f"jr{c}"):
                ok.append(c)
    else:
        st.caption("Không có chi tiết dùng chung (đánh dấu 'Chung' ở tab 2). Vẫn cần duyệt cả bộ.")
    c1, c2 = st.columns([1.5, 6], vertical_alignment="center")
    if c1.button("✅ Duyệt cả bộ", type="primary", disabled=len(ok) < len(shared), width="stretch"):
        do("Đang lưu", pipe.approve_joint, pid, ok, ok="Đã duyệt cả bộ.")
    if len(ok) < len(shared):
        c2.caption(f"Còn {len(shared) - len(ok)} chi tiết chưa xác nhận.")

# ================================================================================= 5 · export
with t5:
    blockers = pipe.export_blockers(pid)
    if blockers:
        st.error("Chưa thể xuất (blocked):\n" + "\n".join(f"- {with_tab(r)}" for r in blockers))
    else:
        st.success("Bộ ảnh đã đầy đủ và đã duyệt.")
    c1, c2, _ = st.columns([3, 1.2, 3], vertical_alignment="bottom")
    name = c1.text_input("Tên bộ ảnh", "final")
    if c2.button("📦 Xuất ZIP", disabled=bool(blockers) or not name.strip(), type="primary", width="stretch"):
        do("Đang xuất", pipe.export, pid, name.strip(), ok="Đã xuất. Tải ở Lịch sử bên dưới.")
    st.markdown("#### Lịch sử")
    exports = pipe.exports(pid)
    if not exports:
        st.caption("Chưa có lần xuất nào.")
    for e in exports:
        m = json.loads(e["manifest"])
        with st.container(border=True):
            c1, c2, c3 = st.columns([5, 1, 1], vertical_alignment="center")
            c1.markdown(f"**{e['name']}** · {e['created_at'][:16].replace('T', ' ')} · {m['design_version']['code']} · "
                        f"{len(m['views'])} góc · {len(m['approved_image_ids'])} ảnh")
            c2.download_button("⬇ ZIP", pipe.export_zip(e["id"]), f"{e['name']}_{e['id']}.zip", key=f"dl{e['id']}",
                               width="stretch")
            if c3.button("Tạo lại", key=f"rb{e['id']}", help="Dựng lại ZIP từ đúng các ảnh lần xuất này",
                         width="stretch"):
                do("Đang dựng lại", pipe.reexport, e["id"], ok="Đã dựng lại bộ xuất.")
