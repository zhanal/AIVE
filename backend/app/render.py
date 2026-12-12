"""Deterministic montage rendering from an immutable job input snapshot."""

import json
import math
import re
import threading
from contextlib import ExitStack
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Callable

from .config import Settings, storage_path
from .media import input_options, normalized_animation, normalized_image, probe, run_ffmpeg, stream_duration
from .schemas import Caption, EditSettings, MAX_FILM_SECONDS
from .render_cache import RenderCache, VIDEO_ENCODING
from .commons import credits_for
from .story_audio import assemble_narration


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
        frames = math.ceil(clip["duration"] * 30 - 1e-8)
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
        if narration and not edit.timeline_narration and duration > visual_duration + 0.01:
            raise ValueError("Narration is longer than the scene timeline. Extend scenes or shorten the recording.")
        duration = visual_duration
    else:
        plan = plan_clips(clips, assets, duration)
    if edit.timeline_narration:
        if not narration or not narration["metadata"].get("segmented_narration"):
            raise ValueError("Rebuild this story to create narration linked to its scenes.")
        source_duration = float(narration["metadata"].get("audio_duration") or narration["metadata"]["duration"])
        if any(clip.get("narration_start") is not None and clip["narration_start"] + clip["duration"] > source_duration + 0.001 for clip in plan):
            raise ValueError("A scene points beyond its narration. Rebuild the story from the essay.")
    width, height = (1080, 1920) if edit.aspect_ratio == "9:16" else (1920, 1080)
    work = storage_path(settings, f"work/{job_id}")
    work.mkdir(parents=True, exist_ok=True)
    relative_output = f"projects/{project['id']}/exports/{job_id}.mp4"
    destination = storage_path(settings, relative_output)
    destination.parent.mkdir(parents=True, exist_ok=True)
    captions = [caption.model_dump() for caption in edit.captions]
    if edit.timeline_narration:
        captions, offset = [], 0
        for clip in plan:
            captions.extend({**cue, "start": cue["start"] + offset, "end": min(cue["end"], clip["duration"]) + offset}
                            for cue in clip["local_captions"] if cue["start"] < clip["duration"])
            offset += clip["duration"]
    if narration and edit.subtitles and not edit.timeline_narration:
        if captions and edit.captions_audio_id != narration["id"]:
            raise ValueError("These subtitles belong to different audio. Transcribe the selected narration or regenerate it.")
        if not captions:
            captions = narration["metadata"].get("captions", [])
        if not captions:
            raise ValueError("The narration has no subtitle timings. Run transcription or turn subtitles off.")
    # Validate captions before spending time encoding visual clips.
    count = write_subtitles(captions, work / "captions.srt", duration) if edit.subtitles else 0
    stopped = threading.Event()
    scene_cancelled = lambda: stopped.is_set() or cancelled()
    cache = RenderCache(settings, scene_cancelled)
    normalized = [None] * len(plan)
    scene_results = [None] * len(plan)
    starts = []
    elapsed_frames = 0
    for clip in plan:
        starts.append(elapsed_frames / 30)
        elapsed_frames += clip["frames"]

    def render_scene(index):
        clip = plan[index]
        asset = assets[clip["asset_id"]]
        source = storage_path(settings, asset["path"])
        if edit.fit == "crop":
            sizing = f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}"
        else:
            sizing = f"scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black"
        animated = asset["kind"] == "image" and bool(asset["metadata"].get("animated"))
        def build_visual(target):
            with ExitStack() as temporary:
                if animated:
                    frame_dir = Path(temporary.enter_context(TemporaryDirectory(prefix=f"animation-{index}-", dir=work)))
                    manifest = normalized_animation(source, frame_dir, clip["duration"], scene_cancelled)
                    arguments = ["-protocol_whitelist", "file,pipe", "-format_whitelist", "concat,image2,png_pipe",
                                 "-f", "concat", "-safe", "0", "-i", str(manifest)]
                elif asset["kind"] == "image":
                    image_path = work / f"image-{index}.png"
                    normalized_image(source, image_path)
                    arguments = ["-framerate", "30", *input_options(image_path)]
                else:
                    if clip["effect"] != "none":
                        raise ValueError("Zoom effects currently apply to photographs only.")
                    arguments = ["-ss", str(clip["start"]), *input_options(source)]
                visual_filter = f"{sizing},setsar=1,setpts=PTS-STARTPTS,fps=30"
                if asset["kind"] == "image" and not animated:
                    # Size one still frame before repeating it in memory.
                    visual_filter = f"{sizing},setsar=1,loop=loop=-1:size=1:start=0,setpts=N/(30*TB),fps=30"
                if clip["effect"] != "none":
                    fraction = f"min(on/{max(1, clip['frames'] - 1)},1)"
                    zoom = f"1+0.15*{fraction}" if clip["effect"] == "zoom_in" else f"1.15-0.15*{fraction}"
                    visual_filter += f",zoompan=z='{zoom}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=1:s={width}x{height}:fps=30"
                arguments += ["-map", "0:v:0", "-an", "-vf", visual_filter + ",tpad=stop_mode=clone:stop_duration=0.034,format=yuv420p",
                              "-frames:v", str(clip["frames"]), *VIDEO_ENCODING, str(target)]
                run_ffmpeg(["-filter_threads", "1", *arguments], work, f"clip-{index}.log", cancelled=scene_cancelled, timeout=settings.render_timeout_seconds)
        output, visual_key, visual_hit = cache.artifact("visual", {
            "source": cache.source_hash(source), "kind": asset["kind"], "start": clip["start"] if asset["kind"] == "video" else 0,
            "frames": clip["frames"], "width": width, "height": height, "fit": edit.fit, "effect": clip["effect"],
            **({"animation": 1} if animated else {}),
        }, build_visual, frames=clip["frames"], dimensions=(width, height))
        local_captions = scene_captions(captions, starts[index], clip["duration"]) if count else []
        output_key = visual_key
        if local_captions:
            caption_file = work / f"captions-{index}.srt"
            local_count = write_subtitles(local_captions, caption_file, clip["duration"])
            if local_count:
                font_size = 18 if edit.aspect_ratio == "9:16" else 22
                style = (f"FontName=Arial,FontSize={font_size},PrimaryColour=&H00FFFFFF,Outline=1,Shadow=0,MarginV=26"
                         if edit.subtitle_style == "classic" else
                         f"FontName=Arial,FontSize={font_size + 2},Bold=1,PrimaryColour=&H0098DFFF,BackColour=&H60000000,BorderStyle=3,Outline=3,Shadow=0,MarginV=32")
                def build_captions(target):
                    arguments = [*input_options(output), "-an", "-vf",
                                 f"subtitles=filename={caption_file.name}:force_style='{style}'",
                                 "-frames:v", str(clip["frames"]), *VIDEO_ENCODING, str(target)]
                    run_ffmpeg(["-filter_threads", "1", *arguments], work, f"captions-{index}.log", cancelled=scene_cancelled, timeout=settings.render_timeout_seconds)
                output, output_key, _ = cache.artifact("captions", {"visual": visual_key, "srt": caption_file.read_text(encoding="utf-8"), "style": style},
                                                      build_captions, frames=clip["frames"], dimensions=(width, height))
        return output, {"id": clip["id"], "revision": clip["revision"], "visual_key": visual_key,
                        "output_key": output_key, "visual_reused": visual_hit, "frames": clip["frames"]}

    # Completion order is independent of playback order. Keep results indexed.
    pool = ThreadPoolExecutor(max_workers=settings.render_parallel_scenes, thread_name_prefix="scene")
    futures = {}
    try:
        futures = {pool.submit(render_scene, index): index for index in range(len(plan))}
        for completed, future in enumerate(as_completed(futures), 1):
            index = futures[future]
            normalized[index], scene_results[index] = future.result()
            progress(5 + completed / len(plan) * 55, f"Scenes ready: {completed}/{len(plan)}")
    finally:
        # Cancel queued work and reap running FFmpeg processes on any failure.
        stopped.set()
        pool.shutdown(wait=True, cancel_futures=True)
    stopped.clear()
    manifest = work / "sequence.txt"
    # Only generated hexadecimal filenames enter this manifest; no user path quoting.
    manifest.write_text("\n".join(f"file '../../cache/render/{path.name}'" for path in normalized), encoding="utf-8")

    arguments = []
    filters, audio_inputs = [], []
    next_input = 0
    timeline_audio = work / "timeline-narration.wav"
    if narration:
        arguments += input_options(timeline_audio if edit.timeline_narration else storage_path(settings, narration["path"]))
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
        if edit.timeline_narration:
            assemble_narration(storage_path(settings, narration["path"]), plan, timeline_audio, cancelled)
        run_ffmpeg([*arguments, "-filter_complex", ";".join(filters), "-map", "[audio]", "-t", str(duration),
                    "-c:a", "aac", "-b:a", "192k", "-ac", "2", "-ar", "48000", "-map_metadata", "-1", str(target)],
                   work, "audio.log", cancelled=cancelled, timeout=settings.render_timeout_seconds)
    audio_path, audio_key, _ = cache.artifact("audio", {
        "narration_ranges": [[clip.get("narration_start"), clip["frames"]] for clip in plan] if edit.timeline_narration else None,
        "duration": duration, "narration": cache.source_hash(storage_path(settings, narration["path"])) if narration else None,
        "music": cache.source_hash(storage_path(settings, music["path"])) if music else None,
        "narration_volume": edit.narration_volume if narration else None,
        "music_volume": edit.music_volume if music else None, "music_offset": edit.music_offset if music else None,
    }, build_audio, duration=duration)
    timeline_audio.unlink(missing_ok=True)
    credit_path = destination.with_suffix(".credits.txt")
    credit_path.write_text(credits_for(plan, assets) + "\nMusic: " + (music["metadata"].get("credit", music["name"]) if music else "None"), encoding="utf-8")
    credits_relative = credit_path.relative_to(settings.data_dir).as_posix()
    receipt = cache.export_receipt(project["id"], {"scenes": [scene["output_key"] for scene in scene_results],
                                                 "audio": audio_key})
    reused = cache.find_export(receipt)
    if reused:
        progress(98, "Reusing the verified completed MP4")
        for temporary in work.glob("image-*.png"):
            if temporary.resolve().is_relative_to(work.resolve()):
                temporary.unlink(missing_ok=True)
        cache.check_cancelled()
        return {**reused, "credits_path": credits_relative, "caption_count": count, "project_version": project["version"],
                "cache": cache.stats, "cache_validation": cache.validation, "scenes": scene_results,
                "cache_storage": cache.trim(), "video_stream_copy": True, "export_reused": True}
    progress(92, "Assembling MP4 without re-encoding")
    run_ffmpeg(["-f", "concat", "-safe", "0", "-protocol_whitelist", "file,pipe", "-i", manifest.name,
                *input_options(audio_path), "-map", "0:v:0", "-map", "1:a:0",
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
    for temporary in work.glob("image-*.png"):
        if temporary.resolve().is_relative_to(work.resolve()):
            temporary.unlink(missing_ok=True)
    result = {"path": relative_output, "duration": actual, "width": width, "height": height,
              "size": destination.stat().st_size}
    cache.remember_export(receipt, result)
    return {**result, "credits_path": credits_relative, "caption_count": count, "project_version": project["version"],
            "cache": cache.stats, "cache_validation": cache.validation, "scenes": scene_results,
            "cache_storage": cache.trim(), "video_stream_copy": True, "export_reused": False}
