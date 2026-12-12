import hashlib
import json
import time
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from app import youtube
from app.config import Settings
from app.database import Database
from app.media import CancelledError
from PIL import Image
from app.schemas import JobRequest


def test_oauth_pkce_state_is_single_use_and_expiring(tmp_path):
    settings = Settings(tmp_path)
    settings.prepare()
    youtube.client_file(settings).write_text(json.dumps({"installed": {
        "client_id": "test.apps.googleusercontent.com", "client_secret": "test-secret",
        "auth_uri": "https://accounts.google.com/o/oauth2/auth", "token_uri": "https://oauth2.googleapis.com/token",
        "redirect_uris": ["http://localhost"]}}), encoding="utf-8")
    database = Database(settings.database)
    response = youtube.begin_authorization(settings, database)
    parameters = parse_qs(urlparse(response["authorization_url"]).query)
    assert parameters["code_challenge_method"] == ["S256"]
    assert parameters["redirect_uri"] == ["http://127.0.0.1:8000/oauth/youtube/callback"]
    state = parameters["state"][0]
    key = "oauth:" + hashlib.sha256(state.encode()).hexdigest()
    assert database.runtime_get(key)["code_verifier"]
    with pytest.raises(ValueError, match="declined"):
        youtube.complete_authorization(settings, database, state, "", "access_denied")
    with pytest.raises(ValueError, match="already used"):
        youtube.complete_authorization(settings, database, state, "fake", "")
    database.runtime_set(key, {"created_at": time.time() - 700, "code_verifier": "fake"})
    with pytest.raises(ValueError, match="expired"):
        youtube.complete_authorization(settings, database, state, "fake", "")


def test_resumable_upload_recovers_after_lost_response_without_duplicate(tmp_path, monkeypatch):
    monkeypatch.setattr(youtube, "CHUNK_SIZE", 4)
    video = tmp_path / "video.mp4"
    video.write_bytes(b"1234567890")
    receipt = tmp_path / "receipt.json"
    metadata = {"snippet": {"title": "Test"}, "status": {"privacyStatus": "private"}}
    server = {"position": 0, "starts": 0, "lost": False, "completed": False}

    def handler(request):
        if request.method == "POST":
            server["starts"] += 1
            assert json.loads(request.content) == metadata
            return httpx.Response(200, headers={"Location": "https://www.googleapis.com/upload/youtube/v3/videos?upload_id=fake"})
        if not request.content:
            if server["completed"]:
                return httpx.Response(200, json={"id": "video_12345"})
            return httpx.Response(308, headers={"Range": f"bytes=0-{server['position'] - 1}"} if server["position"] else {})
        assert request.headers["content-range"].startswith(f"bytes {server['position']}-")
        server["position"] += len(request.content)
        if not server["lost"]:
            server["lost"] = True
            raise httpx.ReadTimeout("Connection lost after server accepted bytes", request=request)
        if server["position"] == 10:
            server["completed"] = True
            return httpx.Response(201, json={"id": "video_12345"})
        return httpx.Response(308, headers={"Range": f"bytes=0-{server['position'] - 1}"})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(httpx.ReadTimeout):
            youtube.upload_resumable(client, video, metadata, receipt, "channel", lambda *_: None, lambda: False)
        result = youtube.upload_resumable(client, video, metadata, receipt, "channel", lambda *_: None, lambda: False)
        again = youtube.upload_resumable(client, video, metadata, receipt, "channel", lambda *_: None, lambda: False)
        assert result["video_id"] == again["video_id"] == "video_12345"
        assert server["starts"] == 1 and server["position"] == 10
        with pytest.raises(ValueError, match="different metadata/account"):
            youtube.upload_resumable(client, video, {}, receipt, "channel", lambda *_: None, lambda: False)


def test_upload_cancellation_keeps_session_and_rejects_untrusted_address(tmp_path):
    for uri in ["http://www.googleapis.com/upload/youtube/v3/videos", "https://evil.example/upload/youtube/", "https://www.googleapis.com/other"]:
        with pytest.raises(ValueError):
            youtube.validate_upload_url(uri)
    video = tmp_path / "video.mp4"
    video.write_bytes(b"video")
    receipt = tmp_path / "receipt.json"
    def handler(request):
        return httpx.Response(200, headers={"Location": "https://www.googleapis.com/upload/youtube/v3/videos?id=test"}) if request.method == "POST" else httpx.Response(308)
    with httpx.Client(transport=httpx.MockTransport(handler)) as client, pytest.raises(CancelledError):
        youtube.upload_resumable(client, video, {}, receipt, "channel", lambda *_: None, lambda: True)
    assert receipt.exists()


@pytest.mark.parametrize("status, body, expected_reason, expected_message", [
    (200, {"items": []}, None, None),
    (403, {"error": {"message": "private-marker", "errors": [{"reason": "forbidden"}]}}, "forbidden", "custom-thumbnail eligibility"),
    (400, {"error": {"errors": [{"reason": "invalidImage"}]}}, "invalidImage", "Choose another JPEG or PNG"),
    (429, {"error": {"errors": [{"reason": "uploadRateLimitExceeded"}]}}, "uploadRateLimitExceeded", "Wait before retrying"),
    (403, {"error": {"errors": [{"reason": "private-marker"}]}}, None, "channel's eligibility"),
    (403, {"error": {"errors": [{"reason": ["private-marker"]}]}}, None, "channel's eligibility"),
    (403, {"error": "private-marker"}, None, "channel's eligibility"),
    (503, b"private-marker", None, "channel's eligibility"),
])
def test_video_receipt_survives_thumbnail_outcome_without_reupload(
        tmp_path, monkeypatch, status, body, expected_reason, expected_message):
    settings = Settings(tmp_path)
    settings.prepare()
    database = Database(settings.database)
    project = database.create_project("Publishing test")
    (tmp_path / "export.mp4").write_bytes(b"test-video")
    Image.new("RGB", (300, 200), "navy").save(tmp_path / "thumbnail.png")
    command = JobRequest(kind="publish", request_id="publish-test", export_job_id="export-id",
                         title="A test title", description="Test description", privacy="private",
                         thumbnail_asset_id="image", synthetic_media=True).model_dump()
    job = database.enqueue(project["id"], "publish", {"project": project, "command": command,
                           "export": {"path": "export.mp4"}, "youtube_channel_id": "channel",
                           "assets": [{"id": "image", "path": "thumbnail.png", "kind": "image"}]}, command["request_id"])
    monkeypatch.setattr(youtube, "authorized_token", lambda _: ("test-token", "channel"))
    real_client = httpx.Client
    calls = []

    def handler(request):
        calls.append(request)
        assert request.headers["authorization"] == "Bearer test-token"
        if request.url.path.endswith("thumbnails/set"):
            assert database.job(job["id"])["result"]["video_id"] == "video_12345"
            assert request.headers["content-type"] == "image/jpeg"
            assert request.content.startswith(b"\xff\xd8")
            return httpx.Response(status, content=body) if isinstance(body, bytes) else httpx.Response(status, json=body)
        if request.method == "POST":
            metadata = json.loads(request.content)
            assert metadata["snippet"]["title"] == "A test title"
            assert metadata["snippet"]["description"] == "Test description"
            assert metadata["status"]["privacyStatus"] == "private"
            assert metadata["status"]["containsSyntheticMedia"] is True
            return httpx.Response(200, headers={"Location": "https://www.googleapis.com/upload/youtube/v3/videos?id=test"})
        return httpx.Response(201, json={"id": "video_12345"}) if request.content else httpx.Response(308)

    monkeypatch.setattr(youtube.httpx, "Client", lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs))
    result = youtube.publish(settings, database, job, lambda *_: None, lambda: False)
    assert result["video_id"] == "video_12345" and result["thumbnail_uploaded"] is (status == 200)
    if expected_message:
        assert expected_message in result["warning"]
        assert f"HTTP {status}" in result["warning"]
        assert result["thumbnail_error"].get("reason") == expected_reason
        assert result["thumbnail_error"]["http_status"] == status
    else:
        assert "warning" not in result and "thumbnail_error" not in result
    assert "private-marker" not in json.dumps(result)
    assert sum(request.url.path.endswith("thumbnails/set") for request in calls) == 1
    calls.clear()
    # An explicit repeat reuses the saved remote video instead of uploading again.
    assert youtube.publish(settings, database, job, lambda *_: None, lambda: False) == result
    assert len(calls) == 1 and calls[0].url.path.endswith("thumbnails/set")
    assert not list((tmp_path / "private").glob("thumbnail-*.jpg"))
