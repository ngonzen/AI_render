"""OpenAI adapters (Responses + Structured Outputs, Image Generations / Edits).

STATUS: payload shapes follow the public SDK surface known at writing time and are exercised only
with SDK stubs. They are PENDING VERIFICATION against the real API (model access, response types).
"""
from __future__ import annotations

import base64
import json

from ..config import Config
from ..errors import ProviderError
from .base import DIRECTION_FIELDS, ImageInput, map_sdk_error, validate_direction

DIRECTIONS_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["directions"],
    "properties": {
        "directions": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": list(DIRECTION_FIELDS),
                "properties": {
                    "name": {"type": "string"},
                    "intent": {"type": "string"},
                    "palette": {"type": "array", "items": {"type": "string"}},
                    "materials": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                  "required": ["location", "material"],
                                  "properties": {"location": {"type": "string"}, "material": {"type": "string"}}}},
                    "surfaces": {"type": "array", "items": {"type": "string"}},
                    "lighting": {"type": "string"},
                    "assumptions": {"type": "array", "items": {"type": "string"}},
                    "open_questions": {"type": "array", "items": {"type": "string"}},
                },
            },
        }
    },
}


def _client(cfg: Config):
    from openai import OpenAI  # imported lazily so offline tests never need network/SDK setup

    return OpenAI(api_key=cfg.openai_api_key, timeout=cfg.timeout_s, max_retries=0)  # one retry layer only


class OpenAIText:
    def __init__(self, cfg: Config, client=None):
        self.cfg, self.client = cfg, client or _client(cfg)

    def propose_directions(self, brief: dict, refs: list[ImageInput], n: int = 3) -> list[dict]:
        prompt = (
            f"You are an architectural concept designer. Propose exactly {n} clearly different design directions "
            "for the brief below. Answer in the brief's language. Keep every hard constraint untouched.\n\n"
            + json.dumps(brief, ensure_ascii=False)
        )
        content: list[dict] = [{"type": "input_text", "text": prompt}]
        for r in refs:
            b64 = base64.b64encode(r.data).decode()
            content.append({"type": "input_text", "text": f"Reference image role: {r.role}"})
            content.append({"type": "input_image", "image_url": f"data:image/png;base64,{b64}"})
        try:
            resp = self.client.responses.create(
                model=self.cfg.text_model,
                input=[{"role": "user", "content": content}],
                text={"format": {"type": "json_schema", "name": "directions", "schema": DIRECTIONS_SCHEMA,
                                 "strict": True}},
            )
        except Exception as exc:  # noqa: BLE001
            raise map_sdk_error(exc) from exc
        text = getattr(resp, "output_text", None)
        if not text:
            raise ProviderError("OpenAI text response had no output_text (refusal or empty).")
        try:
            items = json.loads(text)["directions"]
        except (ValueError, KeyError, TypeError) as exc:
            raise ProviderError(f"Structured output was not valid JSON: {exc}") from exc
        if len(items) < 1:
            raise ProviderError("No directions returned.")
        return [validate_direction(d) for d in items]


class OpenAIImage:
    def __init__(self, cfg: Config, model: str, client=None):
        self.cfg, self.model, self.client = cfg, model, client or _client(cfg)

    @staticmethod
    def _extract(resp) -> bytes:
        data = getattr(resp, "data", None)
        if not data:
            raise ProviderError("Image response contained no data.")
        b64 = getattr(data[0], "b64_json", None)
        if not b64:
            raise ProviderError("Image response had no b64_json (URL-only or empty item).")
        try:
            return base64.b64decode(b64, validate=True)
        except Exception as exc:  # noqa: BLE001
            raise ProviderError(f"Image base64 was corrupt: {exc}") from exc

    def generate(self, prompt: str, size: str = "auto") -> bytes:
        try:
            resp = self.client.images.generate(model=self.model, prompt=prompt, size=size, n=1)
        except Exception as exc:  # noqa: BLE001
            raise map_sdk_error(exc) from exc
        return self._extract(resp)

    def edit(self, prompt: str, images: list[ImageInput], size: str = "auto") -> bytes:
        if not images:
            raise ProviderError("edit() needs at least one input image.")
        files = [(im.name, im.data, "image/png") for im in images]  # order matters: target line art first
        try:
            resp = self.client.images.edit(model=self.model, image=files, prompt=prompt, size=size, n=1)
        except Exception as exc:  # noqa: BLE001
            raise map_sdk_error(exc) from exc
        return self._extract(resp)
