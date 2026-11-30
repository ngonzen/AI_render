from __future__ import annotations

from ..config import Config
from .base import ImageInput, Providers
from .stub import CallLog, build_stub_providers


def build_providers(cfg: Config) -> Providers:
    """Live adapters only when RENDER_AI_LIVE=1 and both keys exist; otherwise offline stubs."""
    if not cfg.live_ready:
        return build_stub_providers()
    from .gemini_provider import GeminiPost
    from .openai_provider import OpenAIImage, OpenAIText

    return Providers(OpenAIText(cfg), OpenAIImage(cfg, cfg.concept_model), OpenAIImage(cfg, cfg.render_model),
                     GeminiPost(cfg), live=True)


__all__ = ["ImageInput", "Providers", "CallLog", "build_providers", "build_stub_providers"]
