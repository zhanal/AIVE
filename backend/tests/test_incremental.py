import copy
import os
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from PIL import Image

from app.config import Settings, binary, storage_path
from app.media import CREATE_FLAGS, CancelledError, probe, sha256
from app.render import plan_scenes, render_video, scene_captions
from app.render_cache import RenderCache
from app.schemas import EditSettings


def test_200_independent_scenes_make_30_minutes_without_stretching_neighbours():
    clips = [{"id": str(index), "asset_id": "photo", "start": 0, "duration": 9} for index in range(200)]
    assets = {"photo": {"kind": "image"}}
    plan = plan_scenes(clips, assets)
    assert sum(item["frames"] for item in plan) == 1800 * 30
    clips[124]["duration"] = 8
    edited = plan_scenes(clips, assets)
    assert [index for index in range(200) if edited[index] != plan[index]] == [124]
    clips[124]["duration"] = 10
    with pytest.raises(ValueError, match="30 minutes"):
        plan_scenes(clips, assets)


def test_captions_crossing_a_scene_boundary_are_clipped_and_local():
    cues = [{"start": 2, "end": 4, "text": "Across the cut"}]
    assert scene_captions(cues, 0, 3) == [{"start": 2, "end": 3, "text": "Across the cut"}]
    assert scene_captions(cues, 3, 3) == [{"start": 0, "end": 1, "text": "Across the cut"}]
    assert scene_captions(cues, 4, 2) == []


def test_cancelled_cache_build_never_becomes_a_hit(tmp_path):
    cache = RenderCache(Settings(tmp_path), lambda: False)
    def interrupted(target):
        target.write_bytes(b"incomplete")
        raise CancelledError("test")
    with pytest.raises(CancelledError):
        cache.artifact("visual", {"source": "example"}, interrupted, frames=30, dimensions=(1080, 1920))
    assert not list(cache.root.glob("*.mp4"))
    assert not list(cache.root.glob("*.json"))


@pytest.mark.media
def test_four_slide_incremental_render_and_layer_invalidation(tmp_path, monkeypatch):
    settings = Settings(tmp_path)
    settings.prepare()
    assets = []
    for index, colour in enumerate(("red", "navy", "green", "gold")):
        path = tmp_path / f"slide-{index}.png"
        Image.new("RGB", (320, 180), colour).save(path)
        assets.append({"id": str(index), "kind": "image", "name": path.name, "path": path.name, "metadata": {}})
    audio = tmp_path / "voice.wav"
    subprocess.run([binary("ffmpeg"), "-v", "error", "-y", "-f", "lavfi", "-i",
                    "sine=frequency=440:sample_rate=48000:duration=4", str(audio)],
                   check=True, timeout=30, creationflags=CREATE_FLAGS)
    assets.append({"id": "voice", "kind": "audio", "name": audio.name, "path": audio.name,
                   "metadata": {"has_audio": True, "audio_duration": 4}})
    edit = EditSettings(timing_mode="scenes", aspect_ratio="16:9", subtitles=False,
                        narration_asset_id="voice", music_asset_id="voice",
                        clips=[{"id": f"scene-{i}", "asset_id": str(i), "duration": 1} for i in range(4)])
    payload = {"project": {"id": "demo", "version": 1, "settings": edit.model_dump()}, "assets": assets}
    def render(name):
        return render_video(settings, copy.deepcopy(payload), name, lambda *_: None, lambda: False)
    cold = render("cold")
    assert cold["cache"]["visual_rendered"] == 4
    assert cold["cache"]["audio_rendered"] == 1
    with monkeypatch.context() as patch:
        patch.setattr("app.render.run_ffmpeg", lambda *_args, **_kwargs: pytest.fail("Unchanged export invoked FFmpeg"))
        patch.setattr("app.render_cache.probe", lambda *_args: pytest.fail("Verified bytes were unnecessarily probed"))
        warm = render("warm")
    assert warm["export_reused"] and warm["path"] == cold["path"]
    assert warm["cache_validation"]["probes"] == 0
    assert warm["cache"]["visual_rendered"] == 0
    assert warm["cache"]["visual_reused"] == 4 and warm["cache"]["audio_reused"] == 1
    payload["project"]["settings"]["clips"][2]["effect"] = "zoom_in"
    changed = render("one-change")
    assert changed["cache"]["visual_rendered"] == 1 and changed["cache"]["visual_reused"] == 3
    assert changed["cache"]["audio_reused"] == 1
    assert not changed["export_reused"]
    assert not list((tmp_path / "work").glob("*/visual.mp4"))
    assert [i for i in range(4) if cold["scenes"][i]["visual_key"] != changed["scenes"][i]["visual_key"]] == [2]
    payload["project"]["settings"]["music_offset"] = 1
    sound = render("music-change")
    assert sound["cache"]["visual_reused"] == 4 and sound["cache"]["audio_rendered"] == 1
    payload["project"]["settings"].update(subtitles=True, captions_audio_id="voice",
                                         captions=[{"start": 1.1, "end": 1.8, "text": "Only scene two"}])
    captioned = render("captions")
    assert captioned["cache"]["visual_reused"] == 4 and captioned["cache"]["captions_rendered"] == 1
    assert captioned["cache"]["audio_reused"] == 1
    payload["project"]["settings"]["captions"][0]["text"] = "Corrected caption"
    correction = render("caption-correction")
    assert correction["cache"]["visual_reused"] == 4 and correction["cache"]["captions_rendered"] == 1
    assert correction["cache"]["audio_reused"] == 1
    payload["project"]["settings"]["clips"].reverse()
    reordered = render("reordered")
    assert reordered["cache"]["visual_reused"] == 4
    assert reordered["video_stream_copy"] is True
    # A same-path source replacement must invalidate its content hash.
    Image.new("RGB", (320, 180), "purple").save(tmp_path / "slide-0.png")
    replaced = render("source-replaced")
    assert replaced["cache"]["visual_rendered"] == 1
    # A corrupt cache cannot silently become a successful export.
    bad_key = replaced["scenes"][0]["visual_key"]
    bad_path = settings.data_dir / "cache/render" / f"{bad_key}.mp4"
    before = bad_path.stat()
    data = bytearray(bad_path.read_bytes())
    data[-1] ^= 1
    bad_path.write_bytes(data)
    os.utime(bad_path, ns=(before.st_atime_ns, before.st_mtime_ns))
    repaired = render("repaired")
    assert repaired["cache"]["visual_rendered"] == 1
    # A deleted final export must be assembled again, with no visual encoding.
    storage_path(settings, repaired["path"]).unlink()
    restored = render("missing-export")
    assert not restored["export_reused"] and restored["cache"]["visual_rendered"] == 0
    final = storage_path(settings, restored["path"])
    broken = bytearray(final.read_bytes())
    broken[-1] ^= 1
    final.write_bytes(broken)
    restored_again = render("corrupt-export")
    assert not restored_again["export_reused"]
    assert restored_again["cache"]["visual_rendered"] == 0
    for item in (cold, warm, changed, sound, correction, reordered, restored_again):
        info = probe(storage_path(settings, item["path"]))
        video = next(stream for stream in info["streams"] if stream["codec_type"] == "video")
        assert int(video["nb_frames"]) == 120
        assert float(video["duration"]) == pytest.approx(4, abs=1/30)
    # Compare compressed picture data. Concatenation can insert codec headers;
    # strip non-picture NAL units rather than mistaking those for re-encoding.
    def packet_hashes(path):
        output = subprocess.run([binary("ffmpeg"), "-v", "error", "-i", str(path), "-map", "0:v:0",
                                 "-c", "copy", "-bsf:v", "filter_units=pass_types=1-5", "-f", "framehash", "-"], capture_output=True,
                                check=True, timeout=30, creationflags=CREATE_FLAGS).stdout.decode()
        return [line.split(",")[-1].strip() for line in output.splitlines() if not line.startswith("#")]
    expected = []
    for scene in cold["scenes"]:
        expected.extend(packet_hashes(settings.data_dir / "cache/render" / f"{scene['output_key']}.mp4"))
    assert packet_hashes(storage_path(settings, cold["path"])) == expected


def test_parallel_cache_deduplicates_and_revalidates_legacy_receipts(tmp_path, monkeypatch):
    import json
    cache = RenderCache(Settings(tmp_path), lambda: False)
    builds, probes = [], []
    def build(target):
        builds.append(target)
        time.sleep(.05)
        target.write_bytes(b"validated test artifact")
    monkeypatch.setattr(RenderCache, "validate", staticmethod(lambda *args: probes.append(args)))
    def request(_):
        return cache.artifact("visual", {"source": "same"}, build, frames=30, dimensions=(1920, 1080))
    with ThreadPoolExecutor(max_workers=2) as pool:
        outputs = list(pool.map(request, range(2)))
    assert len(builds) == len(probes) == 1
    assert sorted(hit for _, _, hit in outputs) == [False, True]
    receipt = outputs[0][0].with_suffix(".json")
    old = json.loads(receipt.read_text())
    del old["validated"]
    receipt.write_text(json.dumps(old))
    cache = RenderCache(Settings(tmp_path), lambda: False)
    assert request(0)[2]
    assert len(probes) == 2 and len(builds) == 1
    assert "validated" in json.loads(receipt.read_text())


def test_parallel_scene_failure_cancels_other_work(tmp_path, monkeypatch):
    settings = Settings(tmp_path)
    settings.prepare()
    assets = []
    for i, colour in enumerate(("red", "blue")):
        Image.new("RGB", (32, 32), colour).save(tmp_path / f"{i}.png")
        assets.append({"id": str(i), "kind": "image", "path": f"{i}.png", "metadata": {}})
    edit = EditSettings(timing_mode="scenes", subtitles=False,
                        clips=[{"asset_id": str(i), "duration": 1} for i in range(2)])
    barrier = threading.Barrier(2)
    reaped = threading.Event()
    def run(_arguments, _work, log_name, *, cancelled, **_kwargs):
        barrier.wait(timeout=5)
        if log_name == "clip-0.log":
            raise ValueError("injected scene failure")
        deadline = time.monotonic() + 5
        while not cancelled() and time.monotonic() < deadline:
            time.sleep(.01)
        assert cancelled()
        reaped.set()
        raise CancelledError("sibling stopped")
    monkeypatch.setattr("app.render.run_ffmpeg", run)
    with pytest.raises(ValueError, match="injected scene failure"):
        render_video(settings, {"project": {"id": "test", "version": 1, "settings": edit.model_dump()},
                                "assets": assets}, "failure", lambda *_: None, lambda: False)
    assert reaped.is_set()
    assert not list(tmp_path.glob("cache/render/*.partial.mp4"))
    assert not list(tmp_path.glob("projects/test/exports/*.mp4"))
