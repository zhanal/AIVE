"""Inspect local media and execute bounded, cancellable FFmpeg processes."""

import hashlib
import json
import math
import os
import subprocess
import time
import warnings
from pathlib import Path
from typing import Callable

from PIL import Image, ImageOps

from .config import Settings, binary

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm"}
AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg"}
ALLOWED_EXTENSIONS = IMAGE_EXTENSIONS | VIDEO_EXTENSIONS | AUDIO_EXTENSIONS
MEDIA_FORMATS = "mov,matroska,mp3,wav,aac,flac,ogg,image2,jpeg_pipe,png_pipe,webp_pipe"
CREATE_FLAGS = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
MAX_ANIMATION_FRAMES = 10_000
MAX_ANIMATION_PIXELS = 500_000_000
MAX_ANIMATION_BYTES = 512 * 1024 * 1024


class CancelledError(Exception):
    pass


def sha256(path: Path) -> str:
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def probe(path: Path) -> dict:
    command = [binary("ffprobe"), "-v", "error", "-protocol_whitelist", "file,pipe",
               "-format_whitelist", MEDIA_FORMATS, "-show_streams", "-show_format", "-of", "json", str(path)]
    try:
        result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                timeout=30, check=True, creationflags=CREATE_FLAGS)
        return json.loads(result.stdout)
    except (subprocess.SubprocessError, json.JSONDecodeError) as error:
        raise ValueError("This file could not be read as supported local media. Try exporting it as MP4, WAV, or MP3.") from error


def stream_duration(stream: dict, container_duration: float) -> float:
    """Use a stream's own duration when available; containers can mix lengths."""
    try:
        duration = float(stream.get("duration", container_duration))
    except (TypeError, ValueError):
        return container_duration
    return min(duration, container_duration) if math.isfinite(duration) and duration > 0 else container_duration


def inspect_media(path: Path, settings: Settings) -> tuple[str, dict]:
    suffix = path.suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise ValueError("Unsupported format. Use MP4/MOV/MKV/WebM, JPG/PNG/WebP/GIF, or MP3/WAV/M4A/AAC/FLAC/OGG.")
    if suffix in IMAGE_EXTENSIONS:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                with Image.open(path) as image:
                    width, height = image.size
                    if width * height > 20_000_000 or max(width, height) > 8000:
                        raise ValueError("Images must be at most 20 megapixels and 8000 pixels on either side.")
                    frame_count = getattr(image, "n_frames", 1)
                    animated = frame_count > 1
                    if image.format not in {"JPEG", "PNG", "WEBP", "GIF"}:
                        raise ValueError("Use a JPG, PNG, WebP, or GIF image.")
                    if animated and image.format not in {"WEBP", "GIF"}:
                        raise ValueError("Use GIF or WebP for animated images.")
                    if frame_count > MAX_ANIMATION_FRAMES:
                        raise ValueError("Animations must contain at most 10,000 frames.")
                    image.verify()
            return "image", {"width": width, "height": height, "duration": None, "has_audio": False,
                             "animated": animated, "frame_count": frame_count}
        except (OSError, Image.DecompressionBombWarning, Image.DecompressionBombError) as error:
            raise ValueError("This image is corrupt or too large.") from error
    details = probe(path)
    streams = details.get("streams", [])
    videos = [stream for stream in streams if stream.get("codec_type") == "video" and not stream.get("disposition", {}).get("attached_pic")]
    audio = [stream for stream in streams if stream.get("codec_type") == "audio"]
    try:
        duration = float(details.get("format", {}).get("duration", 0))
    except (TypeError, ValueError) as error:
        raise ValueError("The media file has no readable duration.") from error
    if not math.isfinite(duration) or duration <= 0 or duration > settings.max_media_seconds:
        raise ValueError(f"Media must have a valid duration of at most {settings.max_media_seconds // 60} minutes.")
    if suffix in VIDEO_EXTENSIONS:
        if not videos:
            raise ValueError("This video file has no video stream.")
        video = videos[0]
        width, height = int(video.get("width", 0)), int(video.get("height", 0))
        if min(width, height) < 16 or max(width, height) > 4096 or width * height > 9_000_000:
            raise ValueError("Video dimensions must be between 16 pixels and 4K (up to 9 megapixels).")
        return "video", {"duration": stream_duration(video, duration), "width": width, "height": height,
                         "codec": video.get("codec_name"), "has_audio": bool(audio),
                         "audio_duration": stream_duration(audio[0], duration) if audio else None}
    if not audio:
        raise ValueError("This audio file has no audio stream.")
    audio_duration = stream_duration(audio[0], duration)
    return "audio", {"duration": audio_duration, "audio_duration": audio_duration,
                     "has_audio": True, "codec": audio[0].get("codec_name")}


def normalized_image(source: Path, target: Path) -> None:
    with Image.open(source) as image:
        ImageOps.exif_transpose(image).convert("RGB").save(target, format="PNG")


def normalized_animation(source: Path, directory: Path, duration: float,
                         cancelled: Callable[[], bool]) -> Path:
    """Decode one cycle; the manifest contains only generated names and options."""
    schedule = []
    elapsed = pixels = size = 0
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(source) as image:
                frame_count = getattr(image, "n_frames", 1)
                if frame_count > MAX_ANIMATION_FRAMES:
                    raise ValueError("Animations must contain at most 10,000 frames.")
                for index in range(frame_count):
                    if cancelled():
                        raise CancelledError("Animation preparation cancelled.")
                    image.seek(index)
                    image.load()  # WebP publishes its frame duration after loading.
                    pixels += image.width * image.height
                    if pixels > MAX_ANIMATION_PIXELS:
                        raise ValueError("This animation is too large to prepare. Reduce its dimensions or frame count.")
                    try:
                        delay = float(image.info.get("duration", 100)) / 1000
                    except (TypeError, ValueError):
                        delay = 0.1
                    if not math.isfinite(delay) or delay <= 0:
                        delay = 0.1
                    delay = max(0.01, delay)
                    filename = f"frame-{index:05d}.png"
                    path = directory / filename
                    ImageOps.exif_transpose(image).convert("RGBA").save(path, format="PNG")
                    size += path.stat().st_size
                    if size > MAX_ANIMATION_BYTES:
                        raise ValueError("This animation needs too much temporary storage. Reduce its size or frame count.")
                    schedule.append((filename, delay))
                    elapsed += delay
                    if elapsed >= duration:
                        break
    except (OSError, EOFError, Image.DecompressionBombWarning, Image.DecompressionBombError) as error:
        raise ValueError("This animation is corrupt or too large.") from error
    if not schedule:
        raise ValueError("This animation contains no readable frames.")
    manifest = directory / "animation.ffconcat"
    remaining = duration
    with manifest.open("w", encoding="ascii") as output:
        output.write("ffconcat version 1.0\n")
        while remaining > 1e-8:
            for filename, delay in schedule:
                if cancelled():
                    raise CancelledError("Animation preparation cancelled.")
                segment = min(delay, remaining)
                output.write(f"file '{filename}'\noption framerate 1000\nduration {segment:.9f}\n")
                remaining -= segment
                if remaining <= 1e-8:
                    break
        # Timestamp the final image through the scene end; output is frame-limited.
        output.write(f"file '{filename}'\noption framerate 1000\n")
    return manifest


def run_ffmpeg(arguments: list[str], work: Path, log_name: str, *,
               cancelled: Callable[[], bool], timeout: int = 1800) -> None:
    """Only execute arguments we construct; no shell or user-supplied commands."""
    command = [binary("ffmpeg"), "-hide_banner", "-loglevel", "error", "-nostdin", "-y", *arguments]
    log_path = work / log_name
    started = time.monotonic()
    with log_path.open("wb") as log:
        process = subprocess.Popen(command, cwd=work, stdout=log, stderr=log, creationflags=CREATE_FLAGS)
        try:
            while process.poll() is None:
                if cancelled():
                    raise CancelledError("Processing was cancelled.")
                if time.monotonic() - started > timeout:
                    raise ValueError("Media processing exceeded its time limit. Try shorter or smaller inputs.")
                time.sleep(0.15)
        except BaseException:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
            raise
    if process.returncode:
        detail = log_path.read_text(encoding="utf-8", errors="replace")[-1200:]
        raise ValueError("FFmpeg could not process the media. " + detail)


def input_options(path: Path) -> list[str]:
    return ["-protocol_whitelist", "file,pipe", "-format_whitelist", MEDIA_FORMATS, "-i", str(path)]
