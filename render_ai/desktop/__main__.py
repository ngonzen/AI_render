import os
import sys
import tempfile


def selftest() -> int:
    """Packaging check (CI runs RenderAI.exe --selftest): build the window offscreen, walk every step, exit 0."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    os.environ["RENDER_AI_HOME"] = tempfile.mkdtemp(prefix="renderai-selftest-")
    from .main_window import MainWindow, make_app
    from .settings import Settings
    app = make_app(sys.argv)
    w = MainWindow(Settings(), sync=True)
    w.pid = w.pipe.create_project("selftest")
    for i in range(5):
        w.go(i)
    app.processEvents()
    from pathlib import Path

    from ..sketchup import build_rbz
    assert build_rbz(Path(os.environ["RENDER_AI_HOME"]) / "plugin.rbz").stat().st_size > 1000
    import openai  # noqa: F401  - live providers must be bundled too
    from google import genai  # noqa: F401
    print("selftest ok")
    return 0


def main() -> int:
    if "--selftest" in sys.argv:
        return selftest()
    from .main_window import MainWindow, make_app
    app = make_app(sys.argv)
    w = MainWindow()
    w.show()
    w.check_update()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
