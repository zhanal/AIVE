"""Paths and configuration shared by the API and the separate worker."""

import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    max_upload_bytes: int = 200 * 1024 * 1024
    max_project_bytes: int = 2 * 1024 * 1024 * 1024
    max_media_seconds: int = 1800
    max_render_seconds: int = 1800
    max_cache_bytes: int = 8 * 1024 * 1024 * 1024
    render_timeout_seconds: int = 1800
    render_parallel_scenes: int = 2
    api_origin: str = "http://127.0.0.1:8000"
    frontend_origin: str = "http://127.0.0.1:3000"

    def __post_init__(self):
        if self.render_parallel_scenes not in (1, 2):
            raise ValueError("Render parallelism must be 1 or 2 scenes.")
        for origin in (self.api_origin, self.frontend_origin):
            parsed = urlsplit(origin)
            local = parsed.hostname in {"localhost", "127.0.0.1", "::1"}
            if (not parsed.hostname or parsed.scheme not in {"http", "https"} or
                    parsed.username or parsed.password or parsed.path or parsed.query or parsed.fragment or
                    (not local and parsed.scheme != "https")):
                raise ValueError("Editor origins must be HTTPS origins without a path; HTTP is allowed on loopback only.")
            try:
                parsed.port
            except ValueError as error:
                raise ValueError("The editor origin has an invalid port.") from error

    @property
    def database(self) -> Path:
        return self.data_dir / "editor.sqlite3"

    def prepare(self) -> None:
        for name in ("projects", "work", "models", "private"):
            (self.data_dir / name).mkdir(parents=True, exist_ok=True)


def settings_from_env() -> Settings:
    load_dotenv(ROOT / "backend" / ".env", override=False)
    settings = Settings(data_dir=Path(os.environ.get("VIDEO_EDITOR_STORAGE", ROOT / "storage")).resolve(),
                        render_parallel_scenes=int(os.environ.get("VIDEO_EDITOR_RENDER_SCENES", "2")),
                        api_origin=os.environ.get("VIDEO_EDITOR_API_ORIGIN", "http://127.0.0.1:8000").rstrip("/"),
                        frontend_origin=os.environ.get("VIDEO_EDITOR_FRONTEND_ORIGIN", "http://127.0.0.1:3000").rstrip("/"))
    settings.prepare()
    return settings


def binary(name: str) -> str:
    configured = os.environ.get(f"{name.upper()}_PATH")
    if configured:
        executable = Path(configured).expanduser().resolve()
        if not executable.is_file():
            raise ValueError(f"{name.upper()}_PATH does not point to an existing executable.")
        return str(executable)
    local = ROOT / ".tools" / "ffmpeg"
    if local.exists():
        matches = sorted(local.glob(f"**/{name}.exe" if os.name == "nt" else f"**/{name}"))
        if matches:
            return str(matches[0])
    executable = shutil.which(name)
    if not executable:
        raise ValueError(f"{name} is missing. Run scripts/Install-FFmpeg.ps1 or configure {name.upper()}_PATH.")
    return executable


def storage_path(settings: Settings, relative: str) -> Path:
    """Resolve a stored relative path without permitting access outside storage."""
    base = settings.data_dir.resolve()
    result = (base / relative).resolve()
    if result == base or not result.is_relative_to(base):
        raise ValueError("The requested file is outside project storage.")
    return result
