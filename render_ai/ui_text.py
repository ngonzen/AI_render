"""Vietnamese UI text and workflow guidance. Pure functions, no Streamlit import, so they are unit-tested offline.

The pipeline keeps its English messages (they are also used in logs and tests); the UI translates the known ones
here and falls back to the original text for anything it does not recognise.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

TABS = ["1 · Brief & concept", "2 · Camera", "3 · Render vật liệu", "4 · Hậu kỳ & duyệt", "5 · Xuất & lịch sử"]

RUN_STATUS = {
    "queued": ("Đang chờ", "gray"), "running": ("Đang chạy", "blue"), "done": ("Đã xong", "green"),
    "imported": ("Đã nhập", "green"), "failed": ("Lỗi", "red"), "uncertain": ("Chưa rõ kết quả", "orange"),
    "interrupted": ("Bị gián đoạn", "orange"), "abandoned": ("Đã bỏ", "gray"),
}
REVIEW_STATUS = {"pending": ("Chờ duyệt", "orange"), "approved": ("Đã duyệt", "green"),
                 "rejected": ("Đã loại", "red")}
JOB_KIND = {"concept": "Concept", "render": "Render", "post": "Hậu kỳ", "text": "Đề xuất hướng"}
ROLE = {"sketch": "Ảnh nét SketchUp", "material-sample": "Mẫu vật liệu", "style": "Ảnh phong cách"}
VISIBILITY = {"clear": "rõ", "partial": "một phần", "out": "ngoài khung"}
SOURCE = {"ai": "AI", "manual": "thủ công", "imported": "nhập"}


def run_label(status: str) -> str:
    text, color = RUN_STATUS.get(status, (status, "gray"))
    return f":{color}[{text}]"


def review_label(status: str) -> str:
    text, color = REVIEW_STATUS.get(status, (status, "gray"))
    return f":{color}[{text}]"


# --------------------------------------------------------------------------------------- translation
# (pattern, Vietnamese template, tab index to fix it or None). Templates use the regex groups.
_RULES: list[tuple[str, str, int | None]] = [
    # export blockers
    (r"no approved concept", "Chưa duyệt concept nào", 0),
    (r"approved concept is out of date with the material table",
     "Concept đã duyệt không còn khớp bảng vật liệu: duyệt lại concept", 0),
    (r"no requested views", "Chưa có góc camera nào được chọn để xuất", 1),
    (r"view '(.+)' has no line art", "Góc '{0}' chưa có ảnh nét", 1),
    (r"view '(.+)' needs review \((.+)\)", "Góc '{0}' cần xem lại ({1})", 2),
    (r"view '(.+)' has no approved current render", "Góc '{0}' chưa có render đã duyệt và còn hiệu lực", 2),
    (r"view '(.+)': render was built on an older line art image",
     "Góc '{0}': render được tạo từ ảnh nét cũ, cần render lại", 2),
    (r"view '(.+)' render mixes design/material/concept versions",
     "Góc '{0}': render dùng lẫn phiên bản thiết kế/vật liệu/concept, cần render lại", 2),
    (r"view '(.+)': post-processed image missing, not approved or built with an old lighting config",
     "Góc '{0}': chưa có ảnh hậu kỳ đã duyệt theo cấu hình ánh sáng hiện tại", 3),
    (r"joint review of the whole set is missing or out of date",
     "Chưa duyệt chung cả bộ ảnh, hoặc bộ ảnh đã thay đổi sau lần duyệt", 3),
    # stale reasons
    (r"new design version: import line art and review", "phiên bản thiết kế mới: nhập lại ảnh nét và xem lại", None),
    (r"(.+) \(via render\)", "{0} (qua render)", None),
    (r"material table changed", "bảng vật liệu đã thay đổi", None),
    (r"approved concept changed", "concept đã duyệt đã thay đổi", None),
    (r"new design version", "phiên bản thiết kế mới", None),
    (r"light group changed", "nhóm ánh sáng đã thay đổi", None),
    (r"light '(.+)' changed", "ánh sáng nhóm '{0}' đã thay đổi", None),
    (r"line art of '(.+)' replaced", "ảnh nét của '{0}' đã được thay", None),
    (r"surfaces of '(.+)' changed", "bề mặt của '{0}' đã thay đổi", None),
    # state errors
    (r"No brief saved yet\.", "Chưa lưu brief.", 0),
    (r"Select between 1 and 3 directions\.", "Chọn từ 1 đến 3 hướng thiết kế.", 0),
    (r"Only a finished concept can be edited\.", "Chỉ sửa được concept đã tạo xong.", 0),
    (r"Only a finished concept image can be approved\.", "Chỉ duyệt được concept đã có ảnh.", 0),
    (r"Save the material table before approving a concept\.", "Lưu bảng vật liệu trước khi duyệt concept.", 0),
    (r"View '(.+)' has no line art yet\.", "Góc '{0}' chưa có ảnh nét.", 1),
    (r"Samples are cropped from the primary view's render\.", "Mẫu vật liệu chỉ được cắt từ render của góc chính.", 2),
    (r"Approve the primary render \(and make sure it is not stale\) before cropping samples\.",
     "Duyệt render góc chính (và đảm bảo còn hiệu lực) trước khi cắt mẫu vật liệu.", 2),
    (r"Approve a concept before rendering views\.", "Duyệt một concept trước khi render các góc.", 0),
    (r"The approved concept is stale \(material table changed\): approve it again\.",
     "Concept đã duyệt bị lỗi thời (bảng vật liệu đã đổi): hãy duyệt lại.", 0),
    (r"No lighting configured for group '(.+)'\.", "Nhóm ánh sáng '{0}' chưa được cấu hình.", 3),
    (r"View '(.+)' needs an approved, non-stale render before post-processing\.",
     "Góc '{0}' cần một render đã duyệt và còn hiệu lực trước khi hậu kỳ.", 2),
    (r"No approved, non-stale render to fall back to\.", "Chưa có render đã duyệt để dùng thay thế.", 2),
    (r"Only a finished image can be approved \(run state is separate from review\)\.",
     "Chỉ duyệt được ảnh đã tạo xong.", None),
    (r"Artifact is stale \((.+)\): regenerate it or accept the stale state\.",
     "Ảnh đã lỗi thời ({0}): tạo lại hoặc bấm 'Vẫn giữ'.", None),
    (r"Shared details not reviewed: (.+)", "Chưa xác nhận các chi tiết dùng chung: {0}", 3),
    (r"Cannot review jointly yet: (.+)", "Chưa thể duyệt chung: {0}", 3),
    (r"Only a failed job can be retried\.", "Chỉ chạy lại được tác vụ bị lỗi.", None),
    (r"Job is not waiting for a decision\.", "Tác vụ này không còn chờ quyết định.", None),
]
_COMPILED = [(re.compile(p), t, tab) for p, t, tab in _RULES]


def translate(msg: str) -> str:
    """Translate a known pipeline message to Vietnamese; nested messages (e.g. stale reasons) are translated too."""
    return _match(msg)[0]


def fix_tab(msg: str) -> int | None:
    """Index of the tab where the user can fix this problem, if known."""
    return _match(msg)[1]


def _match(msg: str) -> tuple[str, int | None]:
    for rx, tmpl, tab in _COMPILED:
        m = rx.fullmatch(msg.strip())
        if m:
            groups = [translate(g) for g in m.groups()]
            if rx.pattern.startswith("Cannot review jointly"):
                groups = ["; ".join(translate(x) for x in m.group(1).split("; "))]
            return tmpl.format(*groups), tab
    return msg, None


def with_tab(msg: str) -> str:
    """Translated message plus a pointer to the tab that fixes it."""
    tab = fix_tab(msg)
    text = translate(msg)
    return f"{text} → tab **{TABS[tab]}**" if tab is not None else text


# --------------------------------------------------------------------------------------- workflow
@dataclass
class Step:
    title: str
    state: str  # done | current | todo
    hint: str
    tab: int


def workflow(pipe, pid: str) -> list[Step]:
    """Where the project stands in the brief's flow, and the next concrete action for the current step."""
    s = pipe.store
    out: list[tuple[str, bool, str, int]] = []

    concept = pipe.approved_concept(pid)
    brief = s.current_version(pid, "brief")
    mat = s.current_version(pid, "material")
    concepts = pipe.artifacts(pid, "concept")
    if brief is None:
        h = "Điền và lưu brief của dự án."
    elif not pipe.directions(pid) and not concepts:
        h = "Đề xuất 3 hướng thiết kế bằng AI, thêm hướng thủ công hoặc nhập concept có sẵn."
    elif not concepts:
        h = "Chọn tối đa 3 hướng và bấm 'Tạo ảnh concept'."
    elif mat is None:
        h = "Lưu bảng vật liệu (cần trước khi duyệt concept)."
    elif concept is not None and concept["stale"]:
        h = "Bảng vật liệu đã thay đổi: duyệt lại concept."
    else:
        h = "Xem các concept, so sánh và bấm 'Duyệt' cho concept chọn."
    out.append(("Brief & concept", concept is not None and not concept["stale"], h, 0))

    views = [v for v in pipe.views(pid) if v["requested"]]
    all_views = pipe.views(pid)
    if not all_views:
        h, ok = "Thêm ảnh nét của từng góc camera xuất từ SketchUp.", False
    elif not any(v["is_primary"] for v in all_views):
        h, ok = "Đánh dấu một góc là góc chính (★) để cắt mẫu vật liệu cho các góc khác.", False
    elif not views:
        h, ok = "Chọn ít nhất một góc 'Có trong bộ xuất'.", False
    elif any(not v["lineart_image_id"] for v in views):
        h, ok = "Một số góc chưa có ảnh nét: nhập lại ảnh nét.", False
    else:
        h, ok = "Khai báo bề mặt/vật thể cho từng góc (nên làm trước khi render).", True
    out.append(("Camera", ok, h, 1))

    missing = [v["name"] for v in views if pipe.final_render(v["id"]) is None]
    if concept is None:
        h = "Cần duyệt concept trước."
    elif missing:
        primary = next((v for v in views if v["is_primary"]), None)
        if primary and primary["name"] in missing:
            h = f"Render và duyệt góc chính '{primary['name']}', rồi cắt mẫu vật liệu."
        else:
            h = "Render và duyệt các góc còn thiếu: " + ", ".join(missing) + "."
    else:
        h = "Mọi góc đã có render đã duyệt."
    out.append(("Render vật liệu", bool(views) and not missing and concept is not None, h, 2))

    blockers = pipe.export_blockers(pid)
    post_ok = not blockers
    if post_ok:
        h = "Bộ ảnh đã duyệt đầy đủ."
    else:
        first = blockers[0]
        h = translate(first) + "."
        if fix_tab(first) != 3 and fix_tab(first) is not None:
            h = "Hoàn tất các bước trước: " + h
    out.append(("Hậu kỳ & duyệt chung", post_ok, h, 3))

    exported = bool(pipe.exports(pid))
    out.append(("Xuất ZIP", post_ok and exported,
                "Đặt tên bộ và bấm 'Xuất ZIP'." if post_ok else "Chưa thể xuất: còn điều kiện chưa đạt.", 4))

    steps, current_set = [], False
    for title, ok, hint, tab in out:
        if ok:
            state = "done"
        elif not current_set:
            state, current_set = "current", True
        else:
            state = "todo"
        steps.append(Step(title, state, hint, tab))
    return steps


def next_step(steps: list[Step]) -> Step | None:
    return next((s for s in steps if s.state == "current"), None)


ICON = {"done": "✅", "current": "👉", "todo": "⬜"}
