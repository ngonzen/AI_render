"""Gemini image post-processing via the Interactions API.

STATUS: PENDING VERIFICATION. The Interactions payload / response shape below is a best-effort
reading and is only exercised with SDK stubs. A text-only reply or corrupt bytes is always an error.
"""
from __future__ import annotations

import base64

from ..config import Config
from ..errors import ProviderError
from .base import ImageInput, map_sdk_error


def _client(cfg: Config):
    from google import genai  # lazy import

    return genai.Client(api_key=cfg.gemini_api_key)


class GeminiPost:
    def __init__(self, cfg: Config, client=None):
        self.cfg, self.client = cfg, client or _client(cfg)

    def edit(self, prompt: str, images: list[ImageInput]) -> bytes:
        parts: list[dict] = [{"type": "text", "text": prompt}]
        for im in images:
            parts.append({"type": "text", "text": f"Image role: {im.role}"})
            parts.append({"type": "image", "mime_type": "image/png", "data": base64.b64encode(im.data).decode()})
        try:
            interaction = self.client.interactions.create(model=self.cfg.post_model, input=parts)
        except Exception as exc:  # noqa: BLE001
            raise map_sdk_error(exc) from exc
        for out in getattr(interaction, "outputs", None) or []:
            if getattr(out, "type", None) == "image" and getattr(out, "data", None):
                data = out.data
                if isinstance(data, str):
                    try:
                        return base64.b64decode(data, validate=True)
                    except Exception as exc:  # noqa: BLE001
                        raise ProviderError(f"Gemini image base64 was corrupt: {exc}") from exc
                return bytes(data)
        raise ProviderError("Gemini response had no image (text-only reply).")
