"""Validated commands. A render uses a saved snapshot of these settings."""

from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator

MAX_SCENES = 200
MAX_FILM_SECONDS = 1800


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)


class Clip(StrictModel):
    # A sequence occurrence has its own identity, even when it reuses an asset.
    id: str = Field(default_factory=lambda: uuid4().hex, pattern=r"^[A-Za-z0-9_-]{1,80}$")
    asset_id: str = Field(min_length=1, max_length=80)
    start: float = Field(default=0, ge=0, le=1800)
    duration: float = Field(default=5, ge=0.25, le=600)
    effect: Literal["none", "zoom_in", "zoom_out"] = "none"
    revision: int = Field(default=1, ge=1)
    narration_start: float | None = Field(default=None, ge=0, le=1800)
    narration_text: str = Field(default="", max_length=12000)
    local_captions: list["Caption"] = Field(default_factory=list, max_length=2000)
    image_query: str = Field(default="", max_length=240)
    source_mode: Literal["manual", "automatic"] = "manual"


class Caption(StrictModel):
    start: float = Field(ge=0, le=1800)
    end: float = Field(gt=0, le=1800)
    text: str = Field(min_length=1, max_length=300)

    @model_validator(mode="after")
    def ordered(self):
        if self.end <= self.start:
            raise ValueError("A caption must end after it starts.")
        return self


class PublishingSettings(StrictModel):
    title: str = Field(default="", max_length=100)
    description: str = Field(default="", max_length=5000)
    privacy: Literal["private", "unlisted", "public"] = "private"
    thumbnail_asset_id: str | None = None
    made_for_kids: bool = False
    synthetic_media: bool = False


class EditSettings(StrictModel):
    aspect_ratio: Literal["9:16", "16:9"] = "9:16"
    fit: Literal["crop", "contain"] = "contain"
    target_duration: float = Field(default=30, ge=2, le=MAX_FILM_SECONDS)
    timing_mode: Literal["fit", "scenes"] = "fit"
    clips: list[Clip] = Field(default_factory=list, max_length=MAX_SCENES)
    narration_asset_id: str | None = None
    music_asset_id: str | None = None
    narration_volume: float = Field(default=1, ge=0, le=2)
    music_volume: float = Field(default=0.12, ge=0, le=1)
    music_offset: float = Field(default=0, ge=0, le=MAX_FILM_SECONDS)
    subtitles: bool = True
    subtitle_style: Literal["classic", "cinematic"] = "classic"
    timeline_narration: bool = False
    captions: list[Caption] = Field(default_factory=list, max_length=2000)
    captions_audio_id: str | None = None
    publishing: PublishingSettings = Field(default_factory=PublishingSettings)

    @model_validator(mode="after")
    def unique_clip_ids(self):
        if len({clip.id for clip in self.clips}) != len(self.clips):
            raise ValueError("Every sequence clip must have a unique ID.")
        if self.timeline_narration and (self.timing_mode != "scenes" or not self.narration_asset_id):
            raise ValueError("Scene narration requires scene timing and a narration source.")
        return self


class ProjectCreate(StrictModel):
    name: str = Field(min_length=1, max_length=100)


class ProjectUpdate(ProjectCreate):
    version: int = Field(ge=1)
    topic: str = Field(default="", max_length=2000)
    script: str = Field(default="", max_length=12000)
    language: str = Field(default="pl", pattern=r"^[a-z]{2,3}$")
    settings: EditSettings = Field(default_factory=EditSettings)


class JobRequest(StrictModel):
    kind: Literal["script", "narration", "transcription", "render", "publish", "build_story", "prompt_edit", "prompt_plan", "ambient"]
    prompt: str = Field(default="", max_length=2000)
    prompt_provider: Literal["local", "openai"] = "local"
    plan_job_id: str | None = Field(default=None, max_length=80)
    voice_provider: Literal["local", "elevenlabs"] = "local"
    include_music: bool = True
    asset_id: str | None = None
    export_job_id: str | None = None
    voice_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{1,100}$")
    title: str = Field(default="", max_length=100)
    description: str = Field(default="", max_length=5000)
    privacy: Literal["private", "unlisted", "public"] = "private"
    thumbnail_asset_id: str | None = None
    made_for_kids: bool = False
    synthetic_media: bool = False
    request_id: str = Field(min_length=8, max_length=100, pattern=r"^[A-Za-z0-9_-]+$")


class GeneratedScript(StrictModel):
    title: str = Field(min_length=1, max_length=100)
    narration: str = Field(min_length=1, max_length=12000)
