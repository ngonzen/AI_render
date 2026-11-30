"""Geometry and consistency checks of renders against the original line art.

Everything is measured in the ORIGINAL camera frame: results are restored from any canvas padding
(FrameTransform) first, so only known scale/padding is ever undone - nothing is guessed.
Pilot thresholds from the brief: <= 1 % of the image diagonal per landmark, >= 6 landmarks per view.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from PIL import Image

TOL_PCT = 1.0
MIN_LANDMARKS = 6
MIN_SHARED_DETAILS = 3


def _lines(img: Image.Image) -> np.ndarray:
    """Dark-line strength 0..1 for line art; gradient strength for renders."""
    g = np.asarray(img.convert("L"), dtype=np.float32) / 255.0
    gy, gx = np.gradient(g)
    mag = np.hypot(gx, gy)
    return mag / (mag.max() + 1e-6)


@dataclass
class LandmarkResult:
    name: str
    detail: str
    offset_px: float
    offset_pct: float
    score: float
    ok: bool


@dataclass
class ViewGeometry:
    view: str
    results: list[LandmarkResult] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)

    @property
    def n_ok(self) -> int:
        return sum(r.ok for r in self.results)

    @property
    def ok(self) -> bool:
        return not self.reasons

    def worst_pct(self) -> float:
        return max((r.offset_pct for r in self.results), default=0.0)


def landmark_offset(ref_edges: np.ndarray, out_edges: np.ndarray, x: float, y: float, *, patch: int = 40,
                    search: int = 24) -> tuple[float, float, float]:
    """Best (dx, dy, score) that aligns the line-art patch around (x, y) with the render's edges."""
    h, w = ref_edges.shape
    x, y = int(round(x)), int(round(y))
    x0, x1, y0, y1 = max(0, x - patch), min(w, x + patch), max(0, y - patch), min(h, y + patch)
    tpl = ref_edges[y0:y1, x0:x1]
    if tpl.size == 0 or tpl.max() < 1e-3:
        return 0.0, 0.0, 0.0
    tpl = tpl - tpl.mean()
    best = (0.0, 0.0, -1e9)
    tn = np.linalg.norm(tpl) + 1e-6
    for dy in range(-search, search + 1):
        for dx in range(-search, search + 1):
            ya, yb, xa, xb = y0 + dy, y1 + dy, x0 + dx, x1 + dx
            if ya < 0 or xa < 0 or yb > h or xb > w:
                continue
            win = out_edges[ya:yb, xa:xb]
            wn = win - win.mean()
            score = float((tpl * wn).sum() / (tn * (np.linalg.norm(wn) + 1e-6)))
            if score > best[2] + 1e-9 or (abs(score - best[2]) <= 1e-9 and math.hypot(dx, dy) < math.hypot(best[0], best[1])):
                best = (float(dx), float(dy), score)
    return best


def corner_strength(gray: np.ndarray, x: float, y: float, patch: int = 40) -> float:
    """0..1: how much the patch has structure in BOTH axes. A point on a straight edge cannot detect
    sliding along that edge, so such landmarks are rejected instead of silently passing."""
    h, w = gray.shape
    x, y = int(round(x)), int(round(y))
    p = gray[max(0, y - patch):min(h, y + patch), max(0, x - patch):min(w, x + patch)]
    if p.shape[0] < 3 or p.shape[1] < 3:
        return 0.0
    gy, gx = np.gradient(p)
    ex, ey = float(np.abs(gx).sum()), float(np.abs(gy).sum())
    return min(ex, ey) / (max(ex, ey) + 1e-6)


def check_view(view: str, lineart: Image.Image, result: Image.Image, landmarks: list[dict], *,
               required_details: list[str] | None = None, tol_pct: float = TOL_PCT,
               min_landmarks: int = MIN_LANDMARKS, min_score: float = 0.25) -> ViewGeometry:
    """Compare landmarks of the line art with the render (or post image) in the original frame."""
    vg = ViewGeometry(view)
    if result.size != lineart.size:
        vg.reasons.append(f"frame mismatch {result.size} vs {lineart.size}: restore known padding/scale first")
        return vg
    diag = math.hypot(*lineart.size)
    tol_px = tol_pct / 100.0 * diag
    ref, out = _lines(lineart), _lines(result)
    ref_gray = np.asarray(lineart.convert("L"), dtype=np.float32) / 255.0
    search = max(4, int(math.ceil(tol_px * 2)))
    for lm in landmarks:
        if corner_strength(ref_gray, lm["x"], lm["y"]) < 0.2:
            vg.results.append(LandmarkResult(lm["name"], lm.get("detail", ""), diag, 100.0, 0.0, False))  # 100 % = unmeasurable
            vg.reasons.append(f"{lm['name']}: landmark is not corner-like (on a straight edge); pick a corner")
            continue
        dx, dy, score = landmark_offset(ref, out, lm["x"], lm["y"], search=search)
        off = math.hypot(dx, dy)
        vg.results.append(LandmarkResult(lm["name"], lm.get("detail", ""), off, off / diag * 100, score,
                                         off <= tol_px and score >= min_score))
    if len(vg.results) < min_landmarks:
        vg.reasons.append(f"only {len(vg.results)} landmarks (need >= {min_landmarks})")
    for r in vg.results:
        if not r.ok and r.score > 0:
            vg.reasons.append(f"{r.name}: off by {r.offset_pct:.2f}% of diagonal (score {r.score:.2f})")
    for code in required_details or []:
        if not any(r.ok for r in vg.results if r.detail == code):
            vg.reasons.append(f"required detail {code} not confirmed in this view")
    return vg


def shared_details_ok(per_view: dict[str, ViewGeometry], *, min_details: int = MIN_SHARED_DETAILS,
                      min_views: int = 2) -> tuple[bool, list[str]]:
    """At least `min_details` details confirmed from `min_views` different cameras."""
    seen: dict[str, set[str]] = {}
    for view, vg in per_view.items():
        for code in {r.detail for r in vg.results if r.ok and r.detail}:
            seen.setdefault(code, set()).add(view)
    shared = sorted(c for c, v in seen.items() if len(v) >= min_views)
    return len(shared) >= min_details, shared


def color_sync(samples: dict[str, tuple[float, float, float]], threshold: float = 60.0) -> tuple[bool, float]:
    """Mean RGB of the same detail seen from different views must agree (max pairwise distance)."""
    vals = list(samples.values())
    worst = 0.0
    for i in range(len(vals)):
        for j in range(i + 1, len(vals)):
            worst = max(worst, math.dist(vals[i], vals[j]))
    return worst <= threshold, worst


def mean_color(img: Image.Image, box: tuple[float, float, float, float]) -> tuple[float, float, float]:
    w, h = img.size
    x0, y0, x1, y1 = box
    crop = img.crop((int(x0 * w), int(y0 * h), max(int(x0 * w) + 1, int(x1 * w)), max(int(y0 * h) + 1, int(y1 * h))))
    a = np.asarray(crop.convert("RGB"), dtype=np.float32).reshape(-1, 3).mean(axis=0)
    return float(a[0]), float(a[1]), float(a[2])


@dataclass
class RunScore:
    set_id: str
    view: str
    step: str  # "render" | "post"
    geometry_ok: bool
    sync_ok: bool


def acceptance_summary(runs: list[RunScore], *, geo_target: tuple[int, int] = (5, 6)) -> dict:
    """Brief criteria: geometry >= 5/6 runs at each step, and at least one set with 3/3 views passing both."""
    out: dict = {"steps": {}}
    for step in sorted({r.step for r in runs}):
        rs = [r for r in runs if r.step == step]
        ok = sum(r.geometry_ok for r in rs)
        out["steps"][step] = {"geometry_pass": ok, "runs": len(rs), "meets_5_of_6": ok >= geo_target[0] and len(rs) >= geo_target[1]}
    perfect = []
    for sid in sorted({r.set_id for r in runs}):
        rs = [r for r in runs if r.set_id == sid]
        views = {r.view for r in rs}
        if len(views) >= 3 and all(r.geometry_ok and r.sync_ok for r in rs):
            perfect.append(sid)
    out["sets_3_of_3"] = perfect
    out["meets_acceptance"] = bool(perfect) and all(s["meets_5_of_6"] for s in out["steps"].values())
    return out
