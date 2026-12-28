"""In-app update from the project's GitHub releases (tags like v0.2.0 with RenderAI-Setup.exe attached)."""
from __future__ import annotations

import hashlib
import json
import re
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from . import __version__
from .errors import RenderAIError

RELEASES_API = "https://api.github.com/repos/ngonzen/AI_render/releases?per_page=30"
DOWNLOAD_PREFIX = "https://github.com/ngonzen/AI_render/releases/download/"
ASSET = "RenderAI-Setup.exe"


class UpdateError(RenderAIError):
    pass


@dataclass(frozen=True)
class Release:
    version: str
    url: str
    size: int
    sha256: str  # "" when GitHub reports none


def parse_version(tag: str) -> tuple[int, int, int] | None:
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", tag.strip())
    return tuple(int(x) for x in m.groups()) if m else None


def _open(url: str, timeout: int = 20):
    req = urllib.request.Request(url, headers={"User-Agent": "RenderAI-updater", "Accept": "*/*"})
    return urllib.request.urlopen(req, timeout=timeout)


def pick_release(releases: list[dict], current: str = __version__) -> Release | None:
    """Newest published version above `current` that has an installer."""
    best, best_v = None, parse_version(current) or (0, 0, 0)
    for r in releases:
        v = parse_version(str(r.get("tag_name", "")))
        if r.get("draft") or r.get("prerelease") or v is None or v <= best_v:
            continue
        for a in r.get("assets", []):
            url = str(a.get("browser_download_url", ""))
            if a.get("name") == ASSET and url.startswith(DOWNLOAD_PREFIX):
                digest = str(a.get("digest") or "")
                best, best_v = Release(".".join(map(str, v)), url, int(a.get("size") or 0),
                                       digest.removeprefix("sha256:") if digest.startswith("sha256:") else ""), v
    return best


def check(opener=_open) -> Release | None:
    try:
        with opener(RELEASES_API) as r:
            return pick_release(json.load(r))
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        raise UpdateError("Could not check for updates.") from exc


def download(release: Release, folder: Path | None = None, opener=_open) -> Path:
    """Fetch the installer and verify size and checksum before anyone runs it."""
    folder = Path(folder or tempfile.mkdtemp(prefix="renderai-update-"))
    path, digest, size = folder / ASSET, hashlib.sha256(), 0
    try:
        with opener(release.url, 120) as r, path.open("wb") as out:
            while chunk := r.read(1 << 20):
                out.write(chunk)
                digest.update(chunk)
                size += len(chunk)
    except OSError as exc:
        raise UpdateError("Could not download the update.") from exc
    if (release.size and size != release.size) or (release.sha256 and digest.hexdigest() != release.sha256):
        path.unlink(missing_ok=True)
        raise UpdateError("The downloaded update is damaged.")
    return path
