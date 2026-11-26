"""Deterministic montage rendering from an immutable job input snapshot."""

import json
import math
import re
from pathlib import Path
from typing import Callable

from .config import Settings, storage_path
from .media import input_options, normalized_image, probe, run_ffmpeg, stream_duration
from .schemas import Caption, EditSettings, MAX_FILM_SECONDS
from .render_cache import RenderCache, VIDEO_ENCODING


def plan_clips(clips: list[dict], assets: dict[str, dict], duration: float) -> list[dict]:
    if not clips:
        raise ValueError("Add at least one video or photo to the sequence.")
    if not math.isfinite(duration) or duration < 2 or duration > MAX_FILM_SECONDS:
        raise ValueError("The final video must be between 2 seconds and 30 minutes.")
    capacities = []
    image_indexes = []
    for index, clip in enumerate(clips):
        asset = assets.get(clip["asset_id"])
        if not asset or asset["kind"] not in {"video", "image"}:
            raise ValueError("A selected sequence asset is missing or is not a video/photo.")
        if asset["kind"] == "image":
            capacities.append(float(clip["duration"]))
            image_indexes.append(index)
        else:
            remaining = float(asset["metadata"]["duration"]) - clip["start"]
            if remaining < 0.25:
                raise ValueError(f"The trim start is past the usable end of {asset['name']}.")
            capacities.append(min(float(clip["duration"]), remaining))
    available = sum(capacities)
    if available + 0.01 < duration:
        if not image_indexes:
            raise ValueError(f"The sequence has {available:.1f}s of usable video but needs {duration:.1f}s. Add footage or photos, increase clip durations, or shorten the narration.")
        for index in image_indexes:
            capacities[index] += (duration - available) / len(image_indexes)
        available = sum(capacities)
    # Allocate integer 30-fps frames so independently encoded segments join exactly.
    # Cover the entire narration, including a final fractional video frame.
    total_frames = max(1, math.ceil(duration * 30))
    if total_frames < len(clips):
        raise ValueError("Too many clips for the final video duration.")
    frame_counts = [max(1, int(value / available * total_frames)) for value in capacities]
    while sum(frame_counts) > total_frames:
        longest = max(range(len(frame_counts)), key=frame_counts.__getitem__)
        frame_counts[longest] -= 1
    remainder = total_frames - sum(frame_counts)
    for index in range(remainder):
        frame_counts[index % len(frame_counts)] += 1
    return [{**clip, "frames": frames, "duration": frames / 30} for clip, frames in zip(clips, frame_counts)]


def plan_scenes(clips: list[dict], assets: dict[str, dict]) -> list[dict]:
    """Independent frame-aligned durations: editing one scene never stretches its neighbours."""
    plan = []
    for clip in clips:
        asset = assets.get(clip["asset_id"])
        if not asset or asset["kind"] not in {"image", "video"}:
            raise ValueError("A selected scene asset is missing or is not a video/photo.")
        frames = math.ceil(clip["duration"] * 30)
        if asset["kind"] == "video" and clip["start"] + frames / 30 > asset["metadata"]["duration"] + 1 / 30:
            raise ValueError(f"{asset['name']} has insufficient video for the selected scene duration.")
        if asset["kind"] != "image" and clip.get("effect", "none") != "none":
            raise ValueError("Zoom effects currently apply to photographs only.")
        plan.append({**clip, "frames": frames, "duration": frames / 30})
    duration = sum(clip["frames"] for clip in plan) / 30
    if duration < 2 or duration > MAX_FILM_SECONDS:
        raise ValueError("Scene durations must total between 2 seconds and 30 minutes.")
    return plan


def scene_captions(captions: list[dict], start: float, duration: float) -> list[dict]:
    return [{"start": round(max(0, cue["start"] - start), 6),
             "end": round(min(duration, cue["end"] - start), 6), "text": cue["text"]}
            for cue in captions if cue["end"] > start and cue["start"] < start + duration]


def write_subtitles(captions: list[dict], output: Path, duration: float) -> int:
    def timestamp(seconds: float) -> str:
        value = max(0, round(seconds * 1000))
        hours, value = divmod(value, 3_600_000)
        minutes, value = divmod(value, 60_000)
        seconds, millis = divmod(value, 1000)
        return f"{hours:02}:{minutes:02}:{seconds:02},{millis:03}"

    blocks = []
    for raw in sorted(captions, key=lambda item: item["start"]):
        caption = Caption.model_validate(raw)
        start, end = caption.start, min(caption.end, duration)
        if start >= end:
            continue
        # Do not let imported text inject ASS/SRT formatting commands.
        text = re.sub(r"[\x00-\x1f{}<>]", " ", caption.text).strip()
        if not text:
            continue
        words = text.split()
        lines, current = [], ""
        for word in words:
            if current and len(current) + len(word) + 1 > 38:
                lines.append(current)
                current = word
            else:
                current = f"{current} {word}".strip()
        if current:
            lines.append(current)
        # Split long imported segments into readable two-line cues.
        pairs = [lines[index:index + 2] for index in range(0, len(lines), 2)]
        for index, pair in enumerate(pairs):
            a = start + (end - start) * index / len(pairs)
            b = start + (end - start) * (index + 1) / len(pairs)
            blocks.append(f"{len(blocks) + 1}\n{timestamp(a)} --> {timestamp(b)}\n" + "\n".join(pair) + "\n")
    output.write_text("\n".join(blocks), encoding="utf-8")
    return len(blocks)


def render_video(settings: Settings, payload: dict, job_id: str,
                 progress: Callable[[float, str], None], cancelled: Callable[[], bool]) -> dict:
    project = payload["project"]
    edit = EditSettings.model_validate(project["settings"])
    assets = {asset["id"]: asset for asset in payload["assets"]}
    narration = assets.get(edit.narration_asset_id) if edit.narration_asset_id else None
    music = assets.get(edit.music_asset_id) if edit.music_asset_id else None
    for role, asset_id, asset in (("narration", edit.narration_asset_id, narration), ("music", edit.music_asset_id, music)):
        if asset_id and (not asset or not asset["metadata"].get("has_audio")):
            raise ValueError(f"The selected {role} asset has no audio.")
    duration = edit.target_duration
    if narration:
        duration = narration["metadata"].get("audio_duration")
        if duration is None:
            # Older imports stored only container duration. Probe the audio stream
            # rather than trusting a possibly longer or shorter picture track.
            info = probe(storage_path(settings, narration["path"]))
            audio_stream = next((stream for stream in info["streams"] if stream["codec_type"] == "audio"), None)
            if not audio_stream:
                raise ValueError("The selected narration file has no decodable audio stream.")
            duration = stream_duration(audio_stream, float(info["format"]["duration"]))
        duration = float(duration)
    if duration > settings.max_render_seconds:
        raise ValueError("Narration is longer than the maximum export duration.")
    clips = [clip.model_dump() for clip in edit.clips]
    if edit.timing_mode == "scenes":
        plan = plan_scenes(clips, assets)
        visual_duration = sum(clip["frames"] for clip in plan) / 30
        if narration and duration > visual_duration + 0.01:
            raise ValueError("Narration is longer than the scene timeline. Extend scenes or shorten the recording.")
        duration = visual_duration
    else:
        plan = plan_clips(clips, assets, duration)
    width, height = (1080, 1920) if edit.aspect_ratio == "9:16" else (1920, 1080)
    work = storage_path(settings, f"work/{job_id}")
    work.mkdir(parents=True, exist_ok=True)
    relative_output = f"projects/{project['id']}/exports/{job_id}.mp4"
    destination = storage_path(settings, relative_output)
    destination.parent.mkdir(parents=True, exist_ok=True)
    captions = [caption.model_dump() for caption in edit.captions]
    if narration and edit.subtitles:
        if captions and edit.captions_audio_id != narration["id"]:
            raise ValueError("These subtitles belong to different audio. Transcribe the selected narration or regenerate it.")
        if not captions:
            captions = narration["metadata"].get("captions", [])
        if not captions:
            raise ValueError("The narration has no subtitle timings. Run transcription or turn subtitles off.")
    # Validate captions before spending time encoding visual clips.
    count = write_subtitles(captions, work / "captions.srt", duration) if edit.subtitles else 0
    cache = RenderCache(settings, cancelled)
    normalized = []
    scene_results = []
    elapsed_frames = 0
    for index, clip in enumerate(plan):
        asset = assets[clip["asset_id"]]
        source = storage_path(settings, asset["path"])
        if edit.fit == "crop":
            sizing = f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}"
        else:
            sizing = f"scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black"
        def build_visual(target):
            if asset["kind"] == "image":
                image_path = work / f"image-{index}.png"
                normalized_image(source, image_path)
                arguments = ["-loop", "1", *input_options(image_path)]
            else:
                if clip["effect"] != "none":
                    raise ValueError("Zoom effects currently apply to photographs only.")
                arguments = ["-ss", str(clip["start"]), *input_options(source)]
            visual_filter = f"{sizing},setsar=1,setpts=PTS-STARTPTS,fps=30"
            if clip["effect"] != "none":
                fraction = f"min(on/{max(1, clip['frames'] - 1)},1)"
                zoom = f"1+0.15*{fraction}" if clip["effect"] == "zoom_in" else f"1.15-0.15*{fraction}"
                visual_filter += f",zoompan=z='{zoom}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=1:s={width}x{height}:fps=30"
            arguments += ["-map", "0:v:0", "-an", "-vf", visual_filter + ",tpad=stop_mode=clone:stop_duration=0.034,format=yuv420p",
                          "-frames:v", str(clip["frames"]), *VIDEO_ENCODING, str(target)]
            run_ffmpeg(arguments, work, f"clip-{index}.log", cancelled=cancelled, timeout=settings.render_timeout_seconds)
        output, visual_key, visual_hit = cache.artifact("visual", {
            "source": cache.source_hash(source), "kind": asset["kind"], "start": clip["start"] if asset["kind"] == "video" else 0,
            "frames": clip["frames"], "width": width, "height": height, "fit": edit.fit, "effect": clip["effect"],
        }, build_visual, frames=clip["frames"], dimensions=(width, height))
        local_captions = scene_captions(captions, elapsed_frames / 30, clip["duration"]) if count else []
        output_key = visual_key
        if local_captions:
            caption_file = work / f"captions-{index}.srt"
            local_count = write_subtitles(local_captions, caption_file, clip["duration"])
            if local_count:
                font_size = 18 if edit.aspect_ratio == "9:16" else 22
                def build_captions(target):
                    arguments = [*input_options(output), "-an", "-vf",
                                 f"subtitles=filename={caption_file.name}:force_style='FontName=Arial,FontSize={font_size},Outline=1,Shadow=0,MarginV=26'",
                                 "-frames:v", str(clip["frames"]), *VIDEO_ENCODING, str(target)]
                    run_ffmpeg(arguments, work, f"captions-{index}.log", cancelled=cancelled, timeout=settings.render_timeout_seconds)
                output, output_key, _ = cache.artifact("captions", {"visual": visual_key, "srt": caption_file.read_text(encoding="utf-8"), "font_size": font_size},
                                                      build_captions, frames=clip["frames"], dimensions=(width, height))
        elapsed_frames += clip["frames"]
        normalized.append(output)
        scene_results.append({"id": clip["id"], "revision": clip["revision"], "visual_key": visual_key,
                              "output_key": output_key, "visual_reused": visual_hit, "frames": clip["frames"]})
        progress(5 + (index + 1) / len(plan) * 55, f"Scene {index + 1}/{len(plan)}: {'reused' if visual_hit else 'rendered'}")
    manifest = work / "sequence.txt"
    # Only generated hexadecimal filenames enter this manifest; no user path quoting.
    manifest.write_text("\n".join(f"file '../../cache/render/{path.name}'" for path in normalized), encoding="utf-8")
    progress(65, "Joining clips")
    run_ffmpeg(["-f", "concat", "-safe", "0", "-protocol_whitelist", "file,pipe", "-i", manifest.name,
                "-c", "copy", "visual.mp4"], work, "join.log", cancelled=cancelled, timeout=settings.render_timeout_seconds)

    arguments = []
    filters, audio_inputs = [], []
    next_input = 0
    if narration:
        arguments += input_options(storage_path(settings, narration["path"]))
        filters.append(f"[{next_input}:a:0]asetpts=PTS-STARTPTS,volume={edit.narration_volume},aresample=48000,apad[narration]")
        audio_inputs.append("[narration]")
        next_input += 1
    if music:
        arguments += ["-stream_loop", "-1", *input_options(storage_path(settings, music["path"]))]
        fade_start = max(0, duration - 1)
        filters.append(f"[{next_input}:a:0]asetpts=PTS-STARTPTS,volume={edit.music_volume},aresample=48000,adelay={round(edit.music_offset * 1000)}:all=1,afade=t=out:st={fade_start}:d=1[music]")
        audio_inputs.append("[music]")
        next_input += 1
    if audio_inputs:
        filters.append("".join(audio_inputs) + f"amix=inputs={len(audio_inputs)}:duration=longest:normalize=0,alimiter=limit=0.95:level=0[audio]")
    else:
        arguments += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
        filters.append(f"[{next_input}:a]anull[audio]")
    progress(78, "Mixing audio and subtitles")
    def build_audio(target):
        run_ffmpeg([*arguments, "-filter_complex", ";".join(filters), "-map", "[audio]", "-t", str(duration),
                    "-c:a", "aac", "-b:a", "192k", "-ac", "2", "-ar", "48000", "-map_metadata", "-1", str(target)],
                   work, "audio.log", cancelled=cancelled, timeout=settings.render_timeout_seconds)
    audio_path, _, _ = cache.artifact("audio", {
        "duration": duration, "narration": cache.source_hash(storage_path(settings, narration["path"])) if narration else None,
        "music": cache.source_hash(storage_path(settings, music["path"])) if music else None,
        "narration_volume": edit.narration_volume if narration else None,
        "music_volume": edit.music_volume if music else None, "music_offset": edit.music_offset if music else None,
    }, build_audio, duration=duration)
    progress(92, "Assembling MP4 without re-encoding")
    run_ffmpeg([*input_options(work / "visual.mp4"), *input_options(audio_path), "-map", "0:v:0", "-map", "1:a:0",
                "-c", "copy", "-movflags", "+faststart", "-map_metadata", "-1", "final.mp4"],
               work, "final.log", cancelled=cancelled, timeout=settings.render_timeout_seconds)
    final = work / "final.mp4"
    inspection = probe(final)
    actual = float(inspection["format"]["duration"])
    video = next((stream for stream in inspection["streams"] if stream["codec_type"] == "video"), None)
    audio = next((stream for stream in inspection["streams"] if stream["codec_type"] == "audio"), None)
    if (not video or not audio or (video["width"], video["height"]) != (width, height)
            or abs(actual - duration) > 0.2
            or int(video.get("nb_frames", 0)) != sum(clip["frames"] for clip in plan)
            or abs(float(audio.get("duration", 0)) - duration) > 0.1):
        raise ValueError("The rendered video failed its final media checks.")
    if cancelled():
        from .media import CancelledError
        raise CancelledError("Render cancelled before publishing its output.")
    final.replace(destination)
    (work / "plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
    # These generated intermediates are reproducible; retain only plans/captions/logs.
    # Work is resolved and checked inside storage before any file is removed.
    for temporary in [work / "visual.mp4", *work.glob("image-*.png")]:
        if temporary.resolve().is_relative_to(work.resolve()):
            temporary.unlink(missing_ok=True)
    return {"path": relative_output, "duration": actual, "width": width, "height": height,
            "size": destination.stat().st_size, "caption_count": count, "project_version": project["version"],
            "cache": cache.stats, "scenes": scene_results, "cache_storage": cache.trim(), "video_stream_copy": True}
