import base64
from types import SimpleNamespace

import pytest

from render_ai.config import Config
from render_ai.errors import ProviderError, TransientError, UncertainTimeout
from render_ai.providers.base import ImageInput, map_sdk_error, parse_retry_after, validate_direction
from render_ai.providers.gemini_provider import GeminiPost
from render_ai.providers.openai_provider import OpenAIImage, OpenAIText
from render_ai.retry import with_retry


def test_backoff_doubles_and_honours_retry_after():
    sleeps, calls = [], {"n": 0}

    def fn():
        calls["n"] += 1
        if calls["n"] == 1:
            raise TransientError("rl", retry_after=12)
        if calls["n"] == 2:
            raise TransientError("rl")
        return "ok"

    assert with_retry(fn, max_retries=3, sleep=sleeps.append) == "ok"
    assert sleeps == [12, 2.0]


def test_retry_exhaustion_and_non_retryable():
    with pytest.raises(TransientError):
        with_retry(lambda: (_ for _ in ()).throw(TransientError("x")), max_retries=1, sleep=lambda s: None)
    n = {"c": 0}

    def uncertain():
        n["c"] += 1
        raise UncertainTimeout("t")

    with pytest.raises(UncertainTimeout):
        with_retry(uncertain, max_retries=5, sleep=lambda s: None)
    assert n["c"] == 1  # never auto-retried


def test_parse_retry_after_forms():
    assert parse_retry_after("7") == 7
    assert parse_retry_after("Wed, 21 Oct 2026 07:28:10 GMT", now=0) > 0
    assert parse_retry_after("garbage") is None and parse_retry_after(None) is None


class FakeHTTPError(Exception):
    def __init__(self, status, headers=None):
        self.status_code = status
        self.response = SimpleNamespace(headers=headers or {})


class APITimeoutError(Exception):
    pass


def test_error_mapping():
    e = map_sdk_error(FakeHTTPError(429, {"retry-after": "5"}))
    assert isinstance(e, TransientError) and e.retry_after == 5
    assert isinstance(map_sdk_error(FakeHTTPError(503)), TransientError)
    assert isinstance(map_sdk_error(APITimeoutError("t")), UncertainTimeout)
    assert type(map_sdk_error(FakeHTTPError(400))) is ProviderError


def _png_b64():
    from PIL import Image
    from render_ai.images import encode_png
    return base64.b64encode(encode_png(Image.new("RGB", (32, 32), "red"))).decode()


class FakeOpenAI:
    def __init__(self):
        self.calls = []
        self.responses = SimpleNamespace(create=self._resp)
        self.images = SimpleNamespace(generate=self._gen, edit=self._edit)
        self.text, self.b64 = '{"directions": []}', _png_b64()

    def _resp(self, **kw):
        self.calls.append(("responses", kw))
        return SimpleNamespace(output_text=self.text)

    def _gen(self, **kw):
        self.calls.append(("generate", kw))
        return SimpleNamespace(data=[SimpleNamespace(b64_json=self.b64)])

    def _edit(self, **kw):
        self.calls.append(("edit", kw))
        return SimpleNamespace(data=[SimpleNamespace(b64_json=self.b64)])


GOOD_DIR = {"name": "n", "intent": "i", "palette": ["#fff"], "materials": [], "surfaces": [], "lighting": "l",
            "assumptions": [], "open_questions": []}


def test_openai_text_uses_structured_outputs_and_validates():
    import json
    fake = FakeOpenAI()
    fake.text = json.dumps({"directions": [GOOD_DIR] * 3})
    out = OpenAIText(Config(), client=fake).propose_directions({"b": 1}, [ImageInput(b"x", "style")])
    assert len(out) == 3
    fmt = fake.calls[0][1]["text"]["format"]
    assert fmt["type"] == "json_schema" and fmt["strict"] is True
    fake.text = json.dumps({"directions": [{"name": "only"}]})
    with pytest.raises(ProviderError):
        OpenAIText(Config(), client=fake).propose_directions({}, [])
    fake.text = "not json"
    with pytest.raises(ProviderError):
        OpenAIText(Config(), client=fake).propose_directions({}, [])


def test_openai_image_edit_order_and_bad_payloads():
    fake = FakeOpenAI()
    img = OpenAIImage(Config(), "m", client=fake)
    img.edit("p", [ImageInput(b"LINE", "lineart-target", "l.png"), ImageInput(b"C", "concept", "c.png")])
    sent = fake.calls[-1][1]["image"]
    assert [s[0] for s in sent] == ["l.png", "c.png"]  # line art first
    fake.b64 = "!!!not-base64!!!"
    with pytest.raises(ProviderError):
        img.generate("p")
    fake.b64 = None
    with pytest.raises(ProviderError):
        img.generate("p")


def test_gemini_text_only_and_corrupt_are_errors():
    class C:
        def __init__(self, outs):
            self.interactions = SimpleNamespace(create=lambda **kw: SimpleNamespace(outputs=outs))

    with pytest.raises(ProviderError):
        GeminiPost(Config(), client=C([SimpleNamespace(type="text", data=None)])).edit("p", [])
    with pytest.raises(ProviderError):
        GeminiPost(Config(), client=C([SimpleNamespace(type="image", data="@@@")])).edit("p", [])
    ok = GeminiPost(Config(), client=C([SimpleNamespace(type="image", data=_png_b64())])).edit("p", [])
    assert ok[:4] == b"\x89PNG"


def test_validate_direction():
    with pytest.raises(ProviderError):
        validate_direction({"name": ""})
