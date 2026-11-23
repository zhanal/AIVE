"""Deterministic montage rendering from an immutable job input snapshot."""

import json
import math
import re
from pathlib import Path
from typing import Callable

from .config import Settings, storage_path
from .media import input_options, normalized_image, probe, run_ffmpeg, stream_duration
from .schemas import Caption, EditSettings


def plan_clips(clips: list[dict], assets: dict[str, dict], duration: float) -> list[dict]:
    if not clips:
        raise ValueError("Add at least one video or photo to the sequence.")
    if not math.isfinite(duration) or duration < 2 or duration > 600:
        raise ValueError("The final video must be between 2 seconds and 10 minutes.")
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
    plan = plan_clips([clip.model_dump() for clip in edit.clips], assets, duration)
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
    normalized = []
    for index, clip in enumerate(plan):
        asset = assets[clip["asset_id"]]
        source = storage_path(settings, asset["path"])
        if asset["kind"] == "image":
            image_path = work / f"image-{index}.png"
            normalized_image(source, image_path)
            arguments = ["-loop", "1", *input_options(image_path)]
        else:
            arguments = ["-ss", str(clip["start"]), *input_options(source)]
        if edit.fit == "crop":
            sizing = f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}"
        else:
            sizing = f"scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black"
        output = work / f"clip-{index:03}.mp4"
        arguments += ["-map", "0:v:0", "-an", "-vf", f"{sizing},setsar=1,setpts=PTS-STARTPTS,fps=30,tpad=stop_mode=clone:stop_duration=0.034,format=yuv420p",
                      "-frames:v", str(clip["frames"]), "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
                      "-threads", "2", "-map_metadata", "-1", str(output)]
        progress(5 + index / len(plan) * 55, f"Preparing clip {index + 1} of {len(plan)}")
        run_ffmpeg(arguments, work, f"clip-{index}.log", cancelled=cancelled, timeout=settings.render_timeout_seconds)
        encoded = next((stream for stream in probe(output)["streams"] if stream["codec_type"] == "video"), None)
        if not encoded or int(encoded.get("nb_frames", 0)) != clip["frames"]:
            raise ValueError(f"{asset['name']} does not contain enough decodable video for this trim. Shorten its duration, choose an earlier start, or add another clip/photo.")
        normalized.append(output)
    manifest = work / "sequence.txt"
    manifest.write_text("\n".join(f"file '{path.name}'" for path in normalized), encoding="utf-8")
    progress(65, "Joining clips")
    run_ffmpeg(["-f", "concat", "-safe", "1", "-protocol_whitelist", "file,pipe", "-i", manifest.name,
                "-c", "copy", "visual.mp4"], work, "join.log", cancelled=cancelled, timeout=settings.render_timeout_seconds)

    arguments = [*input_options(work / "visual.mp4")]
    filters, audio_inputs = [], []
    next_input = 1
    if narration:
        arguments += input_options(storage_path(settings, narration["path"]))
        filters.append(f"[{next_input}:a:0]asetpts=PTS-STARTPTS,volume={edit.narration_volume},aresample=48000,apad[narration]")
        audio_inputs.append("[narration]")
        next_input += 1
    if music:
        arguments += ["-stream_loop", "-1", *input_options(storage_path(settings, music["path"]))]
        fade_start = max(0, duration - 1)
        filters.append(f"[{next_input}:a:0]asetpts=PTS-STARTPTS,volume={edit.music_volume},aresample=48000,afade=t=out:st={fade_start}:d=1[music]")
        audio_inputs.append("[music]")
        next_input += 1
    if audio_inputs:
        filters.append("".join(audio_inputs) + f"amix=inputs={len(audio_inputs)}:duration=longest:normalize=0,alimiter=limit=0.95:level=0[audio]")
    else:
        arguments += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
        filters.append(f"[{next_input}:a]anull[audio]")
    if count:
        font_size = 18 if edit.aspect_ratio == "9:16" else 22
        filters.append(f"[0:v]subtitles=filename=captions.srt:force_style='FontName=Arial,FontSize={font_size},Outline=1,Shadow=0,MarginV=26'[video]")
    else:
        filters.append("[0:v]null[video]")
    progress(78, "Mixing audio and subtitles")
    arguments += ["-filter_complex", ";".join(filters), "-map", "[video]", "-map", "[audio]", "-t", str(duration),
                  "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-threads", "2", "-pix_fmt", "yuv420p",
                  "-c:a", "aac", "-b:a", "192k", "-ac", "2", "-ar", "48000", "-movflags", "+faststart",
                  "-map_metadata", "-1", "final.mp4"]
    run_ffmpeg(arguments, work, "final.log", cancelled=cancelled, timeout=settings.render_timeout_seconds)
    final = work / "final.mp4"
    inspection = probe(final)
    actual = float(inspection["format"]["duration"])
    video = next((stream for stream in inspection["streams"] if stream["codec_type"] == "video"), None)
    audio = next((stream for stream in inspection["streams"] if stream["codec_type"] == "audio"), None)
    if (not video or not audio or (video["width"], video["height"]) != (width, height)
            or abs(actual - duration) > 0.2
            or int(video.get("nb_frames", 0)) != math.ceil(duration * 30)
            or abs(float(audio.get("duration", 0)) - duration) > 0.1):
        raise ValueError("The rendered video failed its final media checks.")
    if cancelled():
        from .media import CancelledError
        raise CancelledError("Render cancelled before publishing its output.")
    final.replace(destination)
    (work / "plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
    # These generated intermediates are reproducible; retain only plans/captions/logs.
    # Work is resolved and checked inside storage before any file is removed.
    for temporary in [*normalized, work / "visual.mp4", *work.glob("image-*.png")]:
        if temporary.resolve().is_relative_to(work.resolve()):
            temporary.unlink(missing_ok=True)
    return {"path": relative_output, "duration": actual, "width": width, "height": height,
            "size": destination.stat().st_size, "caption_count": count, "project_version": project["version"]}
