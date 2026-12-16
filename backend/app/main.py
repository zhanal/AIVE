"""Local editor API. Expensive operations are commands for the worker."""

import mimetypes
import os
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .config import Settings, binary, settings_from_env, storage_path
from .database import ConflictError, Database
from .media import ALLOWED_EXTENSIONS, inspect_media, sha256
from .schemas import JobRequest, ProjectCreate, ProjectUpdate


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or settings_from_env()

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        settings.prepare()
        application.state.database = Database(settings.database)
        yield

    application = FastAPI(title="AI Video Editor API", version="0.2.0", lifespan=lifespan)
    origins = [settings.frontend_origin]
    if urlsplit(settings.frontend_origin).hostname in {"localhost", "127.0.0.1"}:
        origins.append("http://localhost:3000")
    hosts = {"127.0.0.1", "localhost", urlsplit(settings.api_origin).hostname, urlsplit(settings.frontend_origin).hostname}
    application.add_middleware(TrustedHostMiddleware, allowed_hosts=sorted(hosts))
    application.add_middleware(CORSMiddleware, allow_origins=origins,
                               allow_methods=["GET", "POST", "PUT", "DELETE"],
                               allow_headers=["Content-Type", "X-Editor-Request"])

    @application.middleware("http")
    async def local_write_guard(request: Request, call_next):
        if request.method in {"POST", "PUT", "DELETE", "PATCH"}:
            if request.headers.get("X-Editor-Request") != "1":
                return JSONResponse({"detail": "An editor request header is required."}, status_code=403)
            origin = request.headers.get("origin")
            if origin and origin not in origins:
                return JSONResponse({"detail": "This browser origin is not allowed."}, status_code=403)
            raw_length = request.headers.get("content-length")
            if raw_length is None:
                return JSONResponse({"detail": "Provide Content-Length for uploads and changes."}, status_code=411)
            try:
                length = int(raw_length)
            except ValueError:
                return JSONResponse({"detail": "Invalid Content-Length."}, status_code=400)
            if length < 0 or length > settings.max_upload_bytes + 1024 * 1024:
                return JSONResponse({"detail": "This request exceeds the upload size limit."}, status_code=413)
        return await call_next(request)

    @application.exception_handler(ConflictError)
    async def conflict_handler(_request, error):
        return JSONResponse({"detail": str(error)}, status_code=409)

    @application.exception_handler(ValueError)
    async def validation_handler(_request, error):
        return JSONResponse({"detail": str(error)}, status_code=400)

    def database() -> Database:
        return application.state.database

    def get_project(project_id: str):
        project = database().project(project_id)
        if not project:
            raise HTTPException(404, "Project not found.")
        return project

    def get_job(job_id: str):
        job = database().job(job_id)
        if not job:
            raise HTTPException(404, "Job not found.")
        return job

    @application.get("/health", tags=["System"])
    def health():
        return {"status": "ok", "service": "ai-video-editor-api"}

    @application.get("/api/status", tags=["System"])
    def status():
        worker = database().runtime_get("worker") or {}
        try:
            binary("ffmpeg")
            binary("ffprobe")
            media_tools = True
        except ValueError:
            media_tools = False
        from .youtube import connection_status
        return {"worker_online": time.time() - worker.get("last_seen", 0) < 15,
                "media_tools_ready": media_tools,
                "openai_configured": bool(os.environ.get("OPENAI_API_KEY")),
                "elevenlabs_configured": bool(os.environ.get("ELEVENLABS_API_KEY")),
                "default_voice_id": os.environ.get("ELEVENLABS_VOICE_ID", ""),
                "youtube": connection_status(settings),
                "max_upload_bytes": settings.max_upload_bytes,
                "max_render_seconds": settings.max_render_seconds}

    @application.get("/api/projects", tags=["Projects"])
    def list_projects():
        return database().projects()

    @application.post("/api/projects", status_code=201, tags=["Projects"])
    def create_project(command: ProjectCreate):
        return database().create_project(command.name)

    @application.get("/api/projects/{project_id}", tags=["Projects"])
    def project_detail(project_id: str):
        return {"project": get_project(project_id), "assets": database().assets(project_id),
                "jobs": database().jobs(project_id)}

    @application.put("/api/projects/{project_id}", tags=["Projects"])
    def save_project(project_id: str, command: ProjectUpdate):
        get_project(project_id)
        allowed = {asset["id"] for asset in database().assets(project_id)}
        referenced = [clip.asset_id for clip in command.settings.clips]
        referenced += [value for value in (command.settings.narration_asset_id, command.settings.music_asset_id,
                                           command.settings.captions_audio_id) if value]
        if any(asset_id not in allowed for asset_id in referenced):
            raise ValueError("One or more selected assets do not belong to this project.")
        return database().update_project(project_id, command.model_dump())

    @application.post("/api/projects/{project_id}/assets", status_code=201, tags=["Media"])
    def upload_asset(project_id: str, file: UploadFile):
        get_project(project_id)
        suffix = Path(file.filename or "").suffix.lower()
        if suffix not in ALLOWED_EXTENSIONS:
            raise HTTPException(415, "Unsupported file extension. Choose a supported video, image, or audio file.")
        asset_id = uuid.uuid4().hex
        relative = f"projects/{project_id}/assets/{asset_id}{suffix}"
        destination = storage_path(settings, relative)
        destination.parent.mkdir(parents=True, exist_ok=True)
        size = 0
        try:
            with destination.open("xb") as output:
                while chunk := file.file.read(1024 * 1024):
                    size += len(chunk)
                    if size > settings.max_upload_bytes:
                        raise HTTPException(413, "This file exceeds the upload size limit.")
                    output.write(chunk)
            if size == 0:
                raise ValueError("The selected file is empty.")
            kind, metadata = inspect_media(destination, settings)
            original = (file.filename or "media").replace("\\", "/").split("/")[-1]
            name = "".join(character for character in original if character.isprintable())[:180] or "media"
            return database().add_asset({"id": asset_id, "project_id": project_id, "name": name,
                                         "kind": kind, "path": relative, "size": size,
                                         "sha256": sha256(destination), "metadata": metadata}, settings.max_project_bytes)
        except BaseException:
            destination.unlink(missing_ok=True)
            raise
        finally:
            file.file.close()

    @application.post("/api/projects/{project_id}/script/import", tags=["Projects"])
    def upload_script(project_id: str, file: UploadFile):
        from .script_import import MAX_SCRIPT_BYTES, import_script

        get_project(project_id)
        try:
            data = file.file.read(MAX_SCRIPT_BYTES + 1)
            if len(data) > MAX_SCRIPT_BYTES:
                raise HTTPException(413, "The script file exceeds 2 MB.")
            # Return a draft; the normal versioned project save remains explicit.
            return import_script(file.filename or "", data)
        finally:
            file.file.close()

    @application.get("/api/assets/{asset_id}/content", tags=["Media"])
    def asset_content(asset_id: str):
        asset = database().asset(asset_id)
        if not asset:
            raise HTTPException(404, "Asset not found.")
        path = storage_path(settings, asset["path"])
        if not path.is_file():
            raise HTTPException(404, "The media file is missing from local storage.")
        return FileResponse(path, media_type=mimetypes.guess_type(path.name)[0] or "application/octet-stream",
                            filename=asset["name"], content_disposition_type="inline")

    @application.post("/api/projects/{project_id}/jobs", status_code=202, tags=["Jobs"])
    def submit_job(project_id: str, command: JobRequest):
        previous = database().job_by_request(command.request_id)
        if previous:
            if previous["project_id"] != project_id or previous["payload"]["command"] != command.model_dump():
                raise ConflictError("The request identifier was already used for a different command.")
            return previous
        project = get_project(project_id)
        assets = database().assets(project_id)
        asset_map = {asset["id"]: asset for asset in assets}
        if command.asset_id and command.asset_id not in asset_map:
            raise ValueError("The requested asset does not belong to this project.")
        if command.kind == "transcription" and not command.asset_id:
            raise ValueError("Select an audio or video asset to transcribe.")
        if command.kind == "build_story" and not project["script"].strip():
            raise ValueError("Enter the essay before building the story.")
        if command.kind in {"prompt_edit", "prompt_plan"} and not command.prompt.strip() and not command.plan_job_id:
            raise ValueError("Enter an editing command.")
        if command.plan_job_id and command.kind != "prompt_edit":
            raise ValueError("An edit plan can only be used to apply edits.")
        payload = {"project": project, "assets": assets, "command": command.model_dump()}
        if command.kind == "prompt_edit" and command.plan_job_id:
            plan = get_job(command.plan_job_id)
            if plan["project_id"] != project_id or plan["kind"] != "prompt_plan" or plan["status"] != "completed":
                raise ValueError("Choose a completed edit plan from this project.")
            if plan["result"]["project_version"] != project["version"]:
                raise ConflictError("The project changed after this plan. Review a new plan before applying edits.")
            payload["planned_commands"] = plan["result"]["commands"]
        if command.kind == "publish":
            from .youtube import connection_status
            youtube = connection_status(settings)
            if not youtube["connected"]:
                raise ValueError("Connect YouTube before publishing.")
            payload["youtube_channel_id"] = youtube["channel_id"]
            export = get_job(command.export_job_id or "")
            if export["project_id"] != project_id or export["kind"] != "render" or export["status"] != "completed":
                raise ValueError("Choose a completed export from this project before publishing.")
            if not command.title.strip():
                raise ValueError("Enter a title before publishing.")
            if command.thumbnail_asset_id and (command.thumbnail_asset_id not in asset_map or asset_map[command.thumbnail_asset_id]["kind"] != "image"):
                raise ValueError("The thumbnail must be an image in this project.")
            payload["export"] = export["result"]
            previous = [item for item in database().jobs(project_id) if item["kind"] == "publish"
                        and item["payload"]["command"].get("export_job_id") == command.export_job_id]
            if any(item["result"].get("video_id") for item in previous):
                raise ConflictError("This export already has a YouTube video ID. Open that video instead of uploading it again.")
        return database().enqueue(project_id, command.kind, payload, command.request_id)

    @application.get("/api/jobs/{job_id}", tags=["Jobs"])
    def job_detail(job_id: str):
        return get_job(job_id)

    @application.post("/api/jobs/{job_id}/cancel", tags=["Jobs"])
    def cancel_job(job_id: str):
        get_job(job_id)
        return database().cancel(job_id)

    @application.get("/api/jobs/{job_id}/video", tags=["Media"])
    def exported_video(job_id: str, download: bool = False):
        job = get_job(job_id)
        if job["kind"] != "render" or job["status"] != "completed":
            raise HTTPException(409, "This render has not completed.")
        path = storage_path(settings, job["result"]["path"])
        if not path.is_file():
            raise HTTPException(404, "The exported file is missing from local storage.")
        return FileResponse(path, media_type="video/mp4", filename=f"video-{job_id}.mp4",
                            content_disposition_type="attachment" if download else "inline")

    @application.get("/api/jobs/{job_id}/credits", tags=["Media"])
    def export_credits(job_id: str):
        job = get_job(job_id)
        if job["kind"] != "render" or job["status"] != "completed" or not job["result"].get("credits_path"):
            raise HTTPException(404, "No credits file is available for this export.")
        return FileResponse(storage_path(settings, job["result"]["credits_path"]), media_type="text/plain", filename="image-credits.txt")

    @application.post("/api/youtube/connect", tags=["YouTube"])
    def youtube_connect():
        from .youtube import begin_authorization
        return begin_authorization(settings, database())

    @application.get("/oauth/youtube/callback", tags=["YouTube"])
    def youtube_callback(state: str = "", code: str = "", error: str = ""):
        from .youtube import complete_authorization
        complete_authorization(settings, database(), state, code, error)
        return RedirectResponse(settings.frontend_origin + "/?youtube=connected")

    @application.post("/api/youtube/disconnect", tags=["YouTube"])
    def youtube_disconnect():
        # Local disconnect deliberately does not revoke the user's wider Google grant.
        (settings.data_dir / "private" / "youtube-token.json").unlink(missing_ok=True)
        return {"connected": False}

    return application


app = create_app()
