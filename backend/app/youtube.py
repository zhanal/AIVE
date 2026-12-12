"""Google OAuth and resumable publishing with durable upload receipts."""

import hashlib
import json
import os
import re
import secrets
import time
from pathlib import Path
from urllib.parse import urlparse

import httpx
from PIL import Image, ImageOps

from .config import ROOT, Settings, storage_path
from .database import Database
from .media import CancelledError, sha256

SCOPES = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.readonly"]
UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos"
CHUNK_SIZE = 8 * 1024 * 1024


def atomic_json(path: Path, value: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as output:
        json.dump(value, output)
        output.flush()
        os.fsync(output.fileno())
    temporary.replace(path)


def client_file(settings: Settings) -> Path:
    configured = os.environ.get("YOUTUBE_CLIENT_SECRETS_FILE")
    return (ROOT / configured).resolve() if configured else settings.data_dir / "private" / "google-client.json"


def token_file(settings: Settings) -> Path:
    return settings.data_dir / "private" / "youtube-token.json"


def connection_status(settings: Settings) -> dict:
    stored = {}
    try:
        stored = json.loads(token_file(settings).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    channel = stored.get("channel", {})
    return {"configured": client_file(settings).is_file(), "connected": bool(stored.get("credentials") and channel.get("id")),
            "channel_id": channel.get("id"), "channel_title": channel.get("title")}


def make_flow(settings: Settings, **kwargs):
    from google_auth_oauthlib.flow import Flow

    try:
        config = json.loads(client_file(settings).read_text(encoding="utf-8"))
        client = config["installed"]
        if urlparse(client["auth_uri"]).hostname != "accounts.google.com" or urlparse(client["token_uri"]).hostname != "oauth2.googleapis.com":
            raise ValueError("Unexpected OAuth provider endpoints.")
        if not client["auth_uri"].startswith("https://") or not client["token_uri"].startswith("https://"):
            raise ValueError("OAuth provider endpoints must use HTTPS.")
    except (OSError, KeyError, ValueError) as error:
        raise ValueError("Save your Google Desktop app OAuth client JSON as storage/private/google-client.json, then reconnect YouTube.") from error
    return Flow.from_client_config(config, SCOPES, redirect_uri=settings.api_origin + "/oauth/youtube/callback", **kwargs)


def begin_authorization(settings: Settings, database: Database) -> dict:
    state = secrets.token_urlsafe(32)
    flow = make_flow(settings, state=state, autogenerate_code_verifier=True)
    url, _ = flow.authorization_url(access_type="offline", prompt="consent", include_granted_scopes="true")
    database.runtime_set("oauth:" + hashlib.sha256(state.encode()).hexdigest(),
                         {"created_at": time.time(), "code_verifier": flow.code_verifier})
    return {"authorization_url": url}


def complete_authorization(settings: Settings, database: Database, state: str, code: str, error: str):
    if not state or len(state) > 200:
        raise ValueError("Missing or invalid OAuth state. Connect YouTube again from the editor.")
    saved = database.runtime_pop("oauth:" + hashlib.sha256(state.encode()).hexdigest())
    if not saved or time.time() - saved["created_at"] > 600:
        raise ValueError("The YouTube connection request expired or was already used. Connect again.")
    if error or not code:
        raise ValueError("YouTube authorization was declined or incomplete. No connection was saved.")
    flow = make_flow(settings, state=state, code_verifier=saved["code_verifier"], autogenerate_code_verifier=False)
    try:
        flow.fetch_token(code=code, timeout=60)
        credentials = flow.credentials
        with httpx.Client(timeout=30) as client:
            response = client.get("https://www.googleapis.com/youtube/v3/channels",
                                  params={"part": "snippet", "mine": "true"},
                                  headers={"Authorization": f"Bearer {credentials.token}"})
            response.raise_for_status()
            channels = response.json().get("items", [])
        if not channels:
            raise ValueError("The selected Google account has no accessible YouTube channel.")
        channel = {"id": channels[0]["id"], "title": channels[0]["snippet"]["title"]}
        atomic_json(token_file(settings), {"credentials": json.loads(credentials.to_json()), "channel": channel})
    except Exception as cause:
        raise ValueError("Could not connect the YouTube channel. Check your Google app consent settings, enabled YouTube API, and account channel, then reconnect.") from cause


def authorized_token(settings: Settings) -> tuple[str, str]:
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    try:
        saved = json.loads(token_file(settings).read_text(encoding="utf-8"))
        credentials = Credentials.from_authorized_user_info(saved["credentials"], SCOPES)
        if not credentials.valid:
            credentials.refresh(Request())
            saved["credentials"] = json.loads(credentials.to_json())
            atomic_json(token_file(settings), saved)
        return credentials.token, saved["channel"]["id"]
    except Exception as error:
        raise ValueError("Connect or reconnect YouTube before publishing. The stored authorization is unavailable or expired.") from error


def validate_upload_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname != "www.googleapis.com" or not parsed.path.startswith("/upload/youtube/"):
        raise ValueError("YouTube returned an unexpected upload session address.")
    return url


def upload_resumable(client: httpx.Client, video: Path, metadata: dict, receipt_path: Path,
                     channel_id: str, progress, cancelled) -> dict:
    fingerprint = hashlib.sha256(json.dumps([sha256(video), metadata, channel_id], sort_keys=True).encode()).hexdigest()
    size = video.stat().st_size
    receipt = json.loads(receipt_path.read_text(encoding="utf-8")) if receipt_path.exists() else {}
    if receipt and receipt.get("fingerprint") != fingerprint:
        raise ValueError("An upload session already exists for this export with different metadata/account. Restore the original settings to resume it, or create a new export after checking your channel.")
    if receipt.get("video_id"):
        return receipt
    if not receipt:
        response = client.post(UPLOAD_URL, params={"uploadType": "resumable", "part": "snippet,status"},
                               headers={"X-Upload-Content-Length": str(size), "X-Upload-Content-Type": "video/mp4"}, json=metadata)
        if response.status_code not in {200, 201}:
            raise ValueError(f"YouTube could not start an upload (HTTP {response.status_code}). Check channel access and quota.")
        uri = validate_upload_url(response.headers.get("location", ""))
        receipt = {"fingerprint": fingerprint, "uri": uri, "channel_id": channel_id}
        atomic_json(receipt_path, receipt)
    uri = validate_upload_url(receipt["uri"])

    def accept(response: httpx.Response) -> tuple[int, bool]:
        if response.status_code in {200, 201}:
            video_id = response.json().get("id", "")
            if not isinstance(video_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{6,64}", video_id):
                raise ValueError("YouTube returned no valid video ID. Check the channel before retrying.")
            receipt["video_id"] = video_id
            atomic_json(receipt_path, receipt)
            return size, True
        if response.status_code == 308:
            last_range = response.headers.get("range", "")
            if not last_range:
                return 0, False
            matched = re.fullmatch(r"bytes=0-(\d+)", last_range)
            if not matched or int(matched[1]) >= size:
                raise ValueError("YouTube returned an invalid resumable-upload position.")
            return int(matched[1]) + 1, False
        if response.status_code in {404, 410}:
            raise ValueError("The upload session expired. Check your channel for a completed video before creating a new export/upload.")
        raise ValueError(f"YouTube upload paused (HTTP {response.status_code}). Its session was saved; retry with the same settings after checking quota/network.")

    position, done = accept(client.put(uri, content=b"", headers={"Content-Length": "0", "Content-Range": f"bytes */{size}"}))
    with video.open("rb") as source:
        while not done:
            if cancelled():
                raise CancelledError("Upload cancelled. Its resumable session remains saved locally.")
            source.seek(position)
            chunk = source.read(CHUNK_SIZE)
            if not chunk:
                raise ValueError("YouTube did not confirm the completed upload. Retry to check the saved session.")
            response = client.put(uri, content=chunk,
                                  headers={"Content-Type": "video/mp4", "Content-Range": f"bytes {position}-{position + len(chunk) - 1}/{size}"})
            previous = position
            position, done = accept(response)
            if not done and position <= previous:
                raise ValueError("YouTube made no upload progress. Retry later to resume the saved session.")
            progress(10 + position / size * 80, "Uploading to YouTube")
    return receipt


def thumbnail_failure(response: httpx.Response) -> dict:
    """Keep useful failure details without exposing arbitrary provider content."""
    status = response.status_code
    explanations = {
        (403, "forbidden"): "Check this channel's custom-thumbnail eligibility and your access to this video in YouTube Studio.",
        (400, "invalidImage"): "The thumbnail image was rejected. Choose another JPEG or PNG image.",
        (400, "mediaBodyRequired"): "YouTube did not accept the image payload. Choose another thumbnail before retrying.",
        (404, "videoNotFound"): "Check that the uploaded video still exists in the connected channel.",
        (413, "uploadTooLarge"): "The thumbnail exceeds YouTube's upload limit. Choose a smaller image.",
        (429, "uploadRateLimitExceeded"): "YouTube's thumbnail upload limit was reached. Wait before retrying.",
        (503, "backendError"): "YouTube reported a temporary service failure. Try the thumbnail again later.",
    }
    reason = None
    try:
        body = response.json()
    except ValueError:
        body = None
    error = body.get("error") if isinstance(body, dict) else None
    errors = error.get("errors") if isinstance(error, dict) else None
    if isinstance(errors, list):
        for item in errors:
            candidate = item.get("reason") if isinstance(item, dict) else None
            if isinstance(candidate, str) and (status, candidate) in explanations:
                reason = candidate
                break
    explanation = explanations.get((status, reason))
    if explanation is None:
        explanation = "Check the thumbnail and this channel's eligibility in YouTube Studio after video processing completes."
    details = {"http_status": status}
    if reason:
        details["reason"] = reason
    return {
        "thumbnail_uploaded": False,
        "thumbnail_error": details,
        "warning": f"The video uploaded, but YouTube rejected the thumbnail (HTTP {status}). {explanation} No automatic retry was made.",
    }


def publish(settings: Settings, database: Database, job: dict, progress, cancelled) -> dict:
    command = job["payload"]["command"]
    token, channel_id = authorized_token(settings)
    if channel_id != job["payload"]["youtube_channel_id"]:
        raise ValueError("The connected YouTube channel changed after this job was queued. Submit a new publishing request for the intended channel.")
    video = storage_path(settings, job["payload"]["export"]["path"])
    metadata = {"snippet": {"title": command["title"], "description": command["description"], "categoryId": "22"},
                "status": {"privacyStatus": command["privacy"], "selfDeclaredMadeForKids": command["made_for_kids"],
                           "containsSyntheticMedia": command["synthetic_media"]}}
    receipt_path = settings.data_dir / "private" / f"youtube-upload-{command['export_job_id']}.json"
    try:
        with httpx.Client(headers={"Authorization": f"Bearer {token}"}, timeout=httpx.Timeout(180, connect=15)) as client:
            receipt = upload_resumable(client, video, metadata, receipt_path, channel_id, progress, cancelled)
            result = {"video_id": receipt["video_id"], "url": "https://www.youtube.com/watch?v=" + receipt["video_id"],
                      "privacy": command["privacy"], "channel_id": channel_id}
            # Record the irreversible external result before optional thumbnail work.
            database.checkpoint(job["id"], result)
            thumbnail = command.get("thumbnail_asset_id")
            if thumbnail and not cancelled():
                asset = next(item for item in job["payload"]["assets"] if item["id"] == thumbnail)
                path = settings.data_dir / "private" / f"thumbnail-{job['id']}.jpg"
                with Image.open(storage_path(settings, asset["path"])) as image:
                    ImageOps.fit(ImageOps.exif_transpose(image).convert("RGB"), (1280, 720)).save(path, "JPEG", quality=90)
                try:
                    response = client.post("https://www.googleapis.com/upload/youtube/v3/thumbnails/set",
                                           params={"videoId": receipt["video_id"], "uploadType": "media"},
                                           headers={"Content-Type": "image/jpeg"}, content=path.read_bytes())
                    result["thumbnail_uploaded"] = response.is_success
                    if not response.is_success:
                        result.update(thumbnail_failure(response))
                finally:
                    path.unlink(missing_ok=True)
            return result
    except httpx.HTTPError as error:
        checkpoint = database.job(job["id"])["result"]
        if checkpoint.get("video_id"):
            return {**checkpoint, "thumbnail_uploaded": False,
                    "warning": "The video uploaded. The thumbnail request failed over the network; check it in YouTube Studio before retrying. No automatic retry was made."}
        raise ValueError("YouTube could not complete the network request. The upload session was saved; retry with the same settings to resume it.") from error
