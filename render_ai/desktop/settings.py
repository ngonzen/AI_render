"""Desktop settings: API keys, models and options, stored per Windows user (not in the app folder).

File: %APPDATA%\\RenderAI\\settings.env (same KEY=VALUE format as .env). Pure Python, no Qt, so it is unit-tested.
Keys are stored as plain text in the user's own profile folder, like a .env file; they never leave the machine
except in calls to the provider they belong to.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from ..config import Config


def app_dir() -> Path:
    """Per-user folder for settings and data. RENDER_AI_HOME overrides (tests, portable installs)."""
    if os.environ.get("RENDER_AI_HOME"):
        return Path(os.environ["RENDER_AI_HOME"])
    base = os.environ.get("APPDATA") or os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "RenderAI"


# (field, env var, label shown in the dialog)
FIELDS = [
    ("openai_api_key", "OPENAI_API_KEY", "OpenAI (ChatGPT) API key"),
    ("gemini_api_key", "GEMINI_API_KEY", "Google Gemini API key"),
    ("text_model", "RENDER_AI_TEXT_MODEL", "Model đề xuất hướng"),
    ("concept_model", "RENDER_AI_CONCEPT_MODEL", "Model concept"),
    ("render_model", "RENDER_AI_RENDER_MODEL", "Model render"),
    ("post_model", "RENDER_AI_POST_MODEL", "Model hậu kỳ"),
    ("live", "RENDER_AI_LIVE", "Gọi API thật"),
    ("data_dir", "RENDER_AI_DATA_DIR", "Thư mục dữ liệu"),
    ("timeout_s", "RENDER_AI_TIMEOUT_S", "Timeout (giây)"),
    ("max_retries", "RENDER_AI_MAX_RETRIES", "Số lần thử lại"),
    ("language", "RENDER_AI_LANG", "Ngôn ngữ"),
    ("theme", "RENDER_AI_THEME", "Giao diện"),
]


@dataclass
class Settings:
    openai_api_key: str = ""
    gemini_api_key: str = ""
    text_model: str = Config.text_model
    concept_model: str = Config.concept_model
    render_model: str = Config.render_model
    post_model: str = Config.post_model
    live: bool = False
    data_dir: str = ""
    timeout_s: int = Config.timeout_s
    max_retries: int = Config.max_retries
    language: str = "vi"  # vi | en
    theme: str = "light"  # light | dark

    @property
    def path(self) -> Path:
        return app_dir() / "settings.env"

    def resolved_data_dir(self) -> Path:
        return Path(self.data_dir) if self.data_dir else app_dir() / "data"

    @classmethod
    def load(cls) -> "Settings":
        s = cls()
        if s.path.is_file():
            values = _read_env(s.path)
        else:  # first run: take keys from .env next to the app / the environment (install.bat writes .env)
            values = {**_read_env(Path(".env")), **{env: os.environ[env] for _, env, _ in FIELDS if env in os.environ}}
            values.pop("RENDER_AI_DATA_DIR", None)
        for name, env, _ in FIELDS:
            if env not in values:
                continue
            raw = values[env]
            kind = type(getattr(s, name))
            if kind is bool:
                setattr(s, name, raw == "1")
            elif kind is int:
                try:
                    setattr(s, name, int(raw))
                except ValueError:
                    pass
            else:
                setattr(s, name, raw)
        if s.language not in ("vi", "en"):
            s.language = "vi"
        if s.theme not in ("light", "dark"):
            s.theme = "light"
        return s

    def save(self) -> Path:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        lines = ["# Render AI settings (edit in the app: Cài đặt)."]
        for name, env, _ in FIELDS:
            v = getattr(self, name)
            lines.append(f"{env}={'1' if v is True else '0' if v is False else v}")
        self.path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return self.path

    def to_config(self) -> Config:
        return Config(openai_api_key=self.openai_api_key.strip(), gemini_api_key=self.gemini_api_key.strip(),
                      text_model=self.text_model.strip() or Config.text_model,
                      concept_model=self.concept_model.strip() or Config.concept_model,
                      render_model=self.render_model.strip() or Config.render_model,
                      post_model=self.post_model.strip() or Config.post_model,
                      live=self.live, data_dir=self.resolved_data_dir(),
                      timeout_s=max(10, int(self.timeout_s)), max_retries=max(0, int(self.max_retries)))

    def missing_for_live(self) -> list[str]:
        """Why live mode would fall back to stubs (empty when ready)."""
        out = []
        if not self.openai_api_key.strip():
            out.append("thiếu OpenAI key")
        if not self.gemini_api_key.strip():
            out.append("thiếu Gemini key")
        return out


def mask(key: str) -> str:
    key = key.strip()
    return "" if not key else (key[:3] + "…" + key[-4:] if len(key) > 10 else "•" * len(key))


def _read_env(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    if not path.is_file():
        return out
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip().strip('"').strip("'")
    return out


__all__ = ["FIELDS", "Settings", "app_dir", "mask"]
