"""Run with `python -m app.worker`; one locked worker owns the durable queue."""

import hashlib
import json
import logging
import os
import threading
import time
import traceback
import uuid
from contextlib import contextmanager

from .config import Settings, settings_from_env, storage_path
from .database import ConflictError, Database
from .media import CancelledError, inspect_media, sha256
from .providers import generate_script, synthesize, transcribe
from .render import render_video

logger = logging.getLogger(__name__)


@contextmanager
def worker_lock(settings: Settings):
    path = settings.data_dir / "worker.lock"
    with path.open("a+b") as handle:
        # Reading byte zero fails on Windows while another process locks it.
        # File-size metadata can be inspected without reading the locked region.
        if os.fstat(handle.fileno()).st_size == 0:
            handle.write(b"0")
            handle.flush()
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise RuntimeError("A worker already owns this storage directory.") from error
        try:
            yield
        finally:
            handle.seek(0)
            if os.name == "nt":
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def maybe_apply(database: Database, original: dict, *, script=None, narration=None, captions=None, audio_id=None, edit=None) -> bool:
    command = {key: original[key] for key in ("name", "topic", "script", "language", "settings", "version")}
    command = json.loads(json.dumps(command))
    if edit is not None:
        command["settings"] = edit
    if script is not None:
        command["script"] = script
    if narration is not None:
        command["settings"]["narration_asset_id"] = narration
        command["settings"]["timeline_narration"] = False
    if captions is not None:
        command["settings"]["captions"] = captions
        command["settings"]["captions_audio_id"] = audio_id
    try:
        database.update_project(original["id"], command)
        return True
    except ConflictError:
        return False


def execute_job(database: Database, settings: Settings, job: dict) -> dict:
    payload = job["payload"]
    project = payload["project"]
    command = payload["command"]
    progress = lambda amount, phase: database.progress(job["id"], amount, phase)
    cancelled = lambda: database.cancellation_requested(job["id"])
    if cancelled():
        raise CancelledError("Job cancelled before starting.")
    if job["kind"] == "prompt_plan":
        from .prompt_plans import prepare_plan
        progress(10, "Preparing an edit plan for review")
        return prepare_plan(project, payload["assets"], command["prompt"], command.get("prompt_provider", "local"))
    if job["kind"] in {"build_story", "prompt_edit", "ambient"}:
        from .story import ImageSelector, build_story, make_ambient
        if job["kind"] == "build_story":
            result = build_story(database, settings, project, command, progress, cancelled)
        elif job["kind"] == "prompt_edit":
            from .prompt_edits import apply_prompt
            progress(10, "Interpreting local editing commands")
            prompt = "; ".join(payload["planned_commands"]) if "planned_commands" in payload else command["prompt"]
            images = ImageSelector(database, settings, project["id"], cancelled, payload["assets"])
            result = apply_prompt(project["settings"], prompt, payload["assets"],
                                  images.select)
            result.update(images.report())
        else:
            music = make_ambient(database, settings, project["id"])
            result = {"settings": {**project["settings"], "music_asset_id": music["id"]}, "asset_id": music["id"]}
        result["applied_to_project"] = False if cancelled() else maybe_apply(database, project, edit=result["settings"])
        return result
    if job["kind"] == "render":
        return render_video(settings, payload, job["id"], progress, cancelled)
    if job["kind"] == "script":
        progress(15, "Generating a script")
        result = generate_script(project["topic"], project["language"], project["settings"]["target_duration"])
        result["applied_to_project"] = False if cancelled() else maybe_apply(database, project, script=result["narration"])
        return result
    if job["kind"] == "narration":
        voice_id = command.get("voice_id") or os.environ.get("ELEVENLABS_VOICE_ID", "")
        fingerprint = hashlib.sha256(json.dumps([project["script"], voice_id, os.environ.get("ELEVENLABS_MODEL", "eleven_multilingual_v2")]).encode()).hexdigest()
        cached = next((asset for asset in database.assets(project["id"])
                       if asset["metadata"].get("narration_fingerprint") == fingerprint
                       and storage_path(settings, asset["path"]).is_file()), None)
        if cached:
            applied = maybe_apply(database, project, narration=cached["id"], captions=cached["metadata"].get("captions", []), audio_id=cached["id"])
            return {"asset_id": cached["id"], "cached": True, "applied_to_project": applied}
        asset_id = uuid.uuid4().hex
        relative = f"projects/{project['id']}/assets/{asset_id}.mp3"
        path = storage_path(settings, relative)
        path.parent.mkdir(parents=True, exist_ok=True)
        progress(15, "Generating narration")
        try:
            captions = synthesize(project["script"], voice_id, path, settings.max_upload_bytes)
            kind, metadata = inspect_media(path, settings)
            metadata.update({"captions": captions, "narration_fingerprint": fingerprint, "generated": True,
                             "script_sha256": hashlib.sha256(project["script"].encode()).hexdigest()})
            asset = database.add_asset({"id": asset_id, "project_id": project["id"], "name": "AI narration.mp3",
                                        "kind": kind, "path": relative, "size": path.stat().st_size,
                                        "sha256": sha256(path), "metadata": metadata}, settings.max_project_bytes)
        except BaseException:
            path.unlink(missing_ok=True)
            raise
        applied = False if cancelled() else maybe_apply(database, project, narration=asset_id, captions=captions, audio_id=asset_id)
        # Keep a paid result even if cancellation arrived during the provider call.
        return {"asset_id": asset["id"], "cached": False, "applied_to_project": applied}
    if job["kind"] == "transcription":
        asset = next((item for item in payload["assets"] if item["id"] == command["asset_id"]), None)
        if not asset or not asset["metadata"].get("has_audio"):
            raise ValueError("Choose a video or audio asset containing speech.")
        captions = transcribe(settings, storage_path(settings, asset["path"]), project["language"], cancelled, progress)
        database.update_asset_metadata(asset["id"], {**asset["metadata"], "captions": captions})
        applied = maybe_apply(database, project, captions=captions, audio_id=asset["id"])
        return {"asset_id": asset["id"], "captions": captions, "applied_to_project": applied}
    if job["kind"] == "publish":
        from .youtube import publish
        return publish(settings, database, job, progress, cancelled)
    raise ValueError("Unknown job type.")


def process_one(database: Database, settings: Settings) -> bool:
    job = database.claim()
    if not job:
        return False
    try:
        result = execute_job(database, settings, job)
        database.finish(job["id"], "completed", result)
    except CancelledError as error:
        database.finish(job["id"], "cancelled", database.job(job["id"])["result"], str(error))
    except Exception as error:
        message = str(error) if isinstance(error, ValueError) else "Processing failed unexpectedly. Inspect the worker log and retry after fixing the cause."
        # Keep call locations for debugging without dumping chained provider
        # exceptions, which may include private upload-session URLs.
        logger.error("Job %s failed (%s): %s\n%s", job["id"], type(error).__name__, message[:1800],
                     "".join(traceback.format_tb(error.__traceback__)))
        database.finish(job["id"], "failed", database.job(job["id"])["result"], message[:1800])
    return True


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    # Upload-session query strings and provider request details belong in neither
    # normal terminal output nor shared diagnostic logs.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    settings = settings_from_env()
    database = Database(settings.database)
    stopped = threading.Event()
    with worker_lock(settings):
        database.recover_interrupted()

        def heartbeat():
            while not stopped.is_set():
                database.runtime_set("worker", {"pid": os.getpid(), "last_seen": time.time()})
                stopped.wait(3)

        thread = threading.Thread(target=heartbeat, daemon=True)
        thread.start()
        logger.info("Worker ready; storage: %s", settings.data_dir)
        try:
            while True:
                if not process_one(database, settings):
                    stopped.wait(0.5)
        except KeyboardInterrupt:
            logger.info("Worker stopping. Interrupted jobs are recovered on next start.")
        finally:
            stopped.set()
            thread.join(timeout=5)
            database.runtime_set("worker", {"pid": os.getpid(), "last_seen": 0})


if __name__ == "__main__":
    main()
