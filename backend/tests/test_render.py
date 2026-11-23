import subprocess
from pathlib import Path

import pytest
from PIL import Image

from app.config import Settings, binary, storage_path
from app.media import CREATE_FLAGS, CancelledError, inspect_media, probe, run_ffmpeg, sha256
from app.render import plan_clips, render_video, write_subtitles
from app.schemas import EditSettings


def test_path_cannot_escape_storage(tmp_path):
    settings = Settings(tmp_path)
    with pytest.raises(ValueError):
        storage_path(settings, "../private.txt")


def test_sync_rejects_insufficient_video_and_can_extend_photos():
    assets = {
        "video": {"kind": "video", "name": "short.mp4", "metadata": {"duration": 3}},
        "photo": {"kind": "image"},
    }
    clips = [{"asset_id": "video", "start": 0, "duration": 3}]
    with pytest.raises(ValueError, match="usable video"):
        plan_clips(clips, assets, 10)
    clips.append({"asset_id": "photo", "start": 0, "duration": 2})
    plan = plan_clips(clips, assets, 10)
    assert sum(clip["frames"] for clip in plan) == 300
    assert plan[0]["duration"] == 3
    assert plan[1]["duration"] == 7


def test_subtitle_clamping_and_polish_text(tmp_path):
    destination = tmp_path / "subtitles.srt"
    count = write_subtitles([
        {"start": 0.1, "end": 1.5, "text": "Zażółć gęślą jaźń"},
        {"start": 1.6, "end": 8, "text": "<b>Koniec</b> {test}"},
        {"start": 7, "end": 9, "text": "Outside the video"},
    ], destination, 2)
    content = destination.read_text(encoding="utf-8")
    assert count == 2
    assert "Zażółć" in content
    assert "00:00:02,000" in content
    assert "<" not in content and "{" not in content
    assert "Outside" not in content


@pytest.fixture
def real_media(tmp_path):
    settings = Settings(tmp_path)
    settings.prepare()
    image = tmp_path / "photo.png"
    Image.new("RGB", (360, 240), "navy").save(image)
    video = tmp_path / "clip.mp4"
    audio = tmp_path / "narration.wav"
    for path, arguments in (
        (video, ["-f", "lavfi", "-i", "testsrc2=size=320x240:rate=30", "-t", "2", "-c:v", "libx264", "-pix_fmt", "yuv420p"]),
        (audio, ["-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000", "-t", "2.4"]),
    ):
        subprocess.run([binary("ffmpeg"), "-hide_banner", "-loglevel", "error", "-nostdin", "-y", *arguments, str(path)],
                       check=True, timeout=30, creationflags=CREATE_FLAGS)
    assets = []
    for index, path in enumerate((video, image, audio)):
        kind, metadata = inspect_media(path, settings)
        assets.append({"id": str(index), "name": path.name, "kind": kind, "path": path.name,
                       "metadata": metadata, "sha256": sha256(path)})
    return settings, assets


@pytest.mark.media
@pytest.mark.parametrize("aspect,dimensions", [("9:16", (1080, 1920)), ("16:9", (1920, 1080))])
def test_real_render_both_formats_with_images_audio_and_subtitles(real_media, aspect, dimensions):
    settings, assets = real_media
    edit = EditSettings(
        aspect_ratio=aspect,
        clips=[{"asset_id": "0", "duration": 1}, {"asset_id": "1", "duration": 1}],
        narration_asset_id="2", music_asset_id="2", music_volume=0.05,
        captions_audio_id="2", captions=[{"start": 0, "end": 2.4, "text": "Zażółć gęślą jaźń"}],
    )
    phases = []
    result = render_video(settings, {"project": {"id": "test-project", "version": 1, "settings": edit.model_dump()},
                                    "assets": assets}, "render-test", lambda _, phase: phases.append(phase), lambda: False)
    output = storage_path(settings, result["path"])
    info = probe(output)
    video = next(stream for stream in info["streams"] if stream["codec_type"] == "video")
    audio = next(stream for stream in info["streams"] if stream["codec_type"] == "audio")
    assert (video["width"], video["height"]) == dimensions
    assert video["codec_name"] == "h264" and audio["codec_name"] == "aac"
    assert abs(result["duration"] - 2.4) < 0.15
    assert result["caption_count"] == 1 and output.stat().st_size > 1000
    assert "Mixing audio and subtitles" in phases


@pytest.mark.media
def test_ffmpeg_cancellation_reaps_process(tmp_path):
    with pytest.raises(CancelledError):
        run_ffmpeg(["-re", "-f", "lavfi", "-i", "anullsrc", "-f", "null", "-"],
                   tmp_path, "cancel.log", cancelled=lambda: True, timeout=10)


@pytest.fixture
def unequal_streams(tmp_path):
    settings = Settings(tmp_path)
    settings.prepare()
    source = tmp_path / "short-picture-long-audio.mp4"
    subprocess.run([binary("ffmpeg"), "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                    "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=30:duration=1",
                    "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=3.01",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(source)],
                   check=True, timeout=30, creationflags=CREATE_FLAGS)
    kind, metadata = inspect_media(source, settings)
    asset = {"id": "source", "name": source.name, "kind": kind, "path": source.name, "metadata": metadata}
    return settings, asset


@pytest.mark.media
def test_import_keeps_picture_and_audio_durations_separate(unequal_streams):
    _, asset = unequal_streams
    assert asset["metadata"]["duration"] == pytest.approx(1, abs=.04)
    assert asset["metadata"]["audio_duration"] == pytest.approx(3.01, abs=.04)


@pytest.mark.media
def test_stale_container_duration_cannot_hide_missing_video_frames(unequal_streams):
    settings, asset = unequal_streams
    # Old imports or inaccurate container metadata can overstate picture length.
    asset["metadata"]["duration"] = 3.01
    edit = EditSettings(clips=[{"asset_id": "source", "duration": 3.01}], target_duration=3.01, subtitles=False)
    payload = {"project": {"id": "test", "version": 1, "settings": edit.model_dump()}, "assets": [asset]}
    with pytest.raises(ValueError, match="decodable video"):
        render_video(settings, payload, "short-picture", lambda *_: None, lambda: False)
    assert not (settings.data_dir / "projects/test/exports/short-picture.mp4").exists()


@pytest.mark.media
def test_video_narration_uses_audio_length_and_visuals_cover_it(unequal_streams):
    settings, source = unequal_streams
    Image.new("RGB", (320, 240), "navy").save(settings.data_dir / "photo.png")
    photo = {"id": "photo", "name": "photo.png", "kind": "image", "path": "photo.png", "metadata": {}}
    edit = EditSettings(clips=[{"asset_id": "source", "duration": 1}, {"asset_id": "photo", "duration": 1}],
                        narration_asset_id="source", subtitles=False)
    result = render_video(settings, {"project": {"id": "test", "version": 1, "settings": edit.model_dump()},
                                    "assets": [source, photo]}, "full-narration", lambda *_: None, lambda: False)
    streams = probe(storage_path(settings, result["path"]))["streams"]
    video = next(stream for stream in streams if stream["codec_type"] == "video")
    audio = next(stream for stream in streams if stream["codec_type"] == "audio")
    assert float(audio["duration"]) == pytest.approx(3.01, abs=.04)
    assert float(video["duration"]) >= 3.01
    assert abs(float(video["duration"]) - float(audio["duration"])) < 1 / 30


def test_caption_errors_are_reported_before_encoding(real_media, monkeypatch):
    settings, assets = real_media
    edit = EditSettings(clips=[{"asset_id": "1", "duration": 3}], narration_asset_id="2")
    monkeypatch.setattr("app.render.run_ffmpeg", lambda *_args, **_kwargs: pytest.fail("Encoding started before caption validation"))
    with pytest.raises(ValueError, match="no subtitle timings"):
        render_video(settings, {"project": {"id": "test", "version": 1, "settings": edit.model_dump()},
                                "assets": assets}, "caption-preflight", lambda *_: None, lambda: False)
