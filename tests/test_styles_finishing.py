import io
import json
import zipfile

import pytest
from PIL import Image

from render_ai import demo, i18n, prompts
from render_ai.errors import StateError
from render_ai.finishing import Finish, apply_finish
from render_ai.styles import PRESETS, guide
from tests.helpers import build_project


def test_fifteen_presets_reach_the_concept_prompt():
    assert len(PRESETS) == 15
    assert guide("Japandi") and guide(" japandi ") and guide("something of my own") is None
    for name in PRESETS:  # picked in English, the stored value is the English name
        assert guide(i18n.EN.get(name, name)) == PRESETS[name], name
    assert PRESETS["Japandi"] in prompts.concept_prompt({"style": "Japandi"}, {}, [])


def test_reference_limit_and_removal(pipe):
    pid = pipe.create_project("P")
    png = demo.lineart_png("front")
    ids = [pipe.add_reference(pid, png, "style") for _ in range(3)]
    pipe.add_reference(pid, png, "sketch")
    with pytest.raises(StateError):
        pipe.add_reference(pid, png, "material-sample")
    pipe.remove_reference(ids[0])
    pipe.add_reference(pid, png, "material-sample")
    assert len(pipe.references(pid)) == 4


def test_apply_finish():
    png = demo.lineart_png("front")
    assert apply_finish(png, Finish()) is png
    w, h = Image.open(io.BytesIO(png)).size
    out = Image.open(io.BytesIO(apply_finish(png, Finish(scale=4, contrast=10, sharpen=50))))
    assert out.size == (w * 4, h * 4)


def test_export_applies_and_reexport_repeats_finishing(pipe):
    pid = build_project(pipe)["pid"]
    eid = pipe.export(pid, "x", finish=Finish(scale=2))
    again = pipe.reexport(eid)

    def sizes(e):
        with zipfile.ZipFile(io.BytesIO(pipe.export_zip(e))) as z:
            m = json.loads(z.read("manifest.json"))
            return m["finish"]["scale"], [Image.open(io.BytesIO(z.read(v["file"]))).size for v in m["views"]]

    assert sizes(eid) == sizes(again)
    plain = pipe.export(pid, "y")
    with zipfile.ZipFile(io.BytesIO(pipe.export_zip(plain))) as z:
        m = json.loads(z.read("manifest.json"))
        first = Image.open(io.BytesIO(z.read(m["views"][0]["file"]))).size
    assert "finish" not in m and sizes(eid)[1][0] == (first[0] * 2, first[1] * 2)
