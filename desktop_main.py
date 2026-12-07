"""Entry point for the packaged Windows app (PyInstaller). Same as `python -m render_ai.desktop`."""
from render_ai.desktop.__main__ import main

if __name__ == "__main__":
    raise SystemExit(main())
