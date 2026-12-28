"""SketchUp bridge: export parsing, batch import, syncing views to the main render, and the Ruby exporter."""
import json
import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest

from render_ai import demo
from render_ai.errors import ImageError
from render_ai.sketchup import EXTENSION_DIR, Scene, build_rbz, latest_export, load_export
from tests.helpers import build_project


def write_export(folder: Path, names=("front", "left"), **override) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    scenes = []
    for i, n in enumerate(names):
        (folder / f"view_{i}.png").write_bytes(demo.lineart_png(n))
        scenes.append({"name": n, "file": f"view_{i}.png", "camera": {"fov": 35.0}})
    m = {"format": "renderai-sketchup", "version": 1, "model": "Quán", "scenes": scenes, **override}
    (folder / "manifest.json").write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
    return folder / "manifest.json"


def test_load_export_and_latest(tmp_path):
    path = write_export(tmp_path / "inbox" / "a")
    write_export(tmp_path / "inbox" / "b.tmp")  # still being written
    export = load_export(path)
    assert export.model == "Quán" and [s.name for s in export.scenes] == ["front", "left"]
    assert export.scenes[0].camera == {"fov": 35.0}
    assert latest_export(tmp_path / "inbox") == path
    assert latest_export(tmp_path / "none") is None


@pytest.mark.parametrize("override", [
    {"format": "other"}, {"scenes": []}, {"scenes": [{"name": "a", "file": "../x.png"}]},
    {"scenes": [{"name": "a", "file": "gone.png"}]}, {"scenes": "x"},
    {"scenes": [{"name": "a", "file": "view_0.png"}, {"name": "a", "file": "view_0.png"}]},
])
def test_bad_exports_are_rejected(tmp_path, override):
    with pytest.raises(ImageError):
        load_export(write_export(tmp_path / "e", **override))


def scenes(*names):
    return [Scene(n, demo.lineart_png(n), {"fov": 35.0}) for n in names]


def test_import_scenes_adds_then_skips_unchanged(pipe):
    pid = pipe.create_project("P")
    res = pipe.import_scenes(pid, scenes("left", "front"), light_group="out")
    assert res["added"] == ["left", "front"]
    views = {v["name"]: v for v in pipe.views(pid)}
    assert views["left"]["is_primary"] and not views["front"]["is_primary"]
    pipe.add_region(views["left"]["id"], "A", "wall")
    res = pipe.import_scenes(pid, scenes("left", "front"), primary="front")
    assert res["unchanged"] == ["left", "front"]
    views = {v["name"]: v for v in pipe.views(pid)}
    assert views["front"]["is_primary"] and not views["left"]["is_primary"] and len(pipe.regions(views["left"]["id"])) == 1
    res = pipe.import_scenes(pid, [Scene("left", demo.lineart_png("right"))], new_version="v2")
    assert res["updated"] == ["left"] and res["missing"] == ["front"] and pipe.current_design(pid)["code"] == "v2"


def test_import_is_all_or_nothing(pipe):
    pid = pipe.create_project("P")
    with pytest.raises(ImageError):
        pipe.import_scenes(pid, [*scenes("front"), Scene("bad", b"\x89PNG\r\n\x1a\nbroken")])
    assert pipe.views(pid) == []


def test_other_views_sync_to_the_main_render(pipe, log):
    ids = build_project(pipe)
    front, left = ids["views"]["front"], ids["views"]["left"]
    inputs = json.loads(pipe.artifact(ids["renders"]["left"])["inputs"])
    assert inputs["sync_render_id"] == ids["renders"]["front"]
    assert [i["role"] for i in inputs["images"]][:3] == ["lineart-target", "concept", "primary-render"]
    assert json.loads(pipe.artifact(ids["renders"]["front"])["inputs"])["sync_render_id"] is None
    alone = pipe.render_view(left, use_crops=False)
    assert json.loads(pipe.artifact(alone)["inputs"])["sync_render_id"] is None

    again = pipe.render_view(front)
    pipe.approve(again)  # another main render: synced renders, their posts and the old samples are outdated
    assert pipe.artifact(ids["renders"]["left"])["stale"] and pipe.artifact(ids["posts"]["left"])["stale"]
    assert not pipe.artifact(alone)["stale"] and not pipe.artifact(again)["stale"]
    assert not [c for c in pipe.crops(ids["pid"]) if c["source"] == "primary_crop"]


@pytest.mark.parametrize("action", ["reject", "switch"])
def test_losing_the_main_render_flags_synced_views(pipe, action):
    ids = build_project(pipe)
    if action == "reject":
        pipe.reject(ids["renders"]["front"])
    else:
        pipe.import_scenes(ids["pid"], scenes("front", "left", "right"), primary="left")
    assert pipe.artifact(ids["renders"]["right"])["stale"]


def test_rbz_contains_the_extension(tmp_path):
    with zipfile.ZipFile(build_rbz(tmp_path / "x.rbz")) as z:
        assert sorted(z.namelist()) == ["render_ai_export.rb", "render_ai_export/main.rb"]


@pytest.mark.skipif(shutil.which("ruby") is None, reason="needs ruby")
def test_ruby_exporter_output_is_readable(tmp_path):
    """Runs the real exporter against a fake SketchUp API (no SketchUp here): checks the file contract and that
    the model's view settings are put back."""
    png = tmp_path / "src.png"
    png.write_bytes(demo.lineart_png("front"))
    fake = Path(__file__).with_name("fake_sketchup.rb")
    out = subprocess.run(["ruby", str(fake), str(EXTENSION_DIR / "render_ai_export" / "main.rb"), str(png),
                          str(tmp_path / "inbox")], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert out.returncode == 0, out.stderr
    export = load_export(latest_export(tmp_path / "inbox"))
    assert [s.name for s in export.scenes] == ["Mặt tiền", "Góc trái"]
    assert export.scenes[0].camera["fov"] == 35.0
    assert "restored" in out.stdout


def test_old_unsynced_attempt_does_not_block_a_newer_render(pipe):
    ids = build_project(pipe)
    left = ids["views"]["left"]
    alone = pipe.render_view(left, use_crops=False)
    pipe.approve(alone)
    pipe.approve(pipe.render_view(ids["views"]["front"]))
    assert not pipe.view(left)["stale"] and not pipe.artifact(alone)["stale"]


def test_new_version_keeps_square_padding(pipe):
    pid = pipe.create_project("P")
    pipe.import_scenes(pid, scenes("front"), canvas=(1024, 1024))
    pipe.import_scenes(pid, [Scene("front", demo.lineart_png("left"))], new_version="v2")
    assert json.loads(pipe.views(pid)[0]["transform"])["canvas_w"] == 1024
