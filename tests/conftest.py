import socket

import pytest

from render_ai.config import Config
from render_ai.pipeline import Pipeline
from render_ai.providers.stub import CallLog, build_stub_providers
from render_ai.store import Store


@pytest.fixture(autouse=True)
def offline(monkeypatch, request, tmp_path):
    """The default suite never needs keys and must never touch the network, even if keys are exported."""
    if request.node.get_closest_marker("live"):
        return  # deliberate live run (tests/test_live.py), opt-in only
    monkeypatch.chdir(tmp_path)  # Config.from_env() must not pick up a developer's real .env
    for k in ("OPENAI_API_KEY", "GEMINI_API_KEY", "RENDER_AI_LIVE"):
        monkeypatch.delenv(k, raising=False)

    real_connect = socket.socket.connect

    def blocked(sock, address, *a, **k):
        # Loopback stays allowed: on Windows asyncio builds socketpair() over 127.0.0.1 (Streamlit AppTest).
        if isinstance(address, tuple) and address and address[0] in ("127.0.0.1", "::1", "localhost"):
            return real_connect(sock, address, *a, **k)
        raise AssertionError("network access attempted in offline test suite")

    monkeypatch.setattr(socket.socket, "connect", blocked)


@pytest.fixture
def cfg(tmp_path):
    return Config(data_dir=tmp_path / "data", max_retries=2)


@pytest.fixture
def log():
    return CallLog()


@pytest.fixture
def sleeps():
    return []


def make_pipe(cfg, log, sleeps):
    store = Store(cfg.db_path, cfg.blob_dir)
    return Pipeline(cfg, store, build_stub_providers(log), sleep=sleeps.append)


@pytest.fixture
def pipe(cfg, log, sleeps):
    return make_pipe(cfg, log, sleeps)


@pytest.fixture(autouse=True)
def reset_look():
    """Language and theme are process-wide; every test starts (and leaves) Vietnamese + light."""
    from render_ai import i18n
    from render_ai.desktop.style import set_theme
    i18n.set_language("vi")
    set_theme("light")
    yield
    i18n.set_language("vi")
    set_theme("light")
