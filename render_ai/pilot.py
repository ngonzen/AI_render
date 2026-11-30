"""M0 pilot CLI.

    python -m render_ai.pilot --init-demo pilot_demo            # write a demo manifest + synthetic fixtures
    python -m render_ai.pilot --manifest pilot_demo/manifest.json --out pilot_out          # OFFLINE (stubs)
    python -m render_ai.pilot --manifest my/manifest.json --out pilot_out --live           # real APIs

Offline runs only prove the software flow (inputs/outputs saved per view, metrics computed). Image quality
and API behaviour can only be judged by a --live run with real SketchUp images; the report says so.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from . import demo
from .config import Config
from .geometry import RunScore, acceptance_summary, check_view, color_sync, mean_color, shared_details_ok
from .images import load_image
from .pipeline import Pipeline
from .providers import build_providers
from .providers.stub import build_stub_providers
from .store import Store


def init_demo(dest: Path) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    views = []
    for name in demo.VIEWS:
        (dest / f"{name}.png").write_bytes(demo.lineart_png(name))
        views.append({"name": name, "lineart": f"{name}.png", "primary": name == "front",
                      "light_group": "shopfront", "regions": demo.regions(name), "landmarks": demo.landmarks(name)})
    (dest / "sample_oak.png").write_bytes(demo.sample_png())
    manifest = {
        "name": "bakery-demo", "sets": 2,
        "brief": {"building_type": "tiệm bánh mì", "space": "mặt tiền", "style": "ấm, công nghiệp nhẹ",
                  "brand_colors": ["#c0392b"], "materials": ["gỗ sồi", "thép sơn đỏ"], "lighting": "nắng chiều",
                  "budget": "", "must_keep": ["mép quầy", "khung sắt đỏ C01-C02", "tường A trắng", "hai bồn rửa"]},
        "materials": {"COUNTER": "oak", "C01": "red steel", "C02": "red steel", "A": "white plaster"},
        "reference_images": [{"image": "sample_oak.png", "role": "material-sample"}],
        "light": {"shopfront": {"time": "17:00", "warmth": "warm", "direction": "from left"}},
        "required_details": ["COUNTER", "C01", "C02", "A", "SINK1"],
        "prices_usd_per_image": {"concept": None, "render": None, "post": None},
        "views": views,
    }
    p = dest / "manifest.json"
    p.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


def _save(out: Path, store: Store, image_id: str | None) -> str | None:
    if not image_id:
        return None
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(store.image_bytes(image_id))
    return str(out)


def _run_artifact(pipe: Pipeline, aid: str) -> dict:
    a = pipe.artifact(aid)
    return {"artifact_id": aid, "run_status": a["run_status"], "error": a["error"], "seconds": a["seconds"],
            "model": a["model"], "image_id": a["image_id"],
            "inputs": [i.get("role") for i in json.loads(a["inputs"]).get("images", [])]}


def run_pilot(manifest_path: Path, out_dir: Path, cfg: Config, live: bool) -> dict:
    base = manifest_path.parent
    m = json.loads(manifest_path.read_text(encoding="utf-8"))
    out_dir.mkdir(parents=True, exist_ok=True)
    cfg = Config(**{**cfg.__dict__, "data_dir": out_dir / "data"})
    store = Store(cfg.db_path, cfg.blob_dir)
    providers = build_providers(cfg) if live else build_stub_providers()
    pipe = Pipeline(cfg, store, providers)
    prices = m.get("prices_usd_per_image", {})
    report: dict = {"name": m["name"], "mode": "LIVE" if live else "OFFLINE (stubs)", "models": {
        "text": cfg.text_model, "concept": cfg.concept_model, "render": cfg.render_model, "post": cfg.post_model},
        "concept_modes": {}, "sets": [], "runs": []}
    runs: list[RunScore] = []
    required = m.get("required_details", [])
    t_all = time.monotonic()

    for si in range(int(m.get("sets", 2))):
        sid = f"set{si + 1}"
        pid = pipe.create_project(f"{m['name']}-{sid}")
        pipe.save_brief(pid, m["brief"])
        pipe.set_materials(pid, m["materials"])
        sdir = out_dir / sid
        entry: dict = {"set": sid, "views": {}}

        # 1) concept paths: text only -> with reference image -> with sketch -> edit
        dids = pipe.propose_directions(pid)
        modes = {}
        a_text = pipe.generate_concept(dids[0])
        modes["text_only"] = _run_artifact(pipe, a_text)
        for ref in m.get("reference_images", []):
            pipe.add_reference(pid, (base / ref["image"]).read_bytes(), ref["role"])
        a_ref = pipe.generate_concept(dids[1])
        modes["with_reference"] = _run_artifact(pipe, a_ref)
        primary = next(v for v in m["views"] if v.get("primary"))
        pipe.add_reference(pid, (base / primary["lineart"]).read_bytes(), "sketch")
        a_sketch = pipe.generate_concept(dids[2])
        modes["with_sketch"] = _run_artifact(pipe, a_sketch)
        chosen = a_sketch if pipe.artifact(a_sketch)["run_status"] == "done" else a_text
        a_edit = pipe.edit_concept(chosen, "warmer timber, keep all geometry") if pipe.artifact(chosen)["image_id"] else None
        modes["edit"] = _run_artifact(pipe, a_edit) if a_edit else {"run_status": "skipped"}
        for k, v in modes.items():
            _save(sdir / "concepts" / f"{k}.png", store, v.get("image_id"))
        entry["concept_modes"] = modes
        if si == 0:
            report["concept_modes"] = modes
        pipe.approve_concept(chosen)

        # 2) views, primary first
        ids, lineart = {}, {}
        for v in sorted(m["views"], key=lambda x: not x.get("primary")):
            vid = pipe.add_view(pid, v["name"], (base / v["lineart"]).read_bytes(), primary=bool(v.get("primary")),
                                light_group=v.get("light_group", "default"))
            for r in v.get("regions", []):
                pipe.add_region(vid, r["code"], r["name"], material=r.get("material", ""), visibility=r["visibility"],
                                box=tuple(r["box"]) if r.get("box") else None, shared=r.get("shared", False))
            ids[v["name"]] = vid
            lineart[v["name"]] = pipe.lineart(vid)
        for g, cfgl in m.get("light", {}).items():
            pipe.set_light(pid, g, cfgl)

        # 3) primary render -> approve -> crop samples; other views: concept-only vs with crops
        renders: dict[str, str] = {}
        results: dict[tuple[str, str], dict] = {}

        def measure(view: str, aid: str):
            a = pipe.artifact(aid)
            vmeta = next(x for x in m["views"] if x["name"] == view)
            if not a["image_id"]:
                return {"ok": False, "reasons": [a["error"] or a["run_status"]], "worst_pct": None, "n_ok": 0}, None
            img = load_image(store.image_bytes(a["image_id"]), max_bytes=10**9, max_side=10**5)
            vg = check_view(view, lineart[view], img, vmeta["landmarks"], required_details=required)
            return {"ok": vg.ok, "reasons": vg.reasons[:6], "worst_pct": round(vg.worst_pct(), 3),
                    "n_ok": vg.n_ok, "n_landmarks": len(vg.results)}, vg

        vgs: dict[str, dict] = {"render": {}, "post": {}}
        imgs: dict[str, dict] = {"render": {}, "post": {}}
        for v in sorted(m["views"], key=lambda x: not x.get("primary")):
            name, vid = v["name"], ids[v["name"]]
            vdir = sdir / name
            _save(vdir / "input_lineart.png", store, pipe.view(vid)["lineart_image_id"])
            ve: dict = {}
            if v.get("primary"):
                a = pipe.render_view(vid, use_crops=False)
                ve["render"] = _run_artifact(pipe, a)
                pipe.approve(a)
                pipe.crop_samples(a)
                final = a
            else:
                a0 = pipe.render_view(vid, use_crops=False)
                ve["render_concept_only"] = _run_artifact(pipe, a0)
                ve["render_concept_only"]["geometry"], _ = measure(name, a0)
                _save(vdir / "render_concept_only.png", store, pipe.artifact(a0)["image_id"])
                final = pipe.render_view(vid, use_crops=True)
                ve["render_with_crops"] = _run_artifact(pipe, final)
                pipe.approve(final) if pipe.artifact(final)["run_status"] == "done" else None
            renders[name] = final
            g, vg = measure(name, final)
            ve.setdefault("render_with_crops" if not v.get("primary") else "render", {})["geometry"] = g
            _save(vdir / "render.png", store, pipe.artifact(final)["image_id"])
            vgs["render"][name] = vg
            imgs["render"][name] = pipe.artifact(final)["image_id"]
            entry["views"][name] = ve

        # 4) post-process on approved renders
        for v in m["views"]:
            name, vid = v["name"], ids[v["name"]]
            if pipe.final_render(vid) is None:
                entry["views"][name]["post"] = {"run_status": "skipped", "error": "no approved render"}
                continue
            a = pipe.postprocess_view(vid)
            pe = _run_artifact(pipe, a)
            pe["geometry"], vg = measure(name, a)
            entry["views"][name]["post"] = pe
            _save(sdir / name / "post.png", store, pipe.artifact(a)["image_id"])
            vgs["post"][name] = vg
            imgs["post"][name] = pipe.artifact(a)["image_id"]

        # 5) score: geometry per view/step + colour sync of shared details across views
        for step in ("render", "post"):
            samples: dict[str, dict[str, tuple]] = {}
            for v in m["views"]:
                iid = imgs[step].get(v["name"])
                if not iid:
                    continue
                img = load_image(store.image_bytes(iid), max_bytes=10**9, max_side=10**5)
                for r in v.get("regions", []):
                    if r.get("shared") and r["visibility"] != "out" and r.get("box"):
                        samples.setdefault(r["code"], {})[v["name"]] = mean_color(img, tuple(r["box"]))
            sync_all, worst = True, 0.0
            for code, per in samples.items():
                if len(per) >= 2:
                    ok, w = color_sync(per)
                    sync_all, worst = sync_all and ok, max(worst, w)
            shared_ok, shared = shared_details_ok({k: x for k, x in vgs[step].items() if x})
            entry[f"{step}_sync"] = {"ok": sync_all, "worst_color_distance": round(worst, 1),
                                     "shared_details_confirmed": shared, "shared_details_ok": shared_ok}
            for v in m["views"]:
                vg = vgs[step].get(v["name"])
                runs.append(RunScore(sid, v["name"], step, bool(vg and vg.ok), sync_all and shared_ok))
        report["sets"].append(entry)

    report["acceptance"] = acceptance_summary(runs)
    report["seconds_total"] = round(time.monotonic() - t_all, 2)
    report["cost_usd"] = _cost(store, prices)
    report["live_status"] = (
        "Live run: results above come from the real APIs." if live else
        "PENDING LIVE VERIFICATION: this run used offline stubs. It proves the software flow and metrics "
        "only. SDK payloads, model access and image quality still need a --live run with real keys and "
        "authorised SketchUp images.")
    (out_dir / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "report.md").write_text(_markdown(report), encoding="utf-8")
    store.close()
    return report


def _cost(store: Store, prices: dict) -> dict:
    out = {}
    for kind in ("concept", "render", "post"):
        n = store.one("SELECT COUNT(*) c FROM artifacts WHERE kind=? AND run_status IN ('done','failed','uncertain')",
                      (kind,))["c"]
        p = prices.get(kind)
        out[kind] = {"calls": n, "usd": round(n * p, 4) if p is not None else None}
    return out


def _markdown(r: dict) -> str:
    L = [f"# Pilot report: {r['name']}", "", f"**Mode:** {r['mode']}", "", f"> {r['live_status']}", "",
         "## Models", *[f"- {k}: `{v}`" for k, v in r["models"].items()], "", "## Concept input modes (set 1)",
         "| mode | status | seconds | inputs |", "|---|---|---|---|"]
    for k, v in r["concept_modes"].items():
        L.append(f"| {k} | {v.get('run_status')} | {v.get('seconds')} | {', '.join(v.get('inputs', []) or [])} |")
    L += ["", "## Geometry per view (worst landmark offset, % of image diagonal; limit 1.0)",
          "| set | view | render (concept only) | render (+crops) | post | notes |", "|---|---|---|---|---|---|"]

    def cell(x):
        g = (x or {}).get("geometry")
        return "-" if not g else f"{'PASS' if g['ok'] else 'FAIL'} ({g['worst_pct']})"

    for s in r["sets"]:
        for v, e in s["views"].items():
            main = e.get("render_with_crops") or e.get("render")
            notes = "; ".join(((main or {}).get("geometry") or {}).get("reasons", [])[:1])
            L.append(f"| {s['set']} | {v} | {cell(e.get('render_concept_only'))} | {cell(main)} | "
                     f"{cell(e.get('post'))} | {notes} |")
    L += ["", "## Consistency (shared details)"]
    for s in r["sets"]:
        for step in ("render", "post"):
            c = s[f"{step}_sync"]
            L.append(f"- {s['set']} {step}: colour sync {'OK' if c['ok'] else 'FAIL'} "
                     f"(max distance {c['worst_color_distance']}); shared details confirmed: "
                     f"{', '.join(c['shared_details_confirmed']) or 'none'}")
    a = r["acceptance"]
    L += ["", "## Acceptance (brief section 5)"]
    for step, v in a["steps"].items():
        L.append(f"- {step}: geometry {v['geometry_pass']}/{v['runs']} runs (needs >= 5/6): "
                 f"{'met' if v['meets_5_of_6'] else 'NOT met'}")
    L.append(f"- sets with 3/3 views passing geometry and sync: {', '.join(a['sets_3_of_3']) or 'none'}")
    L.append(f"- overall: **{'MET' if a['meets_acceptance'] else 'NOT MET'}**")
    L += ["", f"Total time: {r['seconds_total']} s", "", "## Cost (calls; USD needs prices in the manifest)"]
    for k, v in r["cost_usd"].items():
        L.append(f"- {k}: {v['calls']} calls, {v['usd'] if v['usd'] is not None else 'n/a'}")
    L += ["", "If acceptance is not met, retry with a region-painted image or mask from the same camera "
          "(brief section 5) and repeat the check."]
    return "\n".join(L) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="render-ai pilot (M0)")
    ap.add_argument("--init-demo", metavar="DIR", help="write demo manifest + synthetic fixtures and exit")
    ap.add_argument("--manifest")
    ap.add_argument("--out", default="pilot_out")
    ap.add_argument("--live", action="store_true", help="call the real APIs (needs RENDER_AI_LIVE=1 and both keys)")
    args = ap.parse_args(argv)
    if args.init_demo:
        print(init_demo(Path(args.init_demo)))
        return 0
    if not args.manifest:
        ap.error("--manifest is required")
    cfg = Config.from_env()
    if args.live and not cfg.live_ready:
        print("Live mode needs RENDER_AI_LIVE=1, OPENAI_API_KEY and GEMINI_API_KEY. Nothing was sent.", file=sys.stderr)
        return 2
    rep = run_pilot(Path(args.manifest), Path(args.out), cfg, args.live)
    print(f"{rep['mode']}: report in {Path(args.out) / 'report.md'}; acceptance "
          f"{'MET' if rep['acceptance']['meets_acceptance'] else 'NOT MET'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
