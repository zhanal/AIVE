import copy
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
    assert database.cancel(first["id"])["status"] == "cancelled"
    assert database.claim() is None
    second = database.enqueue(project["id"], "render", {}, "request-recover")
    database.claim()
    database.recover_interrupted()
    assert database.job(second["id"])["status"] == "failed"
    assert "Review any external action" in database.job(second["id"])["error"]
