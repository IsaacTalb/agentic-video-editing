"""Transactional SQLite storage; only generated IDs are used on disk."""
from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import json
import re
import sqlite3
from uuid import uuid4

from .contract import episode_diff

MIGRATION = """
CREATE TABLE IF NOT EXISTS projects (
 id TEXT PRIMARY KEY, title TEXT NOT NULL, revision INTEGER NOT NULL,
 archived INTEGER NOT NULL DEFAULT 0, updatedAt TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS versions (
 projectId TEXT NOT NULL REFERENCES projects(id), revision INTEGER NOT NULL,
 createdAt TEXT NOT NULL, episode TEXT NOT NULL, PRIMARY KEY(projectId,revision)
);
CREATE TABLE IF NOT EXISTS assets (
 id TEXT PRIMARY KEY, name TEXT NOT NULL, category TEXT NOT NULL, stored TEXT NOT NULL,
 size INTEGER NOT NULL, sha256 TEXT NOT NULL, createdAt TEXT NOT NULL,
 UNIQUE(category,sha256)
);
CREATE TABLE IF NOT EXISTS jobs (
 id TEXT PRIMARY KEY, projectId TEXT NOT NULL, revision INTEGER NOT NULL, quality TEXT NOT NULL,
 idempotencyKey TEXT NOT NULL UNIQUE, state TEXT NOT NULL,
 progress TEXT, error TEXT, cancel INTEGER NOT NULL DEFAULT 0,
 createdAt TEXT NOT NULL, updatedAt TEXT NOT NULL,
 FOREIGN KEY(projectId, revision) REFERENCES versions(projectId,revision)
);
CREATE INDEX IF NOT EXISTS jobs_by_state ON jobs(state, createdAt);
PRAGMA user_version=1;
"""
MIGRATION_2 = """
CREATE TABLE IF NOT EXISTS native_revisions (
 projectId TEXT NOT NULL, revision INTEGER NOT NULL, stored TEXT NOT NULL,
 PRIMARY KEY(projectId,revision), FOREIGN KEY(projectId,revision) REFERENCES versions(projectId,revision)
);
PRAGMA user_version=2;
"""
OUTPUT_TYPES = {
    "final.mp4": "video/mp4", "clean.mp4": "video/mp4", "captions.srt": "text/plain",
    "captions.vtt": "text/vtt", "mix.wav": "audio/wav", "dialogue.wav": "audio/wav", "sfx.wav": "audio/wav", "poster.jpg": "image/jpeg",
    "credits.txt": "text/plain", "qa.json": "application/json",
}


class Problem(Exception):
    def __init__(self, code: int, detail: str, data: dict | None = None):
        self.code, self.detail, self.data = code, detail, data


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def fingerprint(value):
    return sha256(encode(value).encode("utf-8")).hexdigest()


def content_dir(root: Path, *parts: str) -> Path:
    """Never return a path outside this install's explicitly chosen data root."""
    base = root.resolve()
    child = base
    for part in parts:
        if part in {".", ".."} or not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", part):
            raise Problem(400, "Invalid data path.")
        child = child / part
        # is_junction is new in Python 3.12; resolve comparison catches junctions in 3.11.
        if child.is_symlink() or child.resolve() != child:
            raise Problem(409, "Data path is redirected. Check the local data folder.")
    return child


class Store:
    def __init__(self, root: Path):
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        folder = content_dir(self.root, "database")
        folder.mkdir(exist_ok=True, mode=0o700)
        self.path = content_dir(self.root, "database", "studio.sqlite")
        with self.connection() as con:
            version = con.execute("PRAGMA user_version").fetchone()[0]
            if version > 2:
                raise RuntimeError("This workspace needs a newer Studio version.")
            con.execute("PRAGMA journal_mode=WAL")
            if version < 1:
                con.executescript(MIGRATION)
            if version < 2:
                con.executescript(MIGRATION_2)

    @contextmanager
    def connection(self):
        con = sqlite3.connect(self.path, timeout=10)
        con.execute("PRAGMA foreign_keys=ON")
        con.row_factory = sqlite3.Row
        try:
            with con:
                yield con
        finally:
            con.close()

    def _project(self, con, pid):
        row = con.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()
        if row is None:
            raise Problem(404, "Project not found.")
        return {**dict(row), "archived": bool(row["archived"])}

    def _version(self, con, pid, revision):
        row = con.execute("SELECT episode FROM versions WHERE projectId=? AND revision=?", (pid, revision)).fetchone()
        if row is None:
            raise Problem(404, "Project revision not found.")
        return json.loads(row["episode"])

    def _native(self, con, pid, revision):
        row = con.execute("SELECT stored FROM native_revisions WHERE projectId=? AND revision=?", (pid, revision)).fetchone()
        return row[0] if row else None

    def project(self, pid, revision=None):
        with self.connection() as con:
            project = self._project(con, pid)
            selected = revision if revision is not None else project["revision"]
            episode = self._version(con, pid, selected)
            return {**project, "revision": selected, "title": episode["title"], "episode": episode,
                    "hasOpenReel": self._native(con, pid, selected) is not None}

    def projects(self):
        with self.connection() as con:
            return [{**dict(r), "archived": bool(r["archived"])} for r in con.execute("SELECT * FROM projects ORDER BY updatedAt DESC LIMIT 500")]

    def create(self, episode, *, native_from=None):
        pid, timestamp = uuid4().hex, now()
        with self.connection() as con:
            con.execute("INSERT INTO projects VALUES (?,?,1,0,?)", (pid, episode["title"], timestamp))
            con.execute("INSERT INTO versions VALUES (?,1,?,?)", (pid, timestamp, encode(episode)))
            if native_from:
                native = self._native(con, native_from[0], native_from[1])
                if native:
                    con.execute("INSERT INTO native_revisions VALUES (?,1,?)", (pid, native))
        return self.project(pid)

    def versions(self, pid):
        with self.connection() as con:
            self._project(con, pid)
            return [dict(x) for x in con.execute(
                "SELECT revision, createdAt FROM versions WHERE projectId=? ORDER BY revision DESC LIMIT 500", (pid,)
            )]

    def change(self, pid, expected, *, episode=None, source=None, dry_run=False, archived=None):
        with self.connection() as con:
            con.execute("BEGIN IMMEDIATE")
            project = self._project(con, pid)
            if project["revision"] != expected:
                raise Problem(409, "The project changed. Reopen the latest version before editing.", {"currentRevision": project["revision"]})
            previous = self._version(con, pid, expected)
            target = self._version(con, pid, source) if source is not None else (episode or previous)
            diff = episode_diff(previous, target)
            if dry_run:
                return {**project, "episode": target, "diff": diff}
            if diff["lockedShotConflicts"]:
                raise Problem(409, "The edit changes a locked shot. Unlock it explicitly first.", {"diff": diff})
            new_archived = project["archived"] if archived is None else archived
            current_native = self._native(con, pid, expected)
            native = self._native(con, pid, source) if source is not None else current_native
            if previous != target or native != current_native or project["archived"] != new_archived:
                timestamp = now()
                con.execute("INSERT INTO versions VALUES (?,?,?,?)", (pid, expected + 1, timestamp, encode(target)))
                con.execute("UPDATE projects SET title=?,revision=?,archived=?,updatedAt=? WHERE id=?",
                            (target["title"], expected + 1, new_archived, timestamp, pid))
                if native:
                    con.execute("INSERT INTO native_revisions VALUES (?,?,?)", (pid, expected + 1, native))
        return {**self.project(pid), "diff": diff}

    def native_file(self, pid):
        with self.connection() as con:
            project = self._project(con, pid)
            stored = self._native(con, pid, project["revision"])
        if not stored:
            raise Problem(404, "This project has no saved OpenReel package.")
        path = content_dir(self.root, "projects", "native-packages", stored)
        if not path.is_file():
            raise Problem(404, "The saved OpenReel package is missing.")
        return path, project["revision"]

    def save_native(self, pid, expected, temporary, digest):
        with self.connection() as con:
            con.execute("BEGIN IMMEDIATE")
            project = self._project(con, pid)
            if project["revision"] != expected or project["archived"]:
                raise Problem(409, "Reopen the latest unarchived revision before saving.", {"currentRevision": project["revision"]})
            stored = digest + ".oreel"
            if self._native(con, pid, expected) != stored:
                timestamp = now()
                folder = content_dir(self.root, "projects", "native-packages")
                folder.mkdir(exist_ok=True, parents=True, mode=0o700)
                target = content_dir(folder, stored)
                if not target.exists():
                    temporary.replace(target)
                con.execute("INSERT INTO versions SELECT projectId,?, ?,episode FROM versions WHERE projectId=? AND revision=?",
                            (expected + 1, timestamp, pid, expected))
                con.execute("INSERT INTO native_revisions VALUES (?,?,?)", (pid, expected + 1, stored))
                con.execute("UPDATE projects SET revision=?,updatedAt=? WHERE id=?", (expected + 1, timestamp, pid))
        return self.project(pid)

    @staticmethod
    def _job_result(row):
        data = dict(row)
        data.pop("cancel")
        data.pop("idempotencyKey")
        data["progress"] = json.loads(data["progress"]) if data["progress"] else None
        return data

    def job(self, jid):
        with self.connection() as con:
            row = con.execute("SELECT * FROM jobs WHERE id=?", (jid,)).fetchone()
            if not row:
                raise Problem(404, "Job not found.")
            return self._job_result(row)

    def jobs(self):
        with self.connection() as con:
            return [self._job_result(r) for r in con.execute("SELECT * FROM jobs ORDER BY createdAt DESC LIMIT 200")]

    def enqueue(self, req):
        with self.connection() as con:
            con.execute("BEGIN IMMEDIATE")
            project = self._project(con, req.projectId)
            existing = con.execute("SELECT * FROM jobs WHERE idempotencyKey=?", (req.idempotencyKey,)).fetchone()
            if existing is not None:
                if (existing["projectId"], existing["revision"], existing["quality"]) != (req.projectId, req.revision, req.quality):
                    raise Problem(409, "This idempotency key identifies another job.")
                return self._job_result(existing)
            if project["archived"] or req.revision != project["revision"]:
                raise Problem(409, "Open the current unarchived project revision before rendering.")
            if self._native(con, req.projectId, req.revision) is not None:
                raise Problem(409, "This revision contains native OpenReel edits. Export it from OpenReel; an offline template render would discard those edits.")
            if con.execute("SELECT COUNT(*) FROM jobs WHERE state IN ('queued','running')").fetchone()[0] >= 24:
                raise Problem(429, "The local render queue is full.")
            jid, timestamp = uuid4().hex, now()
            con.execute(
                """INSERT INTO jobs (id,projectId,revision,quality,idempotencyKey,state,createdAt,updatedAt)
                VALUES(?,?,?,?,?,'queued',?,?)""",
                (jid, req.projectId, req.revision, req.quality, req.idempotencyKey, timestamp, timestamp)
            )
        return self.job(jid)

    def update_job(self, jid, action):
        self.job(jid)
        with self.connection() as con:
            if action == "cancel":
                con.execute("""UPDATE jobs SET cancel=1, state=CASE WHEN state='queued' THEN 'canceled' ELSE state END,
                            updatedAt=? WHERE id=? AND state IN ('queued','running')""", (now(), jid))
            elif action == "resume":
                con.execute("BEGIN IMMEDIATE")
                if con.execute("SELECT COUNT(*) FROM jobs WHERE state IN ('queued','running')").fetchone()[0] >= 24:
                    raise Problem(429, "The local render queue is full.")
                if not con.execute("""UPDATE jobs SET state='queued',cancel=0,error=NULL,progress=NULL,updatedAt=?
                    WHERE id=? AND state IN ('interrupted','failed','canceled','waiting')""", (now(), jid)).rowcount:
                    raise Problem(409, "Only stopped or failed jobs can be resumed.")
        return self.job(jid)

    def job_cancelled(self, jid):
        with self.connection() as con:
            return bool(con.execute("SELECT cancel FROM jobs WHERE id=?", (jid,)).fetchone()[0])

    def recover(self):
        with self.connection() as con:
            con.execute("UPDATE jobs SET state=CASE WHEN cancel=1 THEN 'canceled' ELSE 'interrupted' END, updatedAt=? WHERE state='running'", (now(),))

    def claim(self):
        with self.connection() as con:
            con.execute("BEGIN IMMEDIATE")
            row = con.execute("SELECT * FROM jobs WHERE state='queued' ORDER BY createdAt,id LIMIT 1").fetchone()
            if not row:
                return None
            con.execute("UPDATE jobs SET state='running',updatedAt=? WHERE id=?", (now(), row["id"]))
            return {**self._job_result(row), "episode": self._version(con, row["projectId"], row["revision"])}

    def job_progress(self, jid, progress):
        with self.connection() as con:
            con.execute("UPDATE jobs SET progress=?,updatedAt=? WHERE id=? AND state='running'", (encode(progress), now(), jid))

    def finish(self, jid, state, error=None):
        with self.connection() as con:
            con.execute("""UPDATE jobs SET state=CASE WHEN cancel=1 AND ?<>'succeeded' THEN 'canceled' ELSE ? END,
                        error=?, updatedAt=? WHERE id=? AND state='running'""", (state, state, error, now(), jid))

    def output(self, jid):
        return content_dir(self.root, "exports", jid)

    def media(self):
        with self.connection() as con:
            return [{k: r[k] for k in r.keys() if k != "stored"} for r in con.execute(
                "SELECT * FROM assets ORDER BY createdAt DESC LIMIT 500"
            )]

    def media_file(self, key):
        with self.connection() as con:
            row = con.execute("SELECT * FROM assets WHERE id=?", (key,)).fetchone()
        if row is None:
            raise Problem(404, "Media not found.")
        path = content_dir(self.root, "library", "originals", row["stored"])
        if not path.is_file():
            raise Problem(404, "Original media is missing.")
        return dict(row), path

    def add_media(self, *, name, ext, category, size, digest, temp):
        folder = content_dir(self.root, "library", "originals")
        folder.mkdir(exist_ok=True, parents=True, mode=0o700)
        with self.connection() as con:
            con.execute("BEGIN IMMEDIATE")
            row = con.execute("SELECT * FROM assets WHERE category=? AND sha256=?", (category, digest)).fetchone()
            if row is None:
                ident = uuid4().hex
                stored = ident + ext
                destination = content_dir(self.root, "library", "originals", stored)
                temp.replace(destination)
                con.execute("INSERT INTO assets VALUES (?,?,?,?,?,?,?)", (ident, name, category, stored, size, digest, now()))
                row = con.execute("SELECT * FROM assets WHERE id=?", (ident,)).fetchone()
            return {k: row[k] for k in row.keys() if k != "stored"}
