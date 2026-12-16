import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.config import Settings
from app.main import create_app
from app.worker import process_one


@pytest.fixture
def editor(tmp_path):
    settings = Settings(tmp_path, max_upload_bytes=4096)
    application = create_app(settings)
    with TestClient(application, base_url="http://127.0.0.1", headers={"X-Editor-Request": "1"}) as client:
        yield client, application.state.database, settings


def new_project(client, name="Test story"):
    response = client.post("/api/projects", json={"name": name})
    assert response.status_code == 201
    return response.json()


def test_local_guards_and_health(editor):
    client, _, _ = editor
    assert client.get("/health").json()["status"] == "ok"
    assert client.post("/api/projects", json={"name": "x"}, headers={"X-Editor-Request": ""}).status_code == 403
    assert client.post("/api/projects", json={"name": "x"}, headers={"Origin": "https://untrusted.example"}).status_code == 403
    assert client.get("/health", headers={"Host": "untrusted.example"}).status_code == 400
    response = client.options("/api/projects", headers={"Origin": "http://127.0.0.1:3000", "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "x-editor-request,content-type"})
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://127.0.0.1:3000"


def test_script_import_is_a_reviewable_draft(editor):
    client, database, _ = editor
    project = new_project(client)
    url = f"/api/projects/{project['id']}/script/import"
    response = client.post(url, files={"file": ("essay.txt", "Mikołaj Kopernik.\n\nDruga scena.".encode())})
    assert response.status_code == 200, response.text
    assert response.json()["script"] == "Mikołaj Kopernik.\n\nDruga scena."
    assert database.project(project["id"])["script"] == ""
    assert database.project(project["id"])["version"] == project["version"]
    assert client.post(url, files={"file": ("essay.pdf", b"pdf")}).status_code == 400
    assert client.post("/api/projects/missing/script/import", files={"file": ("essay.txt", b"text")}).status_code == 404


def test_edit_stale_version_and_real_image_import(editor):
    client, database, _ = editor
    project = new_project(client)
    buffer = io.BytesIO()
    Image.new("RGB", (64, 64), "red").save(buffer, "PNG")
    upload = client.post(f"/api/projects/{project['id']}/assets", files={"file": ("../../photo.png", buffer.getvalue(), "image/png")})
    assert upload.status_code == 201, upload.text
    asset = upload.json()
    assert asset["name"] == "photo.png" and asset["kind"] == "image"
    assert ".." not in asset["path"]
    assert client.get(f"/api/assets/{asset['id']}/content").content == buffer.getvalue()
    update = {key: project[key] for key in ("name", "topic", "script", "language", "version", "settings")}
    update["settings"]["clips"] = [{"asset_id": asset["id"], "duration": 4}]
    assert client.put(f"/api/projects/{project['id']}", json=update).status_code == 200
    assert client.put(f"/api/projects/{project['id']}", json=update).status_code == 409
    assert database.project(project["id"])["settings"]["clips"][0]["asset_id"] == asset["id"]


def test_upload_failures_leave_no_asset(editor):
    client, database, settings = editor
    project = new_project(client)
    for filename, body, expected in [("test.exe", b"fake", 415), ("empty.png", b"", 400), ("fake.png", b"not an image", 400), ("huge.png", b"x" * 5000, 413)]:
        response = client.post(f"/api/projects/{project['id']}/assets", files={"file": (filename, body)})
        assert response.status_code == expected, response.text
    assert database.assets(project["id"]) == []
    assert not list((settings.data_dir / "projects").glob("**/*.*"))


def test_cross_project_asset_and_unfinished_export_rejected(editor):
    client, database, _ = editor
    project = new_project(client)
    command = {key: project[key] for key in ("name", "topic", "script", "language", "version", "settings")}
    command["settings"]["clips"] = [{"asset_id": "foreign", "duration": 3}]
    assert client.put(f"/api/projects/{project['id']}", json=command).status_code == 400
    job = client.post(f"/api/projects/{project['id']}/jobs", json={"kind": "render", "request_id": "render-test"}).json()
    assert client.get(f"/api/jobs/{job['id']}/video").status_code == 409
    assert client.post(f"/api/jobs/{job['id']}/cancel", json={}).status_code == 200
    assert database.job(job["id"])["status"] == "cancelled"


def test_worker_script_and_http_idempotency_after_project_changes(editor, monkeypatch):
    client, database, settings = editor
    project = new_project(client)
    monkeypatch.setattr("app.worker.generate_script", lambda *_: {"title": "Generated", "narration": "A short story."})
    command = {"kind": "script", "request_id": "script-unique"}
    first = client.post(f"/api/projects/{project['id']}/jobs", json=command)
    assert first.status_code == 202
    assert process_one(database, settings)
    assert database.project(project["id"])["script"] == "A short story."
    second = client.post(f"/api/projects/{project['id']}/jobs", json=command)
    assert second.status_code == 202 and second.json()["id"] == first.json()["id"]
    assert len(database.jobs(project["id"])) == 1
    conflict = client.post(f"/api/projects/{project['id']}/jobs", json={**command, "kind": "render"})
    assert conflict.status_code == 409


def test_worker_does_not_overwrite_concurrent_edit_and_preserves_failures(editor, monkeypatch):
    client, database, settings = editor
    project = new_project(client)
    job = client.post(f"/api/projects/{project['id']}/jobs", json={"kind": "script", "request_id": "script-concurrent"}).json()
    update = {key: project[key] for key in ("name", "topic", "script", "language", "version", "settings")}
    update["script"] = "My own edit"
    database.update_project(project["id"], update)
    monkeypatch.setattr("app.worker.generate_script", lambda *_: {"title": "Generated", "narration": "New words"})
    process_one(database, settings)
    assert database.project(project["id"])["script"] == "My own edit"
    assert database.job(job["id"])["result"]["applied_to_project"] is False
    failed = client.post(f"/api/projects/{project['id']}/jobs", json={"kind": "render", "request_id": "empty-render"}).json()
    process_one(database, settings)
    assert database.job(failed["id"])["status"] == "failed"
    assert database.job(failed["id"])["error"]


def test_saved_project_survives_api_restart(editor):
    client, _, settings = editor
    project = new_project(client)
    with TestClient(create_app(settings), base_url="http://127.0.0.1") as restarted:
        assert restarted.get(f"/api/projects/{project['id']}").json()["project"]["name"] == "Test story"


def test_review_plan_is_read_only_and_apply_uses_server_commands(editor):
    client, database, settings = editor
    project = new_project(client)
    buffer = io.BytesIO()
    Image.new("RGB", (64, 64), "navy").save(buffer, "PNG")
    asset = client.post(f"/api/projects/{project['id']}/assets", files={"file": ("portrait.png", buffer.getvalue(), "image/png")}).json()
    update = {key: project[key] for key in ("name", "topic", "script", "language", "version", "settings")}
    update["settings"]["clips"] = [{"asset_id": asset["id"], "duration": 5}]
    project = client.put(f"/api/projects/{project['id']}", json=update).json()
    endpoint = f"/api/projects/{project['id']}/jobs"
    response = client.post(endpoint, json={"kind": "prompt_plan", "prompt": "Proszę przybliżyć pierwszą scenę i ustawić muzykę na 8%.", "request_id": "plan-review"})
    assert response.status_code == 202
    plan_id = response.json()["id"]
    assert process_one(database, settings)
    assert database.job(plan_id)["status"] == "completed"
    assert database.project(project["id"]) == project
    foreign = new_project(client)
    assert client.post(f"/api/projects/{foreign['id']}/jobs", json={"kind": "prompt_edit", "plan_job_id": plan_id, "request_id": "foreign-plan"}).status_code == 400
    apply = {"kind": "prompt_edit", "plan_job_id": plan_id, "prompt": "Muzyka 99%", "request_id": "apply-reviewed"}
    response = client.post(endpoint, json=apply)
    assert response.status_code == 202
    assert process_one(database, settings)
    changed = database.project(project["id"])
    assert changed["settings"]["music_volume"] == .08
    assert changed["settings"]["clips"][0]["effect"] == "zoom_in"
    # Idempotent retries remain valid; a new request cannot reuse a stale plan.
    assert client.post(endpoint, json=apply).json()["id"] == response.json()["id"]
    rejected = client.post(endpoint, json={**apply, "request_id": "apply-stale"})
    assert rejected.status_code == 409 and "changed after this plan" in rejected.json()["detail"]


def test_clip_nodes_reorder_and_persist_without_changing_queued_render(editor):
    client, database, settings = editor
    project = new_project(client)
    buffer = io.BytesIO()
    Image.new("RGB", (64, 64), "blue").save(buffer, "PNG")
    asset = client.post(f"/api/projects/{project['id']}/assets",
                        files={"file": ("card.png", buffer.getvalue(), "image/png")}).json()
    update = {key: project[key] for key in ("name", "topic", "script", "language", "version", "settings")}
    update["settings"]["clips"] = [{"id": "opening", "asset_id": asset["id"], "start": 0, "duration": 2},
                                   {"id": "closing", "asset_id": asset["id"], "start": 0, "duration": 7}]
    saved = client.put(f"/api/projects/{project['id']}", json=update).json()
    queued = client.post(f"/api/projects/{project['id']}/jobs", json={"kind": "render", "request_id": "ordered-snapshot"}).json()
    update["version"] = saved["version"]
    update["settings"]["clips"].reverse()
    response = client.put(f"/api/projects/{project['id']}", json=update)
    assert response.status_code == 200, response.text
    assert [clip["id"] for clip in response.json()["settings"]["clips"]] == ["closing", "opening"]
    assert [clip["duration"] for clip in response.json()["settings"]["clips"]] == [7, 2]
    assert [clip["id"] for clip in database.job(queued["id"])["payload"]["project"]["settings"]["clips"]] == ["opening", "closing"]
    with TestClient(create_app(settings), base_url="http://127.0.0.1") as restarted:
        assert restarted.get(f"/api/projects/{project['id']}").json()["project"]["settings"]["clips"] == response.json()["settings"]["clips"]


def test_sequence_allows_repeated_assets_but_rejects_duplicate_node_ids_and_over_200(editor):
    client, _, _ = editor
    project = new_project(client)
    buffer = io.BytesIO()
    Image.new("RGB", (64, 64), "green").save(buffer, "PNG")
    asset = client.post(f"/api/projects/{project['id']}/assets",
                        files={"file": ("card.png", buffer.getvalue(), "image/png")}).json()
    update = {key: project[key] for key in ("name", "topic", "script", "language", "version", "settings")}
    # Existing API clients can omit occurrence IDs; each receives a new distinct ID.
    update["settings"]["clips"] = [{"asset_id": asset["id"], "duration": 1} for _ in range(200)]
    response = client.put(f"/api/projects/{project['id']}", json=update)
    assert response.status_code == 200, response.text
    saved = response.json()
    assert len({clip["id"] for clip in saved["settings"]["clips"]}) == 200
    update["version"] = saved["version"]
    update["settings"]["clips"] = saved["settings"]["clips"]
    update["settings"]["clips"][1]["id"] = update["settings"]["clips"][0]["id"]
    assert client.put(f"/api/projects/{project['id']}", json=update).status_code == 422
    update["settings"]["clips"] = [{"asset_id": asset["id"], "duration": 1} for _ in range(201)]
    assert client.put(f"/api/projects/{project['id']}", json=update).status_code == 422
