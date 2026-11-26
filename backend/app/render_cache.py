"""Content-addressed render artifacts, owned by the single media worker."""

import hashlib
import json
import os
import subprocess
import uuid
from pathlib import Path

from .config import Settings, binary, storage_path
from .media import CREATE_FLAGS, CancelledError, probe, sha256

RENDER_PROFILE = "scene-cache-v1"
VIDEO_ENCODING = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-threads", "2",
                  "-pix_fmt", "yuv420p", "-profile:v", "high", "-level:v", "4.2",
                  "-bf", "0", "-g", "60", "-keyint_min", "60", "-sc_threshold", "0",
                  "-video_track_timescale", "90000", "-map_metadata", "-1"]


def cache_key(value: dict) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


class RenderCache:
    def __init__(self, settings: Settings, cancelled):
        self.settings = settings
        self.cancelled = cancelled
        self.root = storage_path(settings, "cache/render")
        self.root.mkdir(parents=True, exist_ok=True)
        self.used: set[Path] = set()
        self.source_hashes: dict[Path, str] = {}
        self.verified: set[str] = set()
        # A changed encoder build invalidates old artifacts even when settings match.
        version = subprocess.run([binary("ffmpeg"), "-version"], capture_output=True, check=True,
                                 timeout=15, creationflags=CREATE_FLAGS).stdout
        self.profile = {"renderer": RENDER_PROFILE, "encoder": hashlib.sha256(version).hexdigest()}
        self.stats = {"visual_rendered": 0, "visual_reused": 0, "captions_rendered": 0,
                      "captions_reused": 0, "audio_rendered": 0, "audio_reused": 0}

    def source_hash(self, path: Path) -> str:
        if path not in self.source_hashes:
            self.check_cancelled()
            self.source_hashes[path] = sha256(path)
        return self.source_hashes[path]

    def check_cancelled(self):
        if self.cancelled():
            raise CancelledError("Render cancelled while preparing cached scenes.")

    def artifact(self, kind: str, dependencies: dict, build, *, frames: int | None = None,
                 dimensions: tuple[int, int] | None = None, duration: float | None = None) -> tuple[Path, str, bool]:
        self.check_cancelled()
        key = cache_key({"kind": kind, "profile": self.profile, "dependencies": dependencies})
        path = self.root / f"{key}.mp4"
        receipt = self.root / f"{key}.json"
        hit = key in self.verified
        if not hit and path.is_file() and receipt.is_file():
            try:
                saved = json.loads(receipt.read_text(encoding="utf-8"))
                hit = saved["key"] == key and saved["sha256"] == sha256(path)
                if hit:
                    self.validate(path, frames, dimensions, duration)
            except (OSError, ValueError, KeyError, TypeError):
                hit = False
        if not hit:
            temporary = self.root / f"{key}.{uuid.uuid4().hex}.partial.mp4"
            metadata = temporary.with_suffix(".json")
            try:
                build(temporary)
                self.check_cancelled()
                self.validate(temporary, frames, dimensions, duration)
                metadata.write_text(json.dumps({"key": key, "sha256": sha256(temporary)}), encoding="utf-8")
                # Unfinished files are never treated as reusable cache hits.
                os.replace(temporary, path)
                os.replace(metadata, receipt)
            finally:
                temporary.unlink(missing_ok=True)
                metadata.unlink(missing_ok=True)
        path.touch()
        self.used.add(path)
        self.verified.add(key)
        self.stats[f"{kind}_{'reused' if hit else 'rendered'}"] += 1
        return path, key, hit

    @staticmethod
    def validate(path: Path, frames, dimensions, duration):
        streams = probe(path)["streams"]
        if frames is not None:
            video = next((item for item in streams if item["codec_type"] == "video"), None)
            if (not video or len(streams) != 1 or video["codec_name"] != "h264"
                    or (video["width"], video["height"]) != dimensions
                    or video.get("pix_fmt") != "yuv420p" or video.get("time_base") != "1/90000"
                    or video.get("r_frame_rate") != "30/1" or int(video.get("nb_frames", 0)) != frames):
                raise ValueError("A scene does not contain enough decodable video or has incompatible encoding parameters.")
        else:
            audio = next((item for item in streams if item["codec_type"] == "audio"), None)
            if not audio or len(streams) != 1 or audio["codec_name"] != "aac" or abs(float(audio.get("duration", 0)) - duration) > 0.1:
                raise ValueError("The cached audio failed its duration or codec checks.")

    def trim(self) -> dict:
        """Evict least recently used artifacts; never evict this export's dependencies."""
        paths = [path for path in self.root.glob("*.mp4") if ".partial." not in path.name]
        sizes = {path: path.stat().st_size for path in paths}
        total = sum(sizes.values())
        for path in sorted(paths, key=lambda item: item.stat().st_mtime):
            if total <= self.settings.max_cache_bytes:
                break
            if path in self.used:
                continue
            path.unlink(missing_ok=True)
            path.with_suffix(".json").unlink(missing_ok=True)
            total -= sizes[path]
        return {"bytes": total, "budget_bytes": self.settings.max_cache_bytes,
                "over_budget": total > self.settings.max_cache_bytes}
