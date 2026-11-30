from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def load_dotenv(path: Path) -> None:
    """Tiny .env loader (no extra dependency). Existing environment wins."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


@dataclass(frozen=True)
class Config:
    openai_api_key: str = field(default="", repr=False)
    gemini_api_key: str = field(default="", repr=False)
    text_model: str = "gpt-5.5"
    concept_model: str = "gpt-image-2.5-flare"
    render_model: str = "gpt-image-2.5-sunburst"
    post_model: str = "gemini-nano-banana-2.1"
    live: bool = False
    data_dir: Path = Path("data")
    timeout_s: int = 180
    max_retries: int = 3
    max_image_bytes: int = 20 * 1024 * 1024
    max_image_side: int = 4096

    @property
    def db_path(self) -> Path:
        return self.data_dir / "render_ai.sqlite3"

    @property
    def blob_dir(self) -> Path:
        return self.data_dir / "images"

    @property
    def live_ready(self) -> bool:
        return self.live and bool(self.openai_api_key) and bool(self.gemini_api_key)

    @classmethod
    def from_env(cls, env_file: str | Path | None = ".env") -> "Config":
        if env_file:
            load_dotenv(Path(env_file))
        e = os.environ.get
        return cls(
            openai_api_key=e("OPENAI_API_KEY", ""),
            gemini_api_key=e("GEMINI_API_KEY", ""),
            text_model=e("RENDER_AI_TEXT_MODEL", "gpt-5.5"),
            concept_model=e("RENDER_AI_CONCEPT_MODEL", "gpt-image-2.5-flare"),
            render_model=e("RENDER_AI_RENDER_MODEL", "gpt-image-2.5-sunburst"),
            post_model=e("RENDER_AI_POST_MODEL", "gemini-nano-banana-2.1"),
            live=e("RENDER_AI_LIVE", "0") == "1",
            data_dir=Path(e("RENDER_AI_DATA_DIR", "data")),
            timeout_s=_int("RENDER_AI_TIMEOUT_S", 180),
            max_retries=_int("RENDER_AI_MAX_RETRIES", 3),
            max_image_bytes=_int("RENDER_AI_MAX_IMAGE_MB", 20) * 1024 * 1024,
            max_image_side=_int("RENDER_AI_MAX_IMAGE_SIDE", 4096),
        )
