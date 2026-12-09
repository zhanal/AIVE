"""Narration-first story jobs. Existing manually selected images survive rebuilding."""

import json
import hashlib
import math
import os
import re
import uuid
import wave
from collections import Counter

from . import commons
from .config import storage_path
from .media import inspect_media, input_options, run_ffmpeg, sha256
from .schemas import Clip, EditSettings
from .story_audio import ambient, check_cancelled, local_voice, speak_scene


def save_asset(database, settings, project_id, path, name, extra=None):
    kind, metadata = inspect_media(path, settings)
    metadata.update(extra or {})
    return database.add_asset({"id": uuid.uuid4().hex, "project_id": project_id, "name": name,
        "kind": kind, "path": path.relative_to(settings.data_dir).as_posix(), "size": path.stat().st_size,
        "sha256": sha256(path), "metadata": metadata}, settings.max_project_bytes)


def asset_path(settings, project_id, suffix):
    result = storage_path(settings, f"projects/{project_id}/assets/{uuid.uuid4().hex}{suffix}")
    result.parent.mkdir(parents=True, exist_ok=True)
    return result


class ImageSelector:
    """One job's bounded search cache, asset index and photo-use counts."""

    def __init__(self, database, settings, project_id, cancelled, assets=None):
        self.database, self.settings, self.project_id = database, settings, project_id
        self.cancelled = cancelled
        self.searches, self.cached, self.failed = {}, {}, set()
        self.uses = Counter()
        self.downloaded = self.cache_hits = self.repeated = 0
        for asset in assets if assets is not None else database.assets(project_id):
            source = asset["metadata"].get("commons")
            if asset["kind"] == "image" and source and storage_path(settings, asset["path"]).is_file():
                self.cached[source["page_id"]] = asset

    def reserve(self, asset):
        """Respect manually selected Commons photos when choosing other scenes."""
        source = asset["metadata"].get("commons")
        if source:
            self.uses[source["page_id"]] += 1

    def select(self, query):
        check_cancelled(self.cancelled)
        query = " ".join(query.split())
        if query not in self.searches:
            # The service returns at most 16; retain that bound if its API changes.
            self.searches[query] = commons.candidates(query)[:16]
        # Prefer unused matches; after exhaustion balance reuse across valid matches.
        # Stable sorting preserves Commons relevance order for equal use counts.
        for candidate in sorted(self.searches[query], key=lambda item: self.uses[item["page_id"]]):
            check_cancelled(self.cancelled)
            page_id = candidate["page_id"]
            if page_id in self.failed:
                continue
            asset = self.cached.get(page_id)
            if asset and storage_path(self.settings, asset["path"]).is_file():
                self.cache_hits += 1
            else:
                suffix = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}[candidate["mime"]]
                path = asset_path(self.settings, self.project_id, suffix)
                try:
                    commons.download_image(candidate, path, self.cancelled)
                    asset = save_asset(self.database, self.settings, self.project_id, path,
                                       candidate["title"][:180], {"commons": candidate})
                except ValueError:
                    path.unlink(missing_ok=True)
                    self.failed.add(page_id)
                    continue
                except BaseException:
                    path.unlink(missing_ok=True)
                    raise
                self.cached[page_id] = asset
                self.downloaded += 1
            self.repeated += int(self.uses[page_id] > 0)
            self.uses[page_id] += 1
            return asset
        raise ValueError(f"No usable image found for '{query}'. Upload a photo or refine the scene search query.")

    def report(self):
        result = {"image_selection": {"queries": len(self.searches), "downloaded": self.downloaded,
                  "cache_hits": self.cache_hits, "repeated_scenes": self.repeated}}
        if self.repeated:
            result["warning"] = (f"Photo matches were reused in {self.repeated} scene(s) because unique usable "
                                 "matches ran out. Review the photos, refine scene searches or upload replacements.")
        return result


def make_ambient(database, settings, project_id):
    existing = next((asset for asset in database.assets(project_id) if asset["metadata"].get("ambient_version") == 1
                     and storage_path(settings, asset["path"]).is_file()), None)
    if existing:
        return existing
    path = asset_path(settings, project_id, ".wav")
    try:
        ambient(path)
        return save_asset(database, settings, project_id, path, "Quiet orbit — original ambient.wav",
                          {"generated": True, "ambient_version": 1, "credit": "Original synthesized ambient composition"})
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def paragraphs(script):
    result = []
    for paragraph in re.split(r"\n\s*\n", script.strip()):
        current = ""
        for sentence in re.split(r"(?<=[.!?])\s+", paragraph):
            if current and len(current) + len(sentence) > 500:
                result.append(current)
                current = sentence
            else:
                current = (current + " " + sentence).strip()
        if current:
            result.append(current)
    if not result or len(result) > 200 or any(len(text) > 1800 for text in result):
        raise ValueError("Enter an essay divided into paragraphs, with at most 200 scenes and short sentences.")
    return result


def elevenlabs_scene(settings, project, command, text, cancelled):
    """Retain each paid MP3 before conversion, including on cancellation/retry."""
    from .providers import synthesize
    voice_id = command.get("voice_id") or os.environ.get("ELEVENLABS_VOICE_ID", "")
    key = hashlib.sha256(json.dumps([text, voice_id, os.environ.get("ELEVENLABS_MODEL", "eleven_multilingual_v2")]).encode()).hexdigest()
    directory = settings.data_dir / "cache" / "speech"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"eleven-{key}.wav"
    mp3, receipt = path.with_suffix(".mp3"), path.with_suffix(".json")
    check_cancelled(cancelled)
    if mp3.is_file() and receipt.is_file():
        captions = json.loads(receipt.read_text(encoding="utf-8"))
    else:
        captions = synthesize(text, voice_id, mp3, settings.max_upload_bytes)
        receipt.write_text(json.dumps(captions, ensure_ascii=False), encoding="utf-8")
    if not path.is_file():
        temporary = path.with_suffix(".part.wav")
        try:
            run_ffmpeg([*input_options(mp3), "-ac", "1", "-ar", "22050", "-c:a", "pcm_s16le", str(temporary)],
                       directory, "speech-normalize.log", cancelled=cancelled)
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
    return path, captions


def build_story(database, settings, project, command, progress, cancelled):
    texts = paragraphs(project["script"])
    provider = command.get("voice_provider", "local")
    if provider == "local" and project["language"] != "pl":
        raise ValueError("The installed local voice speaks Polish. Select Polish or use ElevenLabs.")
    progress(2, "Preparing Polish voice (first use downloads a 63 MB model)")
    voice = local_voice(settings, cancelled) if provider == "local" else None
    edit = EditSettings.model_validate(project["settings"])
    assets = {asset["id"]: asset for asset in database.assets(project["id"])}
    images = ImageSelector(database, settings, project["id"], cancelled, assets.values())
    manual = [asset for asset in assets.values() if asset["kind"] == "image" and not asset["metadata"].get("commons")]
    output = asset_path(settings, project["id"], ".wav")
    clips, samples = [], 0
    try:
        with wave.open(str(output), "wb") as combined:
            combined.setparams((1, 2, 22050, 0, "NONE", "not compressed"))
            for index, text in enumerate(texts):
                check_cancelled(cancelled)
                progress(5 + index / len(texts) * 85, f"Narrating and illustrating scene {index + 1}/{len(texts)}")
                if voice:
                    path, captions = speak_scene(voice, text, settings.data_dir / "cache" / "speech", cancelled)
                else:
                    path, captions = elevenlabs_scene(settings, project, command, text, cancelled)
                with wave.open(str(path), "rb") as source:
                    frames = source.getnframes()
                    duration_frames = math.ceil(frames / 735)
                    if duration_frames / 30 > 600 or (samples + duration_frames * 735) / 22050 > 1800:
                        raise ValueError("The spoken essay exceeds the scene or 30-minute film limit. Shorten it.")
                    while chunk := source.readframes(65536):
                        check_cancelled(cancelled)
                        combined.writeframes(chunk)
                    combined.writeframes(b"\0\0" * (duration_frames * 735 - frames))
                previous = edit.clips[index] if index < len(edit.clips) else None
                query = previous.image_query if previous and previous.image_query else commons.image_query(project["topic"], text)
                selected = assets.get(previous.asset_id) if previous and previous.source_mode == "manual" else None
                if selected is None and not previous and index < len(manual):
                    selected = manual[index]
                automatic = selected is None
                if automatic:
                    selected = images.select(query)
                else:
                    images.reserve(selected)
                clip = Clip(asset_id=selected["id"], duration=duration_frames / 30,
                            narration_start=samples / 22050, narration_text=text, local_captions=captions,
                            image_query=query, source_mode="automatic" if automatic else "manual",
                            effect=previous.effect if previous else ("zoom_in" if index % 2 == 0 else "zoom_out"))
                if previous:
                    clip.id, clip.revision = previous.id, previous.revision
                clips.append(clip)
                samples += duration_frames * 735
        check_cancelled(cancelled)
        narration = save_asset(database, settings, project["id"], output, f"Polish story — {provider}.wav",
                               {"segmented_narration": True, "generated": True, "voice_provider": provider})
    except BaseException:
        output.unlink(missing_ok=True)
        raise
    music = edit.music_asset_id
    if command.get("include_music", True) and not music:
        progress(93, "Composing ambient background music")
        music = make_ambient(database, settings, project["id"])["id"]
    result = edit.model_copy(update={"clips": clips, "timing_mode": "scenes", "timeline_narration": True,
        "narration_asset_id": narration["id"], "music_asset_id": music, "captions": [], "captions_audio_id": narration["id"],
        "subtitles": True, "target_duration": samples / 22050})
    return {"settings": EditSettings.model_validate(result.model_dump()).model_dump(), "scene_count": len(clips),
            "duration": samples / 22050, "voice_provider": provider,
            **images.report(),
            "message": "Essay converted to narrated scenes. Review automatic image choices before exporting."}
