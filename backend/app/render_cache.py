"""Content-addressed render artifacts, owned by the single media worker."""

import hashlib
import json
import os
import subprocess
import threading
import uuid
from pathlib import Path

from .config import Settings, binary, storage_path
from .media import CREATE_FLAGS, CancelledError, probe, sha256

RENDER_PROFILE = "scene-cache-v2"
VIDEO_ENCODING = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-threads", "2",
                  "-pix_fmt", "yuv420p", "-profile:v", "high", "-level:v", "4.2",
                  "-bf", "0", "-g", "60", "-keyint_min", "60", "-sc_threshold", "0",
                  "-video_track_timescale", "90000", "-map_metadata", "-1"]


def cache_key(value: dict) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def write_receipt(path: Path, value: dict) -> None:
    temporary = path.with_name(f"{uuid.uuid4().hex}.partial")
    try:
        temporary.write_text(json.dumps(value), encoding="utf-8")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


class RenderCache:
    def __init__(self, settings: Settings, cancelled):
        self.settings = settings
        self.cancelled = cancelled
        self.root = storage_path(settings, "cache/render")
        self.root.mkdir(parents=True, exist_ok=True)
        self.used: set[Path] = set()
        self.source_hashes: dict[Path, str] = {}
        self.verified: dict[str, dict] = {}
        self.guard = threading.Lock()
        self.key_locks: dict[str, threading.Lock] = {}
        self.validation = {"probes": 0, "receipt_reuses": 0}
        # A changed encoder build invalidates old artifacts even when settings match.
        version = subprocess.run([binary("ffmpeg"), "-version"], capture_output=True, check=True,
                                 timeout=15, creationflags=CREATE_FLAGS).stdout
        self.profile = {"renderer": RENDER_PROFILE, "encoder": hashlib.sha256(version).hexdigest()}
        self.stats = {"visual_rendered": 0, "visual_reused": 0, "captions_rendered": 0,
                      "captions_reused": 0, "audio_rendered": 0, "audio_reused": 0}

    def source_hash(self, path: Path) -> str:
        with self.guard:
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
        with self.guard:
            lock = self.key_locks.setdefault(key, threading.Lock())
        # Identical scenes share one build even when requested by two threads.
        with lock:
            return self._artifact(kind, key, build, frames, dimensions, duration)

    def _artifact(self, kind, key, build, frames, dimensions, duration):
        self.check_cancelled()
        path = self.root / f"{key}.mp4"
        receipt = self.root / f"{key}.json"
        contract = {"frames": frames, "dimensions": list(dimensions) if dimensions else None, "duration": duration}
        hit = self.verified.get(key) == contract
        if not hit and path.is_file() and receipt.is_file():
            try:
                saved = json.loads(receipt.read_text(encoding="utf-8"))
                hit = saved["key"] == key and saved["sha256"] == sha256(path)
                if hit:
                    # Identical bytes + the same validation contract preserve the
                    # previous probe's proof. Never substitute mtime/size for SHA.
                    if saved.get("validated") != contract:
                        self.validate(path, frames, dimensions, duration)
                        with self.guard:
                            self.validation["probes"] += 1
                        write_receipt(receipt, {**saved, "validated": contract})
                    else:
                        with self.guard:
                            self.validation["receipt_reuses"] += 1
            except (OSError, ValueError, KeyError, TypeError):
                hit = False
        if not hit:
            temporary = self.root / f"{key}.{uuid.uuid4().hex}.partial.mp4"
            metadata = temporary.with_suffix(".json")
            try:
                build(temporary)
                self.check_cancelled()
                self.validate(temporary, frames, dimensions, duration)
                with self.guard:
                    self.validation["probes"] += 1
                metadata.write_text(json.dumps({"key": key, "sha256": sha256(temporary), "validated": contract}), encoding="utf-8")
                # Unfinished files are never treated as reusable cache hits.
                os.replace(temporary, path)
                os.replace(metadata, receipt)
            finally:
                temporary.unlink(missing_ok=True)
                metadata.unlink(missing_ok=True)
        path.touch()
        with self.guard:
            self.used.add(path)
            self.verified[key] = contract
            self.stats[f"{kind}_{'reused' if hit else 'rendered'}"] += 1
        return path, key, hit

    def export_receipt(self, project_id: str, dependencies: dict) -> Path:
        key = cache_key({"profile": self.profile, "assembly": 1, **dependencies})
        return storage_path(self.settings, f"projects/{project_id}/exports/assembled-{key}.json")

    def find_export(self, receipt: Path) -> dict | None:
        self.check_cancelled()
        try:
            saved = json.loads(receipt.read_text(encoding="utf-8"))
            result = saved["result"]
            path = storage_path(self.settings, result["path"])
            if path.parent != receipt.parent or path.suffix != ".mp4":
                return None
            if path.stat().st_size == result["size"] and sha256(path) == saved["sha256"]:
                self.check_cancelled()
                return result
        except (OSError, ValueError, KeyError, TypeError):
            pass
        return None

    def remember_export(self, receipt: Path, result: dict) -> None:
        path = storage_path(self.settings, result["path"])
        write_receipt(receipt, {"sha256": sha256(path), "result": result})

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
