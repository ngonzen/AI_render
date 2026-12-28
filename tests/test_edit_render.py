import json

import pytest
from PIL import Image

from render_ai.errors import StateError, TransientError
from render_ai.images import load_image, paste_region
from tests.helpers import build_project


def test_paste_region_only_changes_the_box():
    base, new = Image.new("RGB", (200, 100), "white"), Image.new("RGB", (200, 100), "black")
    out = paste_region(base, new, (0.25, 0.25, 0.5, 0.75))
    assert out.getpixel((75, 50)) == (0, 0, 0) and out.getpixel((180, 50)) == (255, 255, 255)


def test_edit_render_makes_a_new_pending_render(pipe, log):
    ids = build_project(pipe)
    src = ids["renders"]["left"]
    aid = pipe.edit_render(src, "remove the sign", region="COUNTER")
    a, old = pipe.artifact(aid), pipe.artifact(src)
    assert a["run_status"] == "done" and a["review_status"] == "pending" and a["view_id"] == old["view_id"]
    assert "remove the sign" in log.calls[-1]["prompt"]
    before, after = (load_image(pipe.store.image_bytes(x["image_id"])) for x in (old, a))
    assert before.size == after.size and before.getpixel((0, 0)) == after.getpixel((0, 0))
    pipe.approve(aid)  # exportable like any render: same line art, concept and materials
    pid = ids["pid"]
    pipe.approve(pipe.postprocess_view(old["view_id"]))
    pipe.approve_joint(pid, pipe.shared_detail_codes(pid))
    assert pipe.export_blockers(pid) == []
    pipe.approve(pipe.render_view(ids["views"]["front"]))  # still follows the main render
    assert pipe.artifact(aid)["stale"]
    with pytest.raises(StateError):
        pipe.edit_render(aid, "again")


def test_failed_edit_retries_as_an_edit(pipe, log):
    ids = build_project(pipe)
    log.fail_next = [TransientError("x")] * 3
    aid = pipe.edit_render(ids["renders"]["left"], "paint it blue")
    assert pipe.artifact(aid)["run_status"] == "failed"
    again = pipe.retry(aid)
    assert json.loads(pipe.artifact(again)["inputs"])["edit"]["instruction"] == "paint it blue"


def test_reversed_region_box_is_refused_before_paying(pipe, log):
    ids = build_project(pipe)
    pipe.add_region(ids["views"]["left"], "BAD", "bad", box=(0.6, 0.1, 0.2, 0.5))
    n = len(log.calls)
    with pytest.raises(StateError):
        pipe.edit_render(ids["renders"]["left"], "x", region="BAD")
    assert len(log.calls) == n
