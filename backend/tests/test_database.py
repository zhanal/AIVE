import copy
import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.database import ConflictError, Database


def test_project_persists_and_stale_edit_is_rejected(tmp_path):
    database = Database(tmp_path / "editor.sqlite3")
    project = database.create_project("My first film")
    command = {key: project[key] for key in ("name", "topic", "script", "language", "settings", "version")}
    command["script"] = "Hello from a persisted project."
    saved = database.update_project(project["id"], command)
    assert saved["version"] == 2
    assert Database(database.path).project(project["id"])["script"] == command["script"]
    with pytest.raises(ConflictError):
        database.update_project(project["id"], command)


def test_snapshot_idempotency_and_single_active_job(tmp_path):
    database = Database(tmp_path / "editor.sqlite3")
    project = database.create_project("Snapshot")
    payload = {"project": copy.deepcopy(project), "assets": []}
    job = database.enqueue(project["id"], "render", payload, "request-0001")
    assert database.enqueue(project["id"], "render", payload, "request-0001")["id"] == job["id"]
    with pytest.raises(ConflictError):
        database.enqueue(project["id"], "render", payload, "request-0002")
    project["name"] = "Changed after submission"
    assert database.job(job["id"])["payload"]["project"]["name"] == "Snapshot"
    with pytest.raises(ConflictError):
        database.enqueue(project["id"], "render", {"project": project}, "request-0001")


def test_concurrent_claim_only_returns_job_once(tmp_path):
    database = Database(tmp_path / "editor.sqlite3")
    project = database.create_project("Claim")
    database.enqueue(project["id"], "render", {}, "request-claim")
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: database.claim(), range(4)))
    assert sum(result is not None for result in results) == 1


def test_cancellation_and_interruption_are_terminal(tmp_path):
    database = Database(tmp_path / "editor.sqlite3")
    project = database.create_project("Cancel")
    first = database.enqueue(project["id"], "render", {}, "request-cancel")
    assert not database.cancellation_requested(first["id"])
    assert database.cancel(first["id"])["status"] == "cancelled"
    assert database.cancellation_requested(first["id"])
    assert database.cancellation_requested("missing-job")
    assert database.claim() is None
    second = database.enqueue(project["id"], "render", {}, "request-recover")
    database.claim()
    database.recover_interrupted()
    assert database.job(second["id"])["status"] == "failed"
    assert "Review any external action" in database.job(second["id"])["error"]


def test_legacy_clips_receive_persistent_ids_without_changing_job_snapshots(tmp_path):
    database = Database(tmp_path / "legacy.sqlite3")
    project = database.create_project("Legacy sequence")
    legacy = project["settings"]
    legacy["clips"] = [{"asset_id": "same-source", "start": 1, "duration": 2},
                       {"asset_id": "same-source", "start": 7, "duration": 3}]
    snapshot = {"project": {**project, "settings": copy.deepcopy(legacy)}, "assets": []}
    job = database.enqueue(project["id"], "render", snapshot, "legacy-render")
    with database.connect() as connection:
        connection.execute("UPDATE projects SET settings=? WHERE id=?", (json.dumps(legacy), project["id"]))
        connection.execute("PRAGMA user_version=1")
    upgraded = Database(database.path)
    saved = upgraded.project(project["id"])
    ids = [clip["id"] for clip in saved["settings"]["clips"]]
    assert len(set(ids)) == 2
    assert saved["version"] == project["version"] + 1
    assert [{key: clip[key] for key in ("asset_id", "start", "duration")} for clip in saved["settings"]["clips"]] == legacy["clips"]
    assert upgraded.job(job["id"])["payload"] == snapshot
    assert Database(database.path).project(project["id"]) == saved
    with upgraded.connect() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 2


def test_scene_revision_changes_only_for_edited_scene(tmp_path):
    database = Database(tmp_path / "editor.sqlite3")
    project = database.create_project("Scenes")
    command = {key: project[key] for key in ("name", "topic", "script", "language", "settings", "version")}
    command["settings"]["clips"] = [{"id": "one", "asset_id": "photo", "duration": 3},
                                     {"id": "two", "asset_id": "photo", "duration": 4}]
    saved = database.update_project(project["id"], command)
    command.update(version=saved["version"], settings=saved["settings"])
    command["settings"]["clips"].reverse()
    reordered = database.update_project(project["id"], command)
    assert [clip["revision"] for clip in reordered["settings"]["clips"]] == [1, 1]
    command.update(version=reordered["version"], settings=reordered["settings"])
    command["settings"]["clips"][0]["effect"] = "zoom_in"
    command["settings"]["clips"][1]["revision"] = 999  # Client cannot invent a revision.
    edited = database.update_project(project["id"], command)
    assert [clip["revision"] for clip in edited["settings"]["clips"]] == [2, 1]
