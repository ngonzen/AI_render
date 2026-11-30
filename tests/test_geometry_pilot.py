import json

import pytest
from PIL import Image, ImageChops

from render_ai import demo, pilot
from render_ai.geometry import (RunScore, acceptance_summary, check_view, color_sync, mean_color,
                                shared_details_ok)
from render_ai.images import load_image


def _la(v):
    return load_image(demo.lineart_png(v))


def test_identical_image_passes_with_six_plus_landmarks():
    f = _la("front")
    vg = check_view("front", f, f, demo.landmarks("front"), required_details=["COUNTER", "C01", "C02", "A", "SINK1"])
    assert vg.ok and vg.n_ok >= 6 and vg.worst_pct() < 0.2


def test_shifted_render_fails_threshold():
    f = _la("front")
    shifted = ImageChops.offset(f, 25, 0)  # ~2% of the diagonal
    vg = check_view("front", f, shifted, demo.landmarks("front"))
    assert not vg.ok and any("diagonal" in r for r in vg.reasons)


def test_small_shift_within_one_percent_passes():
    f = _la("front")
    near = ImageChops.offset(f, 6, 0)  # 0.5% of ~1154 px diagonal
    assert check_view("front", f, near, demo.landmarks("front")).ok


def test_too_few_landmarks_and_frame_mismatch_reported():
    f = _la("front")
    assert not check_view("front", f, f, demo.landmarks("front")[:3]).ok
    vg = check_view("front", f, f.resize((480, 320)), demo.landmarks("front"))
    assert not vg.ok and "frame mismatch" in vg.reasons[0]


def test_missing_required_detail_reported():
    f = _la("right")  # SINK2 hidden from this camera
    vg = check_view("right", f, f, demo.landmarks("right"), required_details=["SINK2"])
    assert not vg.ok and any("SINK2" in r for r in vg.reasons)


def test_shared_details_need_two_views():
    pv = {v: check_view(v, _la(v), _la(v), demo.landmarks(v)) for v in ("front", "left")}
    ok, shared = shared_details_ok(pv)
    assert ok and len(shared) >= 3
    ok1, _ = shared_details_ok({"front": pv["front"]})
    assert not ok1


def test_colour_sync_and_mean_color():
    assert color_sync({"a": (10, 10, 10), "b": (20, 20, 20)})[0]
    assert not color_sync({"a": (0, 0, 0), "b": (200, 200, 200)})[0]
    assert mean_color(Image.new("RGB", (100, 100), (10, 20, 30)), (0.1, 0.1, 0.5, 0.5)) == (10.0, 20.0, 30.0)


def test_acceptance_summary_rules():
    def runs(fail=0):
        out = []
        for sid in ("s1", "s2"):
            for v in ("a", "b", "c"):
                for step in ("render", "post"):
                    out.append(RunScore(sid, v, step, True, True))
        for r in out[:fail]:
            r.geometry_ok = False
        return out

    assert acceptance_summary(runs())["meets_acceptance"]
    # one failing run per step still gives 5/6, but then set1 is no longer 3/3 -> set2 still is
    r = runs()
    r[0].geometry_ok = False
    r[1].geometry_ok = False
    assert acceptance_summary(r)["meets_acceptance"]
    # two failing runs of the same step: 4/6 -> not met
    r = runs()
    r[0].geometry_ok = r[6].geometry_ok = False
    assert not acceptance_summary(r)["steps"]["render"]["meets_5_of_6"]
    # no set with 3/3 -> not met
    r = runs()
    r[0].geometry_ok = r[6].geometry_ok = False
    r[1].geometry_ok = r[7].geometry_ok = False
    assert not acceptance_summary(r)["meets_acceptance"]


def test_pilot_offline_end_to_end(tmp_path):
    man = pilot.init_demo(tmp_path / "demo")
    data = json.loads(man.read_text(encoding="utf-8"))
    data["sets"] = 1
    man.write_text(json.dumps(data), encoding="utf-8")
    from render_ai.config import Config
    rep = pilot.run_pilot(man, tmp_path / "out", Config(), live=False)
    assert rep["mode"].startswith("OFFLINE") and "PENDING LIVE" in rep["live_status"]
    assert set(rep["concept_modes"]) == {"text_only", "with_reference", "with_sketch", "edit"}
    s = rep["sets"][0]["views"]
    assert "render_concept_only" in s["left"] and "render_with_crops" in s["left"]  # crops comparison
    out = tmp_path / "out" / "set1" / "left"
    for f in ("input_lineart.png", "render_concept_only.png", "render.png", "post.png"):
        assert (out / f).is_file()
    assert (tmp_path / "out" / "report.md").read_text(encoding="utf-8").startswith("# Pilot report")


def test_pilot_live_flag_refuses_without_keys(tmp_path, capsys):
    man = pilot.init_demo(tmp_path / "demo")
    assert pilot.main(["--manifest", str(man), "--out", str(tmp_path / "o"), "--live"]) == 2
    assert "Nothing was sent" in capsys.readouterr().err


def test_landmark_on_straight_edge_is_rejected_not_passed():
    f = _la("front")
    # midpoint of the wall's top edge: no structure along the edge direction
    lm = [{"name": "A.top-mid", "detail": "A", "x": 0.5 * 960, "y": 0.15 * 640}] + demo.landmarks("front")[:6]
    vg = check_view("front", f, f, lm)
    assert not vg.ok and any("not corner-like" in r for r in vg.reasons)
