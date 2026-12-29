"""Business logic. No UI imports: Streamlit (app.py) and the pilot CLI both drive this class.

Concepts: a *job* is one API execution (run state). An *artifact* is a concept/render/post image with its
exact inputs. Review state (pending/approved/rejected) is stored separately from run state.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import sqlite3
import time
import zipfile
from typing import Callable

from PIL import Image

from . import prompts
from .config import Config
from .finishing import Finish, apply_finish
from .errors import (ExportBlocked, ImageError, ProviderError, RenderAIError, StateError, UncertainTimeout)
from .images import (FrameTransform, atomic_write, crop_region, encode_png, load_image, pad_to_canvas,
                     paste_region, validate_result_image)
from .providers.base import ImageInput, Providers
from .retry import with_retry
from .sketchup import Scene
from .store import ACTIVE_JOB_STATES, Store, new_id, now

MAX_SAMPLES = 8
MAX_REFERENCES = 3  # style / material pictures; line-art sketches are not counted
DONE_STATES = ("done", "imported")


def _slug(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name.strip()).strip("_") or "view"


def _j(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True)


class Pipeline:
    def __init__(self, cfg: Config, store: Store, providers: Providers, sleep: Callable[[float], None] = time.sleep):
        self.cfg, self.store, self.p, self.sleep = cfg, store, providers, sleep
        self.recover()

    # ======================================================================================== recovery
    def recover(self) -> int:
        """After the app was closed mid-run, running/queued jobs may or may not have produced a billed
        result. They become 'interrupted' and wait for an explicit user decision (never auto-retried)."""
        s = self.store
        with s.tx():
            rows = s.q("SELECT id FROM jobs WHERE status IN ('running','queued')")
            for r in rows:
                s.update("jobs", r["id"], status="interrupted", error="App closed while running", updated_at=now())
                s.ex("UPDATE artifacts SET run_status='interrupted', updated_at=? WHERE job_id=? AND run_status IN "
                     "('running','queued')", (now(), r["id"]))
        return len(rows)

    def pending_decisions(self, project_id: str) -> list[sqlite3.Row]:
        return self.store.q("SELECT * FROM jobs WHERE project_id=? AND status IN ('uncertain','interrupted')",
                            (project_id,))

    def resolve_job(self, job_id: str, action: str) -> str | None:
        """User decision on an uncertain/interrupted job: 'abandon' or 'rerun' (returns the new artifact id)."""
        s = self.store
        job = s.one("SELECT * FROM jobs WHERE id=?", (job_id,))
        if job is None or job["status"] not in ("uncertain", "interrupted"):
            raise StateError("Job is not waiting for a decision.")
        art = s.one("SELECT * FROM artifacts WHERE job_id=?", (job_id,))
        with s.tx():
            s.update("jobs", job_id, status="abandoned", updated_at=now())
            if art:
                s.update("artifacts", art["id"], run_status="abandoned", updated_at=now())
        if action == "abandon" or art is None:
            return None
        return self._rerun(art, json.loads(job["payload"] or "{}"))

    def _rerun(self, art: sqlite3.Row, payload: dict) -> str:
        """Replay the original request (parent concept, edit instruction, crop choice) of the abandoned job."""
        if art["kind"] == "concept":
            return self.generate_concept(art["direction_id"], retry_of=art["id"],
                                         instruction=payload.get("instruction"),
                                         parent_artifact=payload.get("parent_artifact"))
        if art["kind"] == "render" and payload.get("edit_of"):
            return self.edit_render(payload["edit_of"], payload["instruction"], region=payload.get("region"),
                                    retry_of=art["id"])
        if art["kind"] == "render":
            return self.render_view(art["view_id"], retry_of=art["id"], use_crops=payload.get("use_crops", True))
        return self.postprocess_view(art["view_id"], retry_of=art["id"])

    # ======================================================================================== projects
    def create_project(self, name: str) -> str:
        pid = self.store.create_project(name)
        self.new_design_version(pid, "v1")
        return pid

    def delete_project(self, pid: str) -> None:
        self.store.delete_project(pid)

    def save_brief(self, pid: str, brief: dict) -> int:
        return self.store.add_version(pid, "brief", brief)

    def brief(self, pid: str) -> dict:
        cur = self.store.current_version(pid, "brief")
        if not cur:
            raise StateError("No brief saved yet.")
        return cur[1]

    def add_reference(self, pid: str, data: bytes, role: str, name: str = "reference") -> str:
        img = load_image(data, max_bytes=self.cfg.max_image_bytes, max_side=self.cfg.max_image_side)
        with self.store.tx():
            if role != "sketch" and sum(r["role"] != "sketch" for r in self.references(pid)) >= MAX_REFERENCES:
                raise StateError(f"At most {MAX_REFERENCES} reference images per project.")
            return self.store.add_image(pid, data, "reference", width=img.width, height=img.height, role=role,
                                        meta={"name": name})

    def remove_reference(self, image_id: str) -> None:
        """Stop using a reference image. Its file stays: past concepts recorded it as an input."""
        with self.store.tx():
            self.store.ex("UPDATE images SET kind='reference_removed' WHERE id=? AND kind='reference'", (image_id,))

    def references(self, pid: str) -> list[sqlite3.Row]:
        return self.store.q("SELECT * FROM images WHERE project_id=? AND kind='reference' ORDER BY created_at", (pid,))

    def _ref_inputs(self, pid: str) -> list[ImageInput]:
        """Line-art sketches first, then the other references, each tagged with its user-chosen role."""
        rows = sorted(self.references(pid), key=lambda r: (r["role"] != "sketch", r["created_at"]))
        return [ImageInput(self.store.image_bytes(r["id"]), r["role"] or "reference", f"{r['role']}_{i}.png")
                for i, r in enumerate(rows)]

    # ======================================================================================== directions
    def propose_directions(self, pid: str, n: int = 3) -> list[str]:
        brief = self.brief(pid)
        bn = self.store.current_version(pid, "brief")[0]
        try:
            items = with_retry(lambda: self.p.text.propose_directions(brief, self._ref_inputs(pid), n),
                               max_retries=self.cfg.max_retries, sleep=self.sleep)
        except RenderAIError as exc:
            self.store.event(pid, "directions.failed", str(exc)[:200])
            raise
        ids = []
        with self.store.tx():
            for d in items[:n]:
                ids.append(self._add_direction(pid, bn, d, "ai"))
        return ids

    def add_manual_direction(self, pid: str, data: dict) -> str:
        bn = self.store.current_version(pid, "brief")[0] if self.store.current_version(pid, "brief") else 0
        with self.store.tx():
            return self._add_direction(pid, bn, data, "manual")

    def _add_direction(self, pid: str, bn: int, data: dict, source: str) -> str:
        did = new_id("dir")
        self.store.insert("directions", id=did, project_id=pid, brief_n=bn, source=source, data=_j(data),
                          created_at=now())
        return did

    def update_direction(self, did: str, data: dict) -> None:
        with self.store.tx():
            self.store.update("directions", did, data=_j(data))

    def direction(self, did: str) -> dict:
        row = self.store.one("SELECT * FROM directions WHERE id=?", (did,))
        if row is None:
            raise KeyError(did)
        return json.loads(row["data"])

    def directions(self, pid: str) -> list[sqlite3.Row]:
        return self.store.q("SELECT * FROM directions WHERE project_id=? ORDER BY created_at", (pid,))

    def constraints(self, pid: str) -> list[str]:
        """Original hard constraints, shown next to every direction."""
        return list(self.brief(pid).get("must_keep", []))

    def select_directions(self, pid: str, ids: list[str]) -> None:
        if not 1 <= len(ids) <= 3:
            raise StateError("Select between 1 and 3 directions.")
        with self.store.tx():
            self.store.ex("UPDATE directions SET selected=0 WHERE project_id=?", (pid,))
            for i in ids:
                self.store.ex("UPDATE directions SET selected=1 WHERE id=? AND project_id=?", (i, pid))

    def generation_count(self, ids: list[str]) -> int:
        """Image calls that 'generate' would make (shown before spending)."""
        return len(ids)

    # ======================================================================================== jobs core
    def _create_job(self, pid: str, kind: str, target: str, art_fields: dict,
                    payload: dict | None = None) -> tuple[str, str, bool]:
        """Create job + artifact atomically. If an active job exists for (kind,target) return it instead."""
        s, jid, aid = self.store, new_id("job"), new_id("art")
        key = f"{kind}:{target}"
        with s.tx():
            try:
                s.insert("jobs", id=jid, project_id=pid, kind=kind, target=target, dedupe_key=key, status="queued",
                         payload=_j(payload or {}), created_at=now(), updated_at=now())
            except sqlite3.IntegrityError:
                ph = ",".join("?" for _ in ACTIVE_JOB_STATES)
                ex = s.one(f"SELECT id FROM jobs WHERE dedupe_key=? AND status IN ({ph})", (key, *ACTIVE_JOB_STATES))
                a = s.one("SELECT id FROM artifacts WHERE job_id=?", (ex["id"],))
                return ex["id"], (a["id"] if a else ""), False
            s.insert("artifacts", id=aid, project_id=pid, job_id=jid, created_at=now(), updated_at=now(),
                     **art_fields)
        return jid, aid, True

    def _execute(self, jid: str, aid: str, call: Callable[[], bytes], *, image_kind: str,
                 convert: Callable[[Image.Image], Image.Image] | None = None, parent_image: str | None = None) -> bool:
        s = self.store
        art = s.one("SELECT * FROM artifacts WHERE id=?", (aid,))
        calls = {"n": 0}

        def counted() -> bytes:
            calls["n"] += 1
            return call()

        with s.tx():
            s.update("jobs", jid, status="running", updated_at=now())
            s.update("artifacts", aid, run_status="running", updated_at=now())
        t0 = time.monotonic()
        try:
            data = with_retry(counted, max_retries=self.cfg.max_retries, sleep=self.sleep)
            img = validate_result_image(data)
            if convert:
                img = convert(img)
            png = encode_png(img)
            with s.tx():
                iid = s.add_image(art["project_id"], png, image_kind, width=img.width, height=img.height,
                                  parent_id=parent_image, meta={"artifact": aid})
                s.update("artifacts", aid, image_id=iid, run_status="done", error=None,
                         seconds=round(time.monotonic() - t0, 3), updated_at=now())
                s.update("jobs", jid, status="done", attempts=calls["n"], updated_at=now())
                if art["kind"] == "render" and art["view_id"]:
                    s.update("views", art["view_id"], stale=0, stale_reason=None)
            return True
        except UncertainTimeout as exc:
            self._finish_failed(jid, aid, "uncertain", str(exc), calls["n"])
        except (ProviderError, ImageError) as exc:
            self._finish_failed(jid, aid, "failed", str(exc), calls["n"])
        return False

    def _finish_failed(self, jid: str, aid: str, status: str, error: str, attempts: int) -> None:
        with self.store.tx():
            self.store.update("jobs", jid, status=status, error=error[:500], attempts=attempts, updated_at=now())
            self.store.update("artifacts", aid, run_status=status, error=error[:500], updated_at=now())

    def artifact(self, aid: str) -> sqlite3.Row:
        row = self.store.one("SELECT * FROM artifacts WHERE id=?", (aid,))
        if row is None:
            raise KeyError(aid)
        return row

    def artifacts(self, pid: str, kind: str | None = None, view_id: str | None = None) -> list[sqlite3.Row]:
        sql, args = "SELECT * FROM artifacts WHERE project_id=?", [pid]
        if kind:
            sql, args = sql + " AND kind=?", args + [kind]
        if view_id:
            sql, args = sql + " AND view_id=?", args + [view_id]
        return self.store.q(sql + " ORDER BY created_at, rowid", args)

    # ======================================================================================== concepts
    def generate_concepts(self, pid: str, direction_ids: list[str]) -> list[str]:
        self.select_directions(pid, direction_ids)
        return [self.generate_concept(d) for d in direction_ids]

    def generate_concept(self, did: str, *, retry_of: str | None = None, instruction: str | None = None,
                         parent_artifact: str | None = None) -> str:
        row = self.store.one("SELECT * FROM directions WHERE id=?", (did,))
        pid, direction, brief = row["project_id"], json.loads(row["data"]), self.brief(row["project_id"])
        refs = self._ref_inputs(pid)
        parent = self.artifact(parent_artifact) if parent_artifact else None
        images: list[ImageInput] = list(refs)
        if parent:  # edit an existing concept: it goes first, as the picture to change
            images.insert(0, ImageInput(self.store.image_bytes(parent["image_id"]), "concept-to-edit", "concept.png"))
        roles = [(i.role, f"{i.role}") for i in images]
        prompt = prompts.concept_prompt(brief, direction, roles, instruction)
        order = [{"image_id": None, "role": i.role} for i in images]
        mat = self.store.current_version(pid, "material")
        jid, aid, created = self._create_job(
            pid, "concept", f"{did}:{parent_artifact or ''}",
            dict(kind="concept", direction_id=did, parent_id=parent_artifact, retry_of=retry_of, prompt=prompt,
                 model=self.cfg.concept_model, material_n=mat[0] if mat else None,
                 inputs=_j({"mode": "edit" if images else "generate", "images": order, "brief_n": row["brief_n"]})),
            payload={"instruction": instruction, "parent_artifact": parent_artifact})
        if not created:
            return aid
        prov = self.p.concept
        call = (lambda: prov.edit(prompt, images)) if images else (lambda: prov.generate(prompt))
        self._execute(jid, aid, call, image_kind="concept", parent_image=parent["image_id"] if parent else None)
        return aid

    def edit_concept(self, parent_artifact: str, instruction: str) -> str:
        parent = self.artifact(parent_artifact)
        if parent["kind"] != "concept" or parent["run_status"] not in DONE_STATES:
            raise StateError("Only a finished concept can be edited.")
        return self.generate_concept(parent["direction_id"], instruction=instruction, parent_artifact=parent_artifact)

    def import_concept(self, pid: str, data: bytes, name: str = "imported") -> str:
        """Use an existing concept image (no API call)."""
        img = load_image(data, max_bytes=self.cfg.max_image_bytes, max_side=self.cfg.max_image_side)
        did = self.add_manual_direction(pid, {"name": name, "intent": "imported concept", "palette": ["#cccccc"],
                                              "materials": [], "surfaces": [], "lighting": "", "assumptions": [],
                                              "open_questions": []})
        aid = new_id("art")
        with self.store.tx():
            iid = self.store.add_image(pid, encode_png(img), "concept", width=img.width, height=img.height,
                                       meta={"imported": name})
            mat = self.store.current_version(pid, "material")
            self.store.insert("artifacts", id=aid, project_id=pid, kind="concept", direction_id=did, image_id=iid,
                              run_status="imported", material_n=mat[0] if mat else None, created_at=now(),
                              updated_at=now(), inputs=_j({"mode": "import"}))
        return aid

    def set_materials(self, pid: str, table: dict) -> int:
        """New material version. Everything built on the old table is flagged stale."""
        n = self.store.add_version(pid, "material", table)
        with self.store.tx():
            self._flag_where("project_id=? AND kind IN ('render','post') AND (material_n IS NULL OR material_n<>?)",
                             (pid, n), "material table changed")
            self._flag_where("project_id=? AND kind='concept' AND review_status='approved' AND material_n<>?",
                             (pid, n), "material table changed")
            self._invalidate_primary_crops(pid, "material table changed")
        return n

    def approve_concept(self, aid: str) -> None:
        a = self.artifact(aid)
        if a["kind"] != "concept" or a["run_status"] not in DONE_STATES or not a["image_id"]:
            raise StateError("Only a finished concept image can be approved.")
        mat = self.store.current_version(a["project_id"], "material")
        if mat is None:
            raise StateError("Save the material table before approving a concept.")
        pid = a["project_id"]
        with self.store.tx():
            prev = self.store.q("SELECT id FROM artifacts WHERE project_id=? AND kind='concept' AND "
                                "review_status='approved' AND id<>?", (pid, aid))
            if prev:
                self.store.ex("UPDATE artifacts SET review_status='pending' WHERE project_id=? AND kind='concept' "
                              "AND id<>?", (pid, aid))
                self._flag_where("project_id=? AND kind IN ('render','post')", (pid,), "approved concept changed")
                self._invalidate_primary_crops(pid, "approved concept changed")
            self.store.update("artifacts", aid, review_status="approved", material_n=mat[0], stale=0,
                              stale_reason=None, updated_at=now())

    def approved_concept(self, pid: str) -> sqlite3.Row | None:
        return self.store.one("SELECT * FROM artifacts WHERE project_id=? AND kind='concept' AND "
                              "review_status='approved'", (pid,))

    # ======================================================================================== staleness
    def _flag_where(self, where: str, args: tuple, reason: str) -> list[str]:
        """Flag matching artifacts, then cascade to everything built from a flagged render: its post images and
        the other views' renders that were synced to it."""
        s = self.store
        ids = [r["id"] for r in s.q(f"SELECT id FROM artifacts WHERE stale=0 AND {where}", args)]
        for i in ids:
            s.ex("UPDATE artifacts SET stale=1, stale_reason=? WHERE id=?", (reason, i))
        for i in ids:  # grows while iterating: primary render -> synced render -> its post image
            for r in s.q("SELECT id FROM artifacts WHERE kind='post' AND parent_id=? AND stale=0", (i,)):
                s.ex("UPDATE artifacts SET stale=1, stale_reason=? WHERE id=?", (f"{reason} (via render)", r["id"]))
                ids.append(r["id"])
            for r in self._synced_to(i):
                s.ex("UPDATE artifacts SET stale=1, stale_reason=? WHERE id=?", (reason, r["id"]))
                ids.append(r["id"])
        return ids

    def _synced_to(self, aid: str) -> list[sqlite3.Row]:
        """Current renders that used this render as their materials/light reference."""
        rows = self.store.q("SELECT id, inputs FROM artifacts WHERE kind='render' AND stale=0 AND inputs LIKE ?",
                            (f'%"{aid}"%',))
        return [r for r in rows if json.loads(r["inputs"]).get("sync_render_id") == aid]

    def _primary_render_changed(self, view_id: str, keep: sqlite3.Row | None) -> None:
        """The approved render of the primary view is now `keep` (None: there is none). Flag renders synced to any
        other render of that view and drop the samples that were cut from one."""
        reason = "primary render changed"
        for old in self.store.q("SELECT id FROM artifacts WHERE kind='render' AND view_id=?", (view_id,)):
            if keep is None or old["id"] != keep["id"]:
                for r in self._synced_to(old["id"]):
                    self._flag_where("id=?", (r["id"],), reason)
        for c in self.store.q("SELECT c.id, i.parent_id FROM crops c JOIN images i ON i.id=c.image_id "
                              "WHERE c.source_view_id=? AND c.source='primary_crop' AND c.valid=1", (view_id,)):
            if keep is None or c["parent_id"] != keep["image_id"]:
                self._invalidate_crop(c["id"], reason, spare=keep["id"] if keep is not None else None)

    def accept_stale(self, aid: str) -> None:
        """Explicit user decision: keep this artifact although an input changed."""
        with self.store.tx():
            self.store.update("artifacts", aid, stale=0, stale_reason=None, updated_at=now())
            self.store.event(self.artifact(aid)["project_id"], "stale.accepted", aid)

    # ======================================================================================== design / views
    def new_design_version(self, pid: str, code: str) -> str:
        """A changed SketchUp design = a new design version. Views are re-created empty for review."""
        s, did = self.store, new_id("dsn")
        with s.tx():
            prev = s.one("SELECT * FROM design_versions WHERE project_id=? ORDER BY n DESC LIMIT 1", (pid,))
            n = (prev["n"] + 1) if prev else 1
            s.insert("design_versions", id=did, project_id=pid, code=code, n=n, created_at=now())
            if prev:
                for v in s.q("SELECT * FROM views WHERE design_version_id=?", (prev["id"],)):
                    vid = new_id("view")
                    s.insert("views", id=vid, project_id=pid, design_version_id=did, name=v["name"],
                             is_primary=v["is_primary"], light_group=v["light_group"], requested=v["requested"],
                             stale=1, stale_reason="new design version: import line art and review",
                             created_at=now())
                    for r in s.q("SELECT * FROM regions WHERE view_id=?", (v["id"],)):
                        s.insert("regions", id=new_id("reg"), view_id=vid, code=r["code"], name=r["name"],
                                 material=r["material"], color=r["color"], finish=r["finish"],
                                 visibility=r["visibility"], box=r["box"], shared=r["shared"])
                self._flag_where("project_id=? AND kind IN ('render','post')", (pid,), "new design version")
                self._invalidate_primary_crops(pid, "new design version")
        return did

    def current_design(self, pid: str) -> sqlite3.Row:
        return self.store.one("SELECT * FROM design_versions WHERE project_id=? ORDER BY n DESC LIMIT 1", (pid,))

    def views(self, pid: str, all_versions: bool = False) -> list[sqlite3.Row]:
        if all_versions:
            return self.store.q("SELECT * FROM views WHERE project_id=? ORDER BY created_at, rowid", (pid,))
        d = self.current_design(pid)
        return self.store.q("SELECT * FROM views WHERE design_version_id=? ORDER BY is_primary DESC, created_at, rowid",
                            (d["id"],))

    def view(self, vid: str) -> sqlite3.Row:
        return self.store.one("SELECT * FROM views WHERE id=?", (vid,))

    def add_view(self, pid: str, name: str, data: bytes, *, primary: bool = False, light_group: str = "default",
                 canvas: tuple[int, int] | None = None, camera: dict | None = None) -> str:
        """Import one camera export. The original bytes are kept; a normalised PNG is what gets sent."""
        s, d = self.store, self.current_design(pid)
        img = load_image(data, max_bytes=self.cfg.max_image_bytes, max_side=self.cfg.max_image_side)
        existing = s.one("SELECT id FROM views WHERE design_version_id=? AND name=?", (d["id"], name))
        tf = None
        send = img
        if canvas:
            send, tf = pad_to_canvas(img, *canvas)
        with s.tx():
            oid = s.add_image(pid, data, "lineart_original", width=img.width, height=img.height, meta={"view": name})
            lid = s.add_image(pid, encode_png(img), "lineart", width=img.width, height=img.height, parent_id=oid,
                              meta={"view": name, **({"camera": camera} if camera else {})})
            if primary:
                self._drop_primary(d["id"], keep=existing["id"] if existing else None)
            if existing:
                vid = existing["id"]
                s.update("views", vid, original_image_id=oid, lineart_image_id=lid,
                         transform=_j(tf.to_dict()) if tf else None, is_primary=int(primary), light_group=light_group)
                self._after_lineart_replaced(vid, name)
            else:
                vid = new_id("view")
                s.insert("views", id=vid, project_id=pid, design_version_id=d["id"], name=name, is_primary=int(primary),
                         light_group=light_group, lineart_image_id=lid, original_image_id=oid,
                         transform=_j(tf.to_dict()) if tf else None, created_at=now())
        return vid

    def _drop_primary(self, design_id: str, keep: str | None) -> None:
        for old in self.store.q("SELECT id FROM views WHERE design_version_id=? AND is_primary=1", (design_id,)):
            if old["id"] != keep:
                self._primary_render_changed(old["id"], None)
        self.store.ex("UPDATE views SET is_primary=0 WHERE design_version_id=?", (design_id,))

    def import_scenes(self, pid: str, scenes: list[Scene], *, primary: str | None = None,
                      light_group: str = "default", canvas: tuple[int, int] | None = None,
                      new_version: str | None = None) -> dict[str, list[str]]:
        """Import the cameras of a SketchUp export in one transaction (all or nothing). A view with the same name
        keeps its surfaces and light group and is only replaced if its picture changed. `primary` names the main
        view; without it the current main view stays, or the first scene becomes it."""
        for sc in scenes:  # reject the whole export before writing anything
            load_image(sc.data, max_bytes=self.cfg.max_image_bytes, max_side=self.cfg.max_image_side)
        out: dict[str, list[str]] = {"added": [], "updated": [], "unchanged": [], "missing": []}
        with self.store.tx():
            # a new design version starts without line art or padding, so remember how each view was framed
            framed = {v["name"]: json.loads(v["transform"]) for v in self.views(pid) if v["transform"]}
            if new_version:
                self.new_design_version(pid, new_version)
            before = {v["name"]: v for v in self.views(pid)}
            current = next((n for n, v in before.items() if v["is_primary"]), None)
            main = primary or current or (scenes[0].name if scenes else None)
            for sc in scenes:
                old = before.get(sc.name)
                size = canvas
                if sc.name in framed and size is None:
                    t = framed[sc.name]
                    size = (t["canvas_w"], t["canvas_h"])
                if old is not None and self._same_picture(old, sc.data, size):
                    out["unchanged"].append(sc.name)
                    if sc.name == main and not old["is_primary"]:
                        self._drop_primary(old["design_version_id"], keep=old["id"])
                        self.store.update("views", old["id"], is_primary=1)
                    continue
                self.add_view(pid, sc.name, sc.data, primary=sc.name == main,
                              light_group=old["light_group"] if old is not None else light_group,
                              canvas=size, camera=sc.camera)
                out["updated" if old is not None else "added"].append(sc.name)
            names = {sc.name for sc in scenes}
            out["missing"] = [n for n, v in before.items() if n not in names and v["requested"]]
        return out

    def _same_picture(self, view: sqlite3.Row, data: bytes, canvas: tuple[int, int] | None) -> bool:
        if not view["lineart_image_id"]:
            return False
        t = json.loads(view["transform"]) if view["transform"] else None
        if canvas != ((t["canvas_w"], t["canvas_h"]) if t else None):
            return False
        new = load_image(data, max_bytes=self.cfg.max_image_bytes, max_side=self.cfg.max_image_side)
        old = self.lineart(view["id"])
        return new.size == old.size and new.tobytes() == old.tobytes()

    def replace_lineart(self, vid: str, data: bytes) -> None:
        v = self.view(vid)
        canvas = None
        if v["transform"]:
            t = json.loads(v["transform"])
            canvas = (t["canvas_w"], t["canvas_h"])
        self.add_view(v["project_id"], v["name"], data, primary=bool(v["is_primary"]), light_group=v["light_group"],
                      canvas=canvas)

    def _after_lineart_replaced(self, vid: str, name: str) -> None:
        """Same design version, new line art: flag this view and everything that used its crops."""
        s = self.store
        reason = f"line art of '{name}' replaced"
        s.update("views", vid, stale=1, stale_reason=reason)
        self._flag_where("kind IN ('render','post') AND view_id=?", (vid,), reason)
        for c in s.q("SELECT id FROM crops WHERE source_view_id=? AND valid=1", (vid,)):
            self._invalidate_crop(c["id"], reason)

    def _invalidate_primary_crops(self, pid: str, reason: str) -> None:
        """Crops cut from a render of an older concept/material/design must not feed new renders."""
        for c in self.store.q("SELECT id FROM crops WHERE project_id=? AND source='primary_crop' AND valid=1", (pid,)):
            self._invalidate_crop(c["id"], reason)

    def _invalidate_crop(self, crop_id: str, reason: str, spare: str | None = None) -> None:
        s = self.store
        s.ex("UPDATE crops SET valid=0 WHERE id=?", (crop_id,))
        for a in s.q("SELECT id, view_id, inputs FROM artifacts WHERE kind='render'"):
            if a["id"] != spare and crop_id in [i.get("crop_id") for i in json.loads(a["inputs"]).get("images", [])]:
                current = self._is_current_render(a["id"], a["view_id"]) if a["view_id"] else False
                self._flag_where("id=?", (a["id"],), reason)
                if current:  # an outdated attempt must not block the view's newer render
                    s.update("views", a["view_id"], stale=1, stale_reason=reason)

    def _is_current_render(self, aid: str, vid: str) -> bool:
        approved = self.final_render(vid)
        if approved is not None:
            return approved["id"] == aid
        latest = self.store.one("SELECT id FROM artifacts WHERE view_id=? AND kind='render' "
                                "ORDER BY created_at DESC, rowid DESC LIMIT 1", (vid,))
        return latest is not None and latest["id"] == aid

    def set_light_group(self, vid: str, group: str) -> None:
        with self.store.tx():
            self.store.update("views", vid, light_group=group)
            self._flag_where("kind='post' AND view_id=?", (vid,), "light group changed")

    def set_requested(self, vid: str, requested: bool) -> None:
        with self.store.tx():
            self.store.update("views", vid, requested=int(requested))

    def add_region(self, vid: str, code: str, name: str, *, material: str = "", color: str = "", finish: str = "",
                   visibility: str = "clear", box: tuple[float, float, float, float] | None = None,
                   shared: bool = False) -> str:
        rid = new_id("reg")
        with self.store.tx():
            self.store.insert("regions", id=rid, view_id=vid, code=code, name=name, material=material, color=color,
                              finish=finish, visibility=visibility, box=_j(list(box)) if box else None,
                              shared=int(shared))
        return rid

    def set_regions(self, vid: str, rows: list[dict]) -> None:
        """Replace the region list of a view (UI table editor). Changing regions flags the view's renders."""
        v = self.view(vid)
        with self.store.tx():
            old = [(r["code"], r["material"], r["visibility"], r["box"], r["shared"]) for r in self.regions(vid)]
            self.store.ex("DELETE FROM regions WHERE view_id=?", (vid,))
            for r in rows:
                box = r.get("box")
                self.add_region(vid, r["code"], r.get("name") or r["code"], material=r.get("material") or "",
                                color=r.get("color") or "", finish=r.get("finish") or "",
                                visibility=r.get("visibility") or "clear", box=tuple(box) if box else None,
                                shared=bool(r.get("shared")))
            new = [(r["code"], r["material"], r["visibility"], r["box"], r["shared"]) for r in self.regions(vid)]
            if old and new != old:  # regions drive prompts and crops: renders built on the old list are outdated
                reason = f"surfaces of '{v['name']}' changed"
                self._flag_where("kind IN ('render','post') AND view_id=?", (vid,), reason)
                self.store.update("views", vid, stale=1, stale_reason=reason)

    def regions(self, vid: str) -> list[sqlite3.Row]:
        return self.store.q("SELECT * FROM regions WHERE view_id=? ORDER BY code", (vid,))

    def lineart(self, vid: str) -> Image.Image:
        v = self.view(vid)
        if not v["lineart_image_id"]:
            raise StateError(f"View '{v['name']}' has no line art yet.")
        return load_image(self.store.image_bytes(v["lineart_image_id"]), max_bytes=10**9, max_side=10**5)

    # ======================================================================================== crops / samples
    def crop_samples(self, render_aid: str) -> list[str]:
        """Crop approved surfaces of the approved primary render into reusable material samples."""
        a = self.artifact(render_aid)
        v = self.view(a["view_id"]) if a["view_id"] else None
        if not v or a["kind"] != "render" or not v["is_primary"]:
            raise StateError("Samples are cropped from the primary view's render.")
        if a["review_status"] != "approved" or a["stale"]:
            raise StateError("Approve the primary render (and make sure it is not stale) before cropping samples.")
        img = load_image(self.store.image_bytes(a["image_id"]), max_bytes=10**9, max_side=10**5)
        out = []
        with self.store.tx():
            for r in self.regions(v["id"]):
                if r["visibility"] == "out" or not r["box"]:
                    continue
                for old in self.store.q("SELECT id FROM crops WHERE source_view_id=? AND region_code=? AND valid=1",
                                        (v["id"], r["code"])):
                    self._invalidate_crop(old["id"], f"sample {r['code']} replaced")
                c = crop_region(img, tuple(json.loads(r["box"])), margin=0.05)
                iid = self.store.add_image(v["project_id"], encode_png(c), "crop", width=c.width, height=c.height,
                                           parent_id=a["image_id"], meta={"region": r["code"]})
                cid = new_id("crp")
                self.store.insert("crops", id=cid, project_id=v["project_id"], source_view_id=v["id"],
                                  region_code=r["code"], image_id=iid, source="primary_crop", created_at=now())
                out.append(cid)
        return out

    def add_loose_sample(self, pid: str, region_code: str, data: bytes) -> str:
        """Approved stand-alone sample for a material hidden in the primary view."""
        img = load_image(data, max_bytes=self.cfg.max_image_bytes, max_side=self.cfg.max_image_side)
        with self.store.tx():
            for old in self.store.q("SELECT id FROM crops WHERE project_id=? AND region_code=? AND source='loose' "
                                    "AND valid=1", (pid, region_code)):
                self._invalidate_crop(old["id"], f"sample {region_code} replaced")
            iid = self.store.add_image(pid, encode_png(img), "crop", width=img.width, height=img.height,
                                       meta={"region": region_code, "loose": True})
            cid = new_id("crp")
            self.store.insert("crops", id=cid, project_id=pid, source_view_id=None, region_code=region_code,
                              image_id=iid, source="loose", created_at=now())
        return cid

    def crops(self, pid: str, valid_only: bool = True) -> list[sqlite3.Row]:
        sql = "SELECT * FROM crops WHERE project_id=?" + (" AND valid=1" if valid_only else "")
        return self.store.q(sql, (pid,))

    # ======================================================================================== render
    def render_view(self, vid: str, *, use_crops: bool = True, retry_of: str | None = None) -> str:
        s, v = self.store, self.view(vid)
        pid = v["project_id"]
        concept = self.approved_concept(pid)
        if concept is None:
            raise StateError("Approve a concept before rendering views.")
        if concept["stale"]:
            raise StateError("The approved concept is stale (material table changed): approve it again.")
        mat = s.current_version(pid, "material")
        lineart = self.lineart(vid)
        tf = FrameTransform.from_dict(json.loads(v["transform"])) if v["transform"] else None
        sent = tf.apply(lineart) if tf else lineart

        images = [ImageInput(encode_png(sent), "lineart-target", f"{_slug(v['name'])}_lineart.png"),
                  ImageInput(s.image_bytes(concept["image_id"]), "concept", "concept.png")]
        order = [{"image_id": v["lineart_image_id"], "role": "lineart-target"},
                 {"image_id": concept["image_id"], "role": "concept", "concept_id": concept["id"]}]
        desc = [("lineart-target", f"line drawing of view '{v['name']}' (geometry and camera)"),
                ("concept", "approved concept (palette, materials, mood only)")]
        main = self.sync_source(vid) if use_crops else None
        if main:
            mv, mr = main
            images.append(ImageInput(s.image_bytes(mr["image_id"]), "primary-render", "primary_render.png"))
            order.append({"image_id": mr["image_id"], "role": "primary-render"})
            what = "materials, colours and lighting" if mv["light_group"] == v["light_group"] else "materials only"
            desc.append(("primary-render", f"approved render of the main view '{mv['name']}': match its {what}; "
                                           "it shows another camera, so never copy its geometry or framing"))
        fixed = len(images)
        regions = [dict(r) for r in self.regions(vid) if r["visibility"] != "out"]
        if use_crops:
            used = set()
            for r in regions:
                if len(images) >= fixed + MAX_SAMPLES:
                    break
                c = self._crop_for(pid, r["code"])
                if c and c["id"] not in used:
                    used.add(c["id"])
                    images.append(ImageInput(s.image_bytes(c["image_id"]), f"sample-{r['code']}", f"{r['code']}.png"))
                    order.append({"image_id": c["image_id"], "role": f"sample-{r['code']}", "crop_id": c["id"]})
                    desc.append((f"sample-{r['code']}", f"close-up material sample for surface {r['code']} {r['name']}"))
        direction = self.direction(concept["direction_id"]) if concept["direction_id"] else {}
        prompt = prompts.render_prompt(v["name"], desc, direction, regions, mat[1] if mat else None)
        jid, aid, created = self._create_job(
            pid, "render", vid,
            dict(kind="render", view_id=vid, parent_id=concept["id"], retry_of=retry_of, prompt=prompt,
                 model=self.cfg.render_model, design_version_id=v["design_version_id"],
                 material_n=mat[0] if mat else None,
                 inputs=_j({"concept_id": concept["id"], "images": order, "frame": tf.to_dict() if tf else None,
                            "use_crops": use_crops, "sync_render_id": main[1]["id"] if main else None})),
            payload={"use_crops": use_crops})
        if not created:
            return aid
        prov = self.p.render
        size = lineart.size

        def convert(img: Image.Image) -> Image.Image:
            if tf:
                return tf.restore(img)
            if img.size != size:
                if abs(img.width / img.height - size[0] / size[1]) > 0.02:
                    raise ImageError(f"Render aspect {img.width}x{img.height} differs from camera frame {size}.")
                return img.resize(size, Image.LANCZOS)
            return img

        self._execute(jid, aid, lambda: prov.edit(prompt, images), image_kind="render", convert=convert,
                      parent_image=v["lineart_image_id"])
        return aid

    def edit_render(self, aid: str, instruction: str, *, region: str | None = None,
                    retry_of: str | None = None) -> str:
        """Change part of a finished render with words. The result is a new render of the same view that still
        needs review. With a region that has a box, only that box is taken from the model's answer."""
        s, src = self.store, self.artifact(aid)
        if src["kind"] != "render" or src["run_status"] != "done" or not src["image_id"]:
            raise StateError("Only a finished render can be edited.")
        if src["stale"]:
            raise StateError("Render the view again before editing an outdated image.")
        instruction = instruction.strip()
        if not instruction:
            raise StateError("Describe the change to make.")
        vid, pid = src["view_id"], src["project_id"]
        target = next((r for r in self.regions(vid) if r["code"] == region), None) if region else None
        box = json.loads(target["box"]) if target is not None and target["box"] else None
        if box and not (0 <= box[0] < box[2] <= 1 and 0 <= box[1] < box[3] <= 1):
            raise StateError(f"The area of surface {region} is invalid.")
        original = load_image(s.image_bytes(src["image_id"]), max_bytes=10**9, max_side=10**5)
        v = self.view(vid)
        tf = FrameTransform.from_dict(json.loads(v["transform"])) if v["transform"] else None
        sent = tf.apply(original) if tf else original
        prompt = prompts.edit_prompt(v["name"], instruction, dict(target) if target is not None else None)
        inputs = {**json.loads(src["inputs"]), "edit": {"of": aid, "instruction": instruction, "region": region}}
        jid, new_aid, created = self._create_job(
            pid, "render", vid,
            dict(kind="render", view_id=vid, parent_id=src["parent_id"], retry_of=retry_of, prompt=prompt,
                 model=self.cfg.render_model, design_version_id=src["design_version_id"],
                 material_n=src["material_n"], inputs=_j(inputs)),
            payload={"edit_of": aid, "instruction": instruction, "region": region})
        if not created:
            return new_aid
        images = [ImageInput(encode_png(sent), "render-to-edit", f"{_slug(v['name'])}_render.png")]

        def convert(img: Image.Image) -> Image.Image:
            if tf:
                img = tf.restore(img)
            elif img.size != original.size:
                if abs(img.width / img.height - original.width / original.height) > 0.02:
                    raise ImageError("Edited image changed the frame aspect ratio.")
                img = img.resize(original.size, Image.LANCZOS)
            return paste_region(original, img, tuple(box)) if box else img

        self._execute(jid, new_aid, lambda: self.p.render.edit(prompt, images), image_kind="render",
                      convert=convert, parent_image=src["image_id"])
        return new_aid

    def sync_source(self, vid: str) -> tuple[sqlite3.Row, sqlite3.Row] | None:
        """(main view, its approved current render) that another view's render is matched against."""
        v = self.view(vid)
        if v["is_primary"]:
            return None
        main = self.store.one("SELECT * FROM views WHERE design_version_id=? AND is_primary=1",
                              (v["design_version_id"],))
        render = self.final_render(main["id"]) if main else None
        return (main, render) if render else None

    def _crop_for(self, pid: str, code: str) -> sqlite3.Row | None:
        return self.store.one("SELECT * FROM crops WHERE project_id=? AND region_code=? AND valid=1 "
                              "ORDER BY CASE source WHEN 'primary_crop' THEN 0 ELSE 1 END, created_at DESC LIMIT 1",
                              (pid, code))

    def render_plan(self, pid: str) -> tuple[list[str], str | None]:
        """Views 'Render all' should render now, and why others wait. The primary goes first and alone: the other
        views wait for its approved crops. Views that already have an approved, current render are skipped."""
        views = [v for v in self.views(pid) if v["requested"] and v["lineart_image_id"]]
        todo = [v for v in views if self.final_render(v["id"]) is None and not self._render_waiting(v["id"])]
        primary = next((v for v in views if v["is_primary"]), None)
        if primary is not None and self.final_render(primary["id"]) is None and primary["id"] not in {
                v["id"] for v in todo}:
            return [], "primary_waiting"  # its render is running or awaits review: don't pay for another one
        if primary is not None and primary["id"] in {v["id"] for v in todo}:
            others = len(todo) - 1
            return [primary["id"]], ("primary_first" if others else None)
        if primary is not None and not any(c["source"] == "primary_crop" for c in self.crops(pid)):
            return [v["id"] for v in todo], "no_crops"
        return [v["id"] for v in todo], None

    def _render_waiting(self, vid: str) -> bool:
        """The view's latest render is still running/undecided, or finished and waiting for review."""
        a = self.store.one("SELECT * FROM artifacts WHERE view_id=? AND kind='render' "
                           "ORDER BY created_at DESC, rowid DESC LIMIT 1", (vid,))
        if a is None or a["stale"]:
            return False
        return a["run_status"] in ("queued", "running", "uncertain", "interrupted") or (
            a["run_status"] == "done" and a["review_status"] == "pending")

    def retry(self, aid: str) -> str:
        """Run a failed concept/render/post again with the original request (same as a rerun decision)."""
        art = self.artifact(aid)
        if art["run_status"] != "failed":
            raise StateError("Only a failed job can be retried.")
        job = self.store.one("SELECT payload FROM jobs WHERE id=?", (art["job_id"],)) if art["job_id"] else None
        return self._rerun(art, json.loads((job["payload"] if job else None) or "{}"))

    def render_all(self, pid: str) -> list[str]:
        return [self.render_view(v["id"]) for v in self.views(pid) if v["requested"] and v["lineart_image_id"]]

    # ======================================================================================== light / post
    def set_light(self, pid: str, group: str, config: dict) -> int:
        n = self.store.add_version(pid, f"light:{group}", config)
        with self.store.tx():
            self._flag_where("project_id=? AND kind='post' AND light_group=? AND (light_n IS NULL OR light_n<>?)",
                             (pid, group, n), f"light '{group}' changed")
        return n

    def light(self, pid: str, group: str) -> tuple[int, dict]:
        cur = self.store.current_version(pid, f"light:{group}")
        if cur is None:
            raise StateError(f"No lighting configured for group '{group}'.")
        return cur

    def postprocess_view(self, vid: str, *, retry_of: str | None = None) -> str:
        s, v = self.store, self.view(vid)
        pid = v["project_id"]
        render = self.final_render(vid)
        if render is None:
            raise StateError(f"View '{v['name']}' needs an approved, non-stale render before post-processing.")
        ln, light = self.light(pid, v["light_group"])
        images = [ImageInput(s.image_bytes(render["image_id"]), "render-target", f"{_slug(v['name'])}_render.png"),
                  ImageInput(s.image_bytes(v["lineart_image_id"]), "lineart-original", "lineart.png")]
        order = [{"image_id": render["image_id"], "role": "render-target"},
                 {"image_id": v["lineart_image_id"], "role": "lineart-original"}]
        desc = [("render-target", "approved render to adjust"), ("lineart-original", "original line drawing (geometry check)")]
        for o in self.views(pid):  # same group, already finished: lighting reference
            if o["id"] != vid and o["light_group"] == v["light_group"]:
                r2 = self.final_render(o["id"])
                if r2:
                    images.append(ImageInput(s.image_bytes(r2["image_id"]), f"group-{o['name']}", f"{_slug(o['name'])}.png"))
                    order.append({"image_id": r2["image_id"], "role": f"group-{o['name']}"})
                    desc.append((f"group-{o['name']}", f"approved render of '{o['name']}' (same lighting group)"))
        prompt = prompts.post_prompt(v["name"], light, desc)
        jid, aid, created = self._create_job(
            pid, "post", vid,
            dict(kind="post", view_id=vid, parent_id=render["id"], retry_of=retry_of, prompt=prompt,
                 model=self.cfg.post_model, design_version_id=v["design_version_id"], material_n=render["material_n"],
                 light_n=ln, light_group=v["light_group"], inputs=_j({"render_id": render["id"], "images": order})))
        if not created:
            return aid
        size = (self.store.image_row(render["image_id"])["width"], self.store.image_row(render["image_id"])["height"])

        def convert(img: Image.Image) -> Image.Image:
            if img.size != size:
                if abs(img.width / img.height - size[0] / size[1]) > 0.02:
                    raise ImageError("Post-processed image changed the frame aspect ratio.")
                return img.resize(size, Image.LANCZOS)
            return img

        self._execute(jid, aid, lambda: self.p.post.edit(prompt, images), image_kind="post", convert=convert,
                      parent_image=render["image_id"])
        return aid

    def postprocess_group(self, pid: str, group: str) -> list[str]:
        return [self.postprocess_view(v["id"]) for v in self.views(pid)
                if v["requested"] and v["light_group"] == group and self.final_render(v["id"])]

    def final_render(self, vid: str) -> sqlite3.Row | None:
        """Latest approved, non-stale, finished render of a view."""
        return self.store.one("SELECT * FROM artifacts WHERE view_id=? AND kind='render' AND review_status='approved' "
                              "AND stale=0 AND run_status='done' ORDER BY created_at DESC, rowid DESC LIMIT 1", (vid,))

    def set_render_fallback(self, vid: str, enabled: bool) -> None:
        if enabled and self.final_render(vid) is None:
            raise StateError("No approved, non-stale render to fall back to.")
        with self.store.tx():
            self.store.update("views", vid, use_render_fallback=int(enabled))

    # ======================================================================================== review
    def approve(self, aid: str) -> None:
        a = self.artifact(aid)
        if a["kind"] == "concept":
            return self.approve_concept(aid)
        if a["run_status"] != "done" or not a["image_id"]:
            raise StateError("Only a finished image can be approved (run state is separate from review).")
        if a["stale"]:
            raise StateError(f"Artifact is stale ({a['stale_reason']}): regenerate it or accept the stale state.")
        with self.store.tx():
            # approving a new version of a view's render/post supersedes earlier approvals of the same kind
            self.store.ex("UPDATE artifacts SET review_status='pending' WHERE view_id=? AND kind=? AND id<>? "
                          "AND review_status='approved'", (a["view_id"], a["kind"], aid))
            self.store.update("artifacts", aid, review_status="approved", updated_at=now())
            if a["kind"] == "render" and self.view(a["view_id"])["is_primary"]:
                self._primary_render_changed(a["view_id"], a)

    def reject(self, aid: str) -> None:
        with self.store.tx():
            a = self.artifact(aid)
            was_approved = a["review_status"] == "approved"
            self.store.update("artifacts", aid, review_status="rejected", updated_at=now())
            if was_approved and a["kind"] == "render" and self.view(a["view_id"])["is_primary"]:
                self._primary_render_changed(a["view_id"], None)

    # ======================================================================================== joint review
    def shared_detail_codes(self, pid: str) -> list[str]:
        rows = self.store.q(
            "SELECT r.code FROM regions r JOIN views v ON v.id=r.view_id WHERE v.design_version_id=? AND r.shared=1 "
            "AND r.visibility<>'out' GROUP BY r.code HAVING COUNT(DISTINCT v.id)>=2",
            (self.current_design(pid)["id"],))
        return [r["code"] for r in rows]

    def _signature(self, pid: str) -> str:
        cands, _ = self._candidates(pid)
        parts = sorted(f"{vid}:{a['id']}" for vid, (a, _) in cands.items())
        return hashlib.sha256("|".join(parts).encode()).hexdigest()

    def approve_joint(self, pid: str, codes_ok: list[str]) -> str:
        """Joint review of shared details across views. Bound to the exact image set that was reviewed."""
        missing = [c for c in self.shared_detail_codes(pid) if c not in codes_ok]
        if missing:
            raise StateError("Shared details not reviewed: " + ", ".join(missing))
        _, blockers = self._candidates(pid)
        if blockers:
            raise StateError("Cannot review jointly yet: " + "; ".join(blockers))
        jid = new_id("jnt")
        with self.store.tx():
            self.store.insert("joint_reviews", id=jid, project_id=pid, signature=self._signature(pid),
                              details=_j(sorted(codes_ok)), created_at=now())
        return jid

    # ======================================================================================== export
    def _candidates(self, pid: str) -> tuple[dict, list[str]]:
        """Pick the final image of every requested view and list everything that blocks export."""
        s, blockers, out = self.store, [], {}
        concept = self.approved_concept(pid)
        mat = s.current_version(pid, "material")
        if concept is None:
            blockers.append("no approved concept")
        elif concept["stale"] or mat is None or concept["material_n"] != mat[0]:
            blockers.append("approved concept is out of date with the material table")
        views = [v for v in self.views(pid) if v["requested"]]
        if not views:
            blockers.append("no requested views")
        for v in views:
            nm = v["name"]
            if not v["lineart_image_id"]:
                blockers.append(f"view '{nm}' has no line art"); continue
            if v["stale"]:
                blockers.append(f"view '{nm}' needs review ({v['stale_reason']})"); continue
            render = self.final_render(v["id"])
            if render is None:
                blockers.append(f"view '{nm}' has no approved current render"); continue
            ri = json.loads(render["inputs"])
            used_lineart = (ri.get("images") or [{}])[0].get("image_id")
            if used_lineart != v["lineart_image_id"]:
                blockers.append(f"view '{nm}': render was built on an older line art image"); continue
            if (concept and ri.get("concept_id") != concept["id"]) or (mat and render["material_n"] != mat[0]) \
                    or render["design_version_id"] != v["design_version_id"]:
                blockers.append(f"view '{nm}' render mixes design/material/concept versions"); continue
            light = s.current_version(pid, f"light:{v['light_group']}")
            post = s.one("SELECT * FROM artifacts WHERE view_id=? AND kind='post' AND review_status='approved' AND "
                         "stale=0 AND run_status='done' AND parent_id=? ORDER BY created_at DESC, rowid DESC LIMIT 1",
                         (v["id"], render["id"]))
            if post is not None and light and post["light_n"] == light[0] \
                    and post["light_group"] == v["light_group"]:
                out[v["id"]] = (post, "post")
            elif v["use_render_fallback"]:
                out[v["id"]] = (render, "render_fallback")  # user explicitly chose the approved render
            else:
                why = "post-processed image missing, not approved or built with an old lighting config"
                blockers.append(f"view '{nm}': {why}")
        return out, blockers

    def export_blockers(self, pid: str) -> list[str]:
        cands, blockers = self._candidates(pid)
        if not blockers:
            sig = self._signature(pid)
            row = self.store.one("SELECT 1 FROM joint_reviews WHERE project_id=? AND signature=?", (pid, sig))
            if row is None:
                blockers.append("joint review of the whole set is missing or out of date")
        return blockers

    def export(self, pid: str, name: str = "set", finish: Finish | None = None) -> str:
        blockers = self.export_blockers(pid)
        if blockers:
            raise ExportBlocked(blockers)
        cands, _ = self._candidates(pid)
        manifest, files, ids = self._manifest(pid, cands, name)
        if finish and not finish.is_noop:
            manifest["finish"] = finish.to_dict()
            files = {fn: apply_finish(data, finish) for fn, data in files.items()}
        return self._write_export(pid, name, manifest, files, ids)

    def _manifest(self, pid: str, cands: dict, name: str):
        s = self.store
        d, concept, mat = self.current_design(pid), self.approved_concept(pid), s.current_version(pid, "material")
        entries, files, ids = [], {}, []
        for vid, (art, step) in cands.items():
            v = self.view(vid)
            render = art if step != "post" else self.artifact(art["parent_id"])
            fname = f"{_slug(v['name'])}.png"
            lg = s.current_version(pid, f"light:{v['light_group']}")
            steps = ["lineart", "concept", "render"] + (["post"] if step == "post" else [])
            entries.append({
                "view": v["name"], "view_id": vid, "file": fname, "primary": bool(v["is_primary"]),
                "image_id": art["image_id"], "artifact_id": art["id"], "step": step, "steps": steps,
                "camera": {"lineart_image_id": v["lineart_image_id"], "original_image_id": v["original_image_id"],
                           "sketchup": json.loads(s.image_row(v["lineart_image_id"])["meta"]).get("camera"),
                           "transform": json.loads(v["transform"]) if v["transform"] else None},
                "render_artifact_id": render["id"], "render_image_id": render["image_id"],
                "inputs": json.loads(render["inputs"]).get("images", []),
                "light": {"group": v["light_group"], "n": lg[0] if lg else None, "config": lg[1] if lg else None},
            })
            files[fname] = s.image_bytes(art["image_id"])
            ids.append(art["image_id"])
        manifest = {"name": name, "created_at": now(), "project_id": pid,
                    "design_version": {"id": d["id"], "code": d["code"], "n": d["n"]},
                    "material": {"n": mat[0], "table": mat[1]},
                    "concept": {"artifact_id": concept["id"], "image_id": concept["image_id"]},
                    "views": entries, "approved_image_ids": sorted(ids)}
        return manifest, files, ids

    def _write_export(self, pid: str, name: str, manifest: dict, files: dict, ids: list[str]) -> str:
        eid = new_id("exp")
        manifest["export_id"] = eid
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for fn, data in files.items():
                z.writestr(fn, data)
            z.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        rel = f"{pid}/exports/{eid}.zip"
        atomic_write(self.store.blob_dir / rel, buf.getvalue())
        try:
            with self.store.tx():
                self.store.insert("exports", id=eid, project_id=pid, name=name, image_ids=_j(sorted(ids)),
                                  manifest=_j(manifest), zip_path=rel, created_at=now())
        except BaseException:
            (self.store.blob_dir / rel).unlink(missing_ok=True)
            raise
        return eid

    def exports(self, pid: str) -> list[sqlite3.Row]:
        return self.store.q("SELECT * FROM exports WHERE project_id=? ORDER BY created_at DESC, rowid DESC", (pid,))

    def export_zip(self, eid: str) -> bytes:
        row = self.store.one("SELECT zip_path FROM exports WHERE id=?", (eid,))
        return (self.store.blob_dir / row["zip_path"]).read_bytes()

    def reexport(self, eid: str) -> str:
        """Rebuild a historical set exactly from the image ids recorded in its manifest."""
        row = self.store.one("SELECT * FROM exports WHERE id=?", (eid,))
        m = json.loads(row["manifest"])
        finish = Finish(**m.get("finish", {}))
        files = {e["file"]: apply_finish(self.store.image_bytes(e["image_id"]), finish) for e in m["views"]}
        return self._write_export(row["project_id"], row["name"] + " (re-export)", m,
                                  files, [e["image_id"] for e in m["views"]])
