"""Live integration checks. NOT RUN in the default suite and NOT yet run by the author (no keys / images).

    set RENDER_AI_LIVE_TESTS=1 & set OPENAI_API_KEY=... & set GEMINI_API_KEY=...
    pytest -m live -s

Uses the synthetic demo line art only. It spends a few cents per run. Use it to confirm SDK payloads,
model access and response types before trusting the adapters.
"""
import os

import pytest

from render_ai import demo
from render_ai.config import Config
from render_ai.images import validate_result_image
from render_ai.providers import ImageInput, build_providers

pytestmark = pytest.mark.live

if not (os.environ.get("RENDER_AI_LIVE_TESTS") == "1" and os.environ.get("OPENAI_API_KEY")
        and os.environ.get("GEMINI_API_KEY")):
    pytest.skip("live tests are opt-in (RENDER_AI_LIVE_TESTS=1 plus both keys)", allow_module_level=True)


@pytest.fixture(scope="module")
def providers():
    cfg = Config.from_env()
    cfg = Config(**{**cfg.__dict__, "live": True})
    return build_providers(cfg)


def test_text_directions(providers):
    out = providers.text.propose_directions({"building_type": "bakery", "must_keep": ["red frame"]}, [])
    assert len(out) >= 1


def test_concept_generate_and_render_edit_and_post(providers):
    concept = providers.concept.generate("a warm industrial bakery storefront, red steel frame, oak counter")
    validate_result_image(concept)
    line = demo.lineart_png("front")
    render = providers.render.edit("Render this line drawing with the concept's materials; keep geometry.",
                                   [ImageInput(line, "lineart-target"), ImageInput(concept, "concept")])
    validate_result_image(render)
    post = providers.post.edit("Warm late-afternoon light; keep every edge in place.",
                               [ImageInput(render, "render-target"), ImageInput(line, "lineart-original")])
    validate_result_image(post)
