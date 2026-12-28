import hashlib
import io
import json

import pytest

from render_ai import update

URL = update.DOWNLOAD_PREFIX + "v9.0.0/" + update.ASSET


def release(tag, url=URL, **kw):
    return {"tag_name": tag, "assets": [{"name": update.ASSET, "browser_download_url": url, "size": 3, **kw}]}


def test_picks_the_newest_published_installer():
    rels = [release("v0.3.0"), release("v9.0.0"), release("renderAI"), {**release("v10.0.0"), "draft": True},
            release("v11.0.0", url="https://example.com/x.exe"), {"tag_name": "v12.0.0", "assets": []}]
    assert update.pick_release(rels, "0.2.0").version == "9.0.0"
    assert update.pick_release(rels, "9.0.0") is None


def test_download_verifies_the_file(tmp_path):
    def opener(url, timeout=0):
        return io.BytesIO(b"abc")

    good = update.pick_release([release("v9.0.0", digest="sha256:" + hashlib.sha256(b"abc").hexdigest())], "0.1.0")
    assert update.download(good, tmp_path, opener).read_bytes() == b"abc"
    bad = update.pick_release([release("v9.0.0", digest="sha256:" + "0" * 64)], "0.1.0")
    with pytest.raises(update.UpdateError):
        update.download(bad, tmp_path, opener)
    assert not (tmp_path / update.ASSET).exists()


def test_check_wraps_errors():
    assert update.check(lambda url: io.BytesIO(json.dumps([]).encode())) is None
    with pytest.raises(update.UpdateError):
        update.check(lambda url: io.BytesIO(b"not json"))
