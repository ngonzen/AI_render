"""SQLite + local blob store.

Rules enforced here:
- an image file is written atomically (temp + fsync + rename) BEFORE its row is committed;
  if the surrounding transaction rolls back, the file is deleted again;
- run_status (API execution) and review_status (human approval) are separate columns;
- at most one *active* job per dedupe key (partial UNIQUE index), so UI reruns cannot double-submit.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from .errors import StateError
from .images import atomic_write, sniff_format

ACTIVE_JOB_STATES = ("queued", "running", "uncertain", "interrupted")

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY, name TEXT NOT NULL, created_at TEXT NOT NULL);
-- brief / material / light:<group> configs, each saved as an immutable numbered version
CREATE TABLE IF NOT EXISTS versions(
  id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id),
  kind TEXT NOT NULL, n INTEGER NOT NULL, data TEXT NOT NULL, created_at TEXT NOT NULL,
  UNIQUE(project_id, kind, n));
CREATE TABLE IF NOT EXISTS images(
  id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id),
  kind TEXT NOT NULL, path TEXT NOT NULL, sha256 TEXT NOT NULL, fmt TEXT NOT NULL,
  width INTEGER, height INTEGER, parent_id TEXT, role TEXT, meta TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS design_versions(
  id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id),
  code TEXT NOT NULL, n INTEGER NOT NULL, created_at TEXT NOT NULL, UNIQUE(project_id, n));
CREATE TABLE IF NOT EXISTS directions(
  id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id),
  brief_n INTEGER NOT NULL, source TEXT NOT NULL, data TEXT NOT NULL, selected INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS views(
  id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id),
  design_version_id TEXT NOT NULL REFERENCES design_versions(id),
  name TEXT NOT NULL, is_primary INTEGER NOT NULL DEFAULT 0, light_group TEXT NOT NULL DEFAULT 'default',
  lineart_image_id TEXT, original_image_id TEXT, transform TEXT, requested INTEGER NOT NULL DEFAULT 1,
  use_render_fallback INTEGER NOT NULL DEFAULT 0, stale INTEGER NOT NULL DEFAULT 0, stale_reason TEXT,
  created_at TEXT NOT NULL, UNIQUE(design_version_id, name));
CREATE TABLE IF NOT EXISTS regions(
  id TEXT PRIMARY KEY, view_id TEXT NOT NULL REFERENCES views(id),
  code TEXT NOT NULL, name TEXT NOT NULL, material TEXT, color TEXT, finish TEXT,
  visibility TEXT NOT NULL CHECK(visibility IN ('clear','partial','out')),
  box TEXT, shared INTEGER NOT NULL DEFAULT 0, UNIQUE(view_id, code));
-- provenance of material crops: which view/region produced it, so replacing line art can flag consumers
CREATE TABLE IF NOT EXISTS crops(
  id TEXT PRIMARY KEY, project_id TEXT NOT NULL, source_view_id TEXT, region_code TEXT NOT NULL,
  image_id TEXT NOT NULL, source TEXT NOT NULL, valid INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
-- concept / render / post images with their exact inputs
CREATE TABLE IF NOT EXISTS artifacts(
  id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id),
  kind TEXT NOT NULL CHECK(kind IN ('concept','render','post')),
  view_id TEXT, direction_id TEXT, image_id TEXT, parent_id TEXT, retry_of TEXT, job_id TEXT,
  run_status TEXT NOT NULL DEFAULT 'queued',
  review_status TEXT NOT NULL DEFAULT 'pending' CHECK(review_status IN ('pending','approved','rejected')),
  stale INTEGER NOT NULL DEFAULT 0, stale_reason TEXT,
  design_version_id TEXT, material_n INTEGER, light_n INTEGER, light_group TEXT,
  prompt TEXT, model TEXT, inputs TEXT NOT NULL DEFAULT '{}', error TEXT, cost REAL, seconds REAL,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS jobs(
  id TEXT PRIMARY KEY, project_id TEXT NOT NULL, kind TEXT NOT NULL, target TEXT NOT NULL,
  dedupe_key TEXT NOT NULL, status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
  error TEXT, payload TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE UNIQUE INDEX IF NOT EXISTS jobs_active_unique ON jobs(dedupe_key)
  WHERE status IN ('queued','running','uncertain','interrupted');
CREATE TABLE IF NOT EXISTS joint_reviews(
  id TEXT PRIMARY KEY, project_id TEXT NOT NULL, signature TEXT NOT NULL, details TEXT NOT NULL,
  created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS exports(
  id TEXT PRIMARY KEY, project_id TEXT NOT NULL, name TEXT NOT NULL, image_ids TEXT NOT NULL,
  manifest TEXT NOT NULL, zip_path TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY AUTOINCREMENT, project_id TEXT, at TEXT NOT NULL, kind TEXT NOT NULL, detail TEXT);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


class Store:
    def __init__(self, db_path: Path, blob_dir: Path):
        self.db_path = Path(db_path)
        self.blob_dir = Path(blob_dir)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.blob_dir.mkdir(parents=True, exist_ok=True)
        self._local = threading.local()  # one connection + transaction state per thread (Streamlit sessions)
        self._all: list[sqlite3.Connection] = []
        self.conn.executescript(SCHEMA)

    @property
    def conn(self) -> sqlite3.Connection:
        c = getattr(self._local, "conn", None)
        if c is None:
            c = sqlite3.connect(self.db_path, isolation_level=None, timeout=30)
            c.row_factory = sqlite3.Row
            c.execute("PRAGMA foreign_keys=ON")
            c.execute("PRAGMA journal_mode=WAL")
            self._local.conn, self._local.depth, self._local.pending = c, 0, []
            self._all.append(c)
        return c

    @property
    def _depth(self) -> int:
        self.conn
        return self._local.depth

    @_depth.setter
    def _depth(self, v: int) -> None:
        self._local.depth = v

    @property
    def _pending_files(self) -> list[Path]:
        self.conn
        return self._local.pending

    @_pending_files.setter
    def _pending_files(self, v: list[Path]) -> None:
        self._local.pending = v

    def close(self) -> None:
        for c in self._all:
            try:
                c.close()
            except sqlite3.Error:
                pass
        self._all.clear()
        self._local = threading.local()

    # ---- transactions -------------------------------------------------------------------------
    @contextmanager
    def tx(self) -> Iterator["Store"]:
        """Re-entrant IMMEDIATE transaction; files created inside are removed on rollback."""
        outer = self._depth == 0
        if outer:
            self.conn.execute("BEGIN IMMEDIATE")
            self._pending_files = []
        self._depth += 1
        try:
            yield self
        except BaseException:
            self._depth -= 1
            if outer:
                self.conn.execute("ROLLBACK")
                for p in self._pending_files:
                    p.unlink(missing_ok=True)
                self._pending_files = []
            raise
        else:
            self._depth -= 1
            if outer:
                self.conn.execute("COMMIT")
                self._pending_files = []

    # ---- generic helpers ----------------------------------------------------------------------
    def q(self, sql: str, args: tuple | list = ()) -> list[sqlite3.Row]:
        return self.conn.execute(sql, args).fetchall()

    def one(self, sql: str, args: tuple | list = ()) -> sqlite3.Row | None:
        return self.conn.execute(sql, args).fetchone()

    def ex(self, sql: str, args: tuple | list = ()) -> sqlite3.Cursor:
        return self.conn.execute(sql, args)

    def insert(self, table: str, **vals: Any) -> None:
        cols = ", ".join(vals)
        marks = ", ".join("?" for _ in vals)
        self.conn.execute(f"INSERT INTO {table}({cols}) VALUES({marks})", list(vals.values()))

    def update(self, table: str, id_: str, **vals: Any) -> None:
        sets = ", ".join(f"{k}=?" for k in vals)
        self.conn.execute(f"UPDATE {table} SET {sets} WHERE id=?", [*vals.values(), id_])

    def event(self, project_id: str | None, kind: str, detail: str = "") -> None:
        self.conn.execute("INSERT INTO events(project_id, at, kind, detail) VALUES(?,?,?,?)",
                          (project_id, now(), kind, detail))

    # ---- projects & versions ------------------------------------------------------------------
    def create_project(self, name: str) -> str:
        pid = new_id("prj")
        with self.tx():
            self.insert("projects", id=pid, name=name, created_at=now())
            self.event(pid, "project.created", name)
        return pid

    def list_projects(self) -> list[sqlite3.Row]:
        return self.q("SELECT * FROM projects ORDER BY created_at DESC")

    def delete_project(self, project_id: str) -> None:
        """Remove a project with all its rows and image files. Refuses while a job is still active."""
        if self.one("SELECT 1 FROM projects WHERE id=?", (project_id,)) is None:
            raise KeyError(project_id)
        with self.tx():
            busy = self.one("SELECT 1 FROM jobs WHERE project_id=? AND status IN ('queued','running','uncertain','interrupted')",
                            (project_id,))
            if busy:
                raise StateError("Project has jobs in progress or waiting for a decision.")
            self.ex("DELETE FROM regions WHERE view_id IN (SELECT id FROM views WHERE project_id=?)", (project_id,))
            for table in ("views", "artifacts", "directions", "design_versions", "versions", "images", "crops",
                          "jobs", "joint_reviews", "exports"):
                self.ex(f"DELETE FROM {table} WHERE project_id=?", (project_id,))
            self.event(project_id, "project.deleted")
            self.ex("DELETE FROM projects WHERE id=?", (project_id,))
        folder = self.blob_dir / project_id
        if folder.is_dir():
            shutil.rmtree(folder, ignore_errors=True)
        self.ex("DELETE FROM events WHERE project_id=? AND kind!='project.deleted'", (project_id,))

    def add_version(self, project_id: str, kind: str, data: dict) -> int:
        with self.tx():
            row = self.one("SELECT COALESCE(MAX(n),0) m FROM versions WHERE project_id=? AND kind=?",
                           (project_id, kind))
            n = row["m"] + 1
            self.insert("versions", id=new_id("ver"), project_id=project_id, kind=kind, n=n,
                        data=json.dumps(data, ensure_ascii=False, sort_keys=True), created_at=now())
        return n

    def current_version(self, project_id: str, kind: str) -> tuple[int, dict] | None:
        row = self.one("SELECT n, data FROM versions WHERE project_id=? AND kind=? ORDER BY n DESC LIMIT 1",
                       (project_id, kind))
        return (row["n"], json.loads(row["data"])) if row else None

    def get_version(self, project_id: str, kind: str, n: int) -> dict | None:
        row = self.one("SELECT data FROM versions WHERE project_id=? AND kind=? AND n=?", (project_id, kind, n))
        return json.loads(row["data"]) if row else None

    # ---- images -------------------------------------------------------------------------------
    def add_image(self, project_id: str, data: bytes, kind: str, *, width: int, height: int,
                  parent_id: str | None = None, role: str | None = None, meta: dict | None = None) -> str:
        """Write the file first (atomic), then register the row. Call inside tx() for rollback cleanup."""
        iid = new_id("img")
        fmt = sniff_format(data)
        ext = "png" if fmt == "png" else "jpg"
        rel = Path(project_id) / f"{iid}_{kind}.{ext}"
        path = self.blob_dir / rel
        atomic_write(path, data)
        self._pending_files.append(path)
        try:
            self.insert("images", id=iid, project_id=project_id, kind=kind, path=str(rel),
                        sha256=hashlib.sha256(data).hexdigest(), fmt=fmt, width=width, height=height,
                        parent_id=parent_id, role=role, meta=json.dumps(meta or {}), created_at=now())
        except BaseException:
            path.unlink(missing_ok=True)
            raise
        return iid

    def image_row(self, image_id: str) -> sqlite3.Row:
        row = self.one("SELECT * FROM images WHERE id=?", (image_id,))
        if row is None:
            raise KeyError(image_id)
        return row

    def image_bytes(self, image_id: str) -> bytes:
        return (self.blob_dir / self.image_row(image_id)["path"]).read_bytes()
