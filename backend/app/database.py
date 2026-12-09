"""Small explicit SQLite layer: short transactions, durable jobs, migrations."""

import json
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

from .schemas import EditSettings

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, topic TEXT NOT NULL DEFAULT '',
    script TEXT NOT NULL DEFAULT '', language TEXT NOT NULL DEFAULT 'pl',
    settings TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1,
    created_at REAL NOT NULL, updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS assets (
    id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id),
    name TEXT NOT NULL, kind TEXT NOT NULL, path TEXT NOT NULL UNIQUE,
    size INTEGER NOT NULL, sha256 TEXT NOT NULL, metadata TEXT NOT NULL,
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS assets_project ON assets(project_id);
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id),
    kind TEXT NOT NULL, status TEXT NOT NULL, progress REAL NOT NULL DEFAULT 0,
    phase TEXT NOT NULL DEFAULT 'Queued', payload TEXT NOT NULL,
    result TEXT NOT NULL DEFAULT '{}', error TEXT, cancel_requested INTEGER NOT NULL DEFAULT 0,
    request_id TEXT NOT NULL UNIQUE, created_at REAL NOT NULL, updated_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS jobs_queue ON jobs(status, created_at);
CREATE UNIQUE INDEX IF NOT EXISTS one_active_job_per_project ON jobs(project_id)
WHERE status IN ('queued', 'running');
CREATE TABLE IF NOT EXISTS runtime (key TEXT PRIMARY KEY, value TEXT NOT NULL);
PRAGMA user_version = 1;
"""


class ConflictError(ValueError):
    pass


class Database:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                connection.executescript(SCHEMA)
            # Serialize startup migrations when the API and worker start together.
            connection.execute("BEGIN IMMEDIATE")
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            if version > 2:
                raise RuntimeError("The database is newer than this application. Restore the matching application version.")
            if version == 1:
                for row in connection.execute("SELECT id,settings FROM projects").fetchall():
                    settings = json.loads(row["settings"])
                    changed = False
                    for clip in settings.get("clips", []):
                        if "id" not in clip:
                            clip["id"] = uuid.uuid4().hex
                            changed = True
                    if changed:
                        connection.execute("UPDATE projects SET settings=?,version=version+1 WHERE id=?",
                                           (json.dumps(settings), row["id"]))
                # Historical job snapshots deliberately retain their original inputs.
                connection.execute("PRAGMA user_version=2")

    @contextmanager
    def connect(self):
        connection = sqlite3.connect(self.path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        try:
            yield connection
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    @staticmethod
    def decode(row):
        if row is None:
            return None
        value = dict(row)
        for key in ("settings", "metadata", "payload", "result"):
            if key in value:
                value[key] = json.loads(value[key])
        return value

    def project(self, project_id: str):
        with self.connect() as connection:
            project = self.decode(connection.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone())
            if project:
                # Additive defaults keep older projects readable without rewriting job snapshots.
                project["settings"] = EditSettings.model_validate(project["settings"]).model_dump()
            return project

    def projects(self):
        with self.connect() as connection:
            return [self.decode(row) for row in connection.execute("SELECT * FROM projects ORDER BY updated_at DESC")]

    def create_project(self, name: str):
        project_id, now = uuid.uuid4().hex, time.time()
        with self.connect() as connection:
            connection.execute("INSERT INTO projects(id,name,settings,created_at,updated_at) VALUES(?,?,?,?,?)",
                               (project_id, name, EditSettings(timing_mode="scenes").model_dump_json(), now, now))
        return self.project(project_id)

    def update_project(self, project_id: str, command: dict):
        edit = EditSettings.model_validate(command["settings"])
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute("SELECT settings,version FROM projects WHERE id=?", (project_id,)).fetchone()
            if not row or row["version"] != command["version"]:
                raise ConflictError("This project changed in another operation. Reload before saving.")
            previous = {clip["id"]: clip for clip in json.loads(row["settings"]).get("clips", [])}
            for clip in edit.clips:
                old = previous.get(clip.id)
                changed = old and any(old.get(key, "none" if key == "effect" else None) != getattr(clip, key)
                                      for key in ("asset_id", "start", "duration", "effect"))
                clip.revision = old.get("revision", 1) + int(bool(changed)) if old else 1
            settings = edit.model_dump_json()
            changed = connection.execute(
                "UPDATE projects SET name=?,topic=?,script=?,language=?,settings=?,version=version+1,updated_at=? WHERE id=? AND version=?",
                (command["name"], command["topic"], command["script"], command["language"],
                 settings, time.time(), project_id, command["version"]),
            ).rowcount
            if not changed:
                raise ConflictError("This project changed in another operation. Reload before saving.")
        return self.project(project_id)

    def assets(self, project_id: str):
        with self.connect() as connection:
            return [self.decode(row) for row in connection.execute("SELECT * FROM assets WHERE project_id=? ORDER BY created_at", (project_id,))]

    def asset(self, asset_id: str):
        with self.connect() as connection:
            return self.decode(connection.execute("SELECT * FROM assets WHERE id=?", (asset_id,)).fetchone())

    def add_asset(self, asset: dict, project_limit: int):
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            size = connection.execute("SELECT COALESCE(SUM(size),0) FROM assets WHERE project_id=?", (asset["project_id"],)).fetchone()[0]
            if size + asset["size"] > project_limit:
                raise ValueError("This project has reached its storage limit. Create a new project or reduce input sizes.")
            connection.execute("INSERT INTO assets VALUES(?,?,?,?,?,?,?,?,?)",
                               (asset["id"], asset["project_id"], asset["name"], asset["kind"], asset["path"],
                                asset["size"], asset["sha256"], json.dumps(asset["metadata"]), time.time()))
        return self.asset(asset["id"])

    def update_asset_metadata(self, asset_id: str, metadata: dict):
        with self.connect() as connection:
            connection.execute("UPDATE assets SET metadata=? WHERE id=?", (json.dumps(metadata), asset_id))

    def job(self, job_id: str):
        with self.connect() as connection:
            return self.decode(connection.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone())

    def cancellation_requested(self, job_id: str) -> bool:
        # Rendering polls frequently: do not deserialize a 200-scene snapshot.
        with self.connect() as connection:
            row = connection.execute("SELECT cancel_requested FROM jobs WHERE id=?", (job_id,)).fetchone()
            return row is None or bool(row[0])

    def jobs(self, project_id: str):
        with self.connect() as connection:
            return [self.decode(row) for row in connection.execute("SELECT * FROM jobs WHERE project_id=? ORDER BY created_at DESC", (project_id,))]

    def job_by_request(self, request_id: str):
        with self.connect() as connection:
            return self.decode(connection.execute("SELECT * FROM jobs WHERE request_id=?", (request_id,)).fetchone())

    def enqueue(self, project_id: str, kind: str, payload: dict, request_id: str):
        now, job_id = time.time(), uuid.uuid4().hex
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            previous = self.decode(connection.execute("SELECT * FROM jobs WHERE request_id=?", (request_id,)).fetchone())
            if previous:
                if previous["project_id"] != project_id or previous["kind"] != kind or previous["payload"] != payload:
                    raise ConflictError("The request identifier was already used for different input.")
                return previous
            try:
                connection.execute("INSERT INTO jobs(id,project_id,kind,status,payload,request_id,created_at,updated_at) VALUES(?,?,?,'queued',?,?,?,?)",
                                   (job_id, project_id, kind, json.dumps(payload), request_id, now, now))
            except sqlite3.IntegrityError as error:
                raise ConflictError("A job is already active for this project. Wait or cancel it first.") from error
        return self.job(job_id)

    def claim(self):
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute("SELECT id FROM jobs WHERE status='queued' ORDER BY created_at LIMIT 1").fetchone()
            if row is None:
                return None
            connection.execute("UPDATE jobs SET status='running',phase='Starting',updated_at=? WHERE id=?", (time.time(), row[0]))
        return self.job(row[0])

    def progress(self, job_id: str, amount: float, phase: str):
        with self.connect() as connection:
            connection.execute("UPDATE jobs SET progress=?,phase=?,updated_at=? WHERE id=? AND status='running'",
                               (max(0, min(99, amount)), phase, time.time(), job_id))

    def finish(self, job_id: str, status: str, result: dict | None = None, error: str | None = None):
        if status not in {"completed", "failed", "cancelled"}:
            raise ValueError("Invalid terminal job status.")
        with self.connect() as connection:
            connection.execute("UPDATE jobs SET status=?,progress=?,phase=?,result=?,error=?,updated_at=? WHERE id=?",
                               (status, 100 if status == "completed" else 0, status.capitalize(),
                                json.dumps(result or {}), error, time.time(), job_id))

    def cancel(self, job_id: str):
        with self.connect() as connection:
            connection.execute("UPDATE jobs SET cancel_requested=1,status=CASE WHEN status='queued' THEN 'cancelled' ELSE status END,updated_at=? WHERE id=? AND status IN ('queued','running')",
                               (time.time(), job_id))
        return self.job(job_id)

    def recover_interrupted(self):
        # Called only after this worker has acquired the exclusive OS lock.
        with self.connect() as connection:
            connection.execute("UPDATE jobs SET status='failed',phase='Interrupted',error='The worker stopped before finishing. Review any external action before retrying.',updated_at=? WHERE status='running'", (time.time(),))

    def runtime_set(self, key: str, value: dict):
        with self.connect() as connection:
            connection.execute("INSERT INTO runtime(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, json.dumps(value)))

    def runtime_get(self, key: str):
        with self.connect() as connection:
            row = connection.execute("SELECT value FROM runtime WHERE key=?", (key,)).fetchone()
            return json.loads(row[0]) if row else None

    def runtime_pop(self, key: str):
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute("SELECT value FROM runtime WHERE key=?", (key,)).fetchone()
            connection.execute("DELETE FROM runtime WHERE key=?", (key,))
            return json.loads(row[0]) if row else None

    def checkpoint(self, job_id: str, result: dict):
        with self.connect() as connection:
            connection.execute("UPDATE jobs SET result=?,updated_at=? WHERE id=?", (json.dumps(result), time.time(), job_id))
