import copy
import wave

import pytest
from PIL import Image

from app.commons import candidates, image_query, safe_image_url, plain
from app.config import Settings
from app.prompt_edits import apply_prompt
from app.render import render_video
from app.schemas import EditSettings
from app.story import paragraphs
from app.story_audio import assemble_narration


def narration_project():
    return EditSettings(timing_mode="scenes", timeline_narration=True, narration_asset_id="voice", aspect_ratio="16:9",
        clips=[{"id": f"s{i}", "asset_id": str(i), "duration": 2, "narration_start": i * 2,
                "local_captions": [{"start": 0, "end": 2, "text": f"Scena {i + 1}"}]} for i in range(2)]).model_dump()


def test_prompt_moves_and_splits_speech_and_captions_atomically():
    edit = narration_project()
    assets = [{"id": str(i), "kind": "image", "name": f"image-{i}.jpg"} for i in range(2)]
    moved = apply_prompt(edit, "Przenieś scenę 2 przed 1; Przybliż scenę 1; Muzyka 8%; Napisy filmowe", assets)["settings"]
    assert moved["clips"][0]["narration_start"] == 2
    assert moved["clips"][0]["local_captions"][0]["text"] == "Scena 2"
    assert moved["clips"][0]["effect"] == "zoom_in"
    assert moved["music_volume"] == .08 and moved["subtitle_style"] == "cinematic"
    split = apply_prompt(moved, "Podziel scenę 1 po 1 s", assets)["settings"]
    assert [c["narration_start"] for c in split["clips"]] == [2, 3, 0]
    assert sum(c["duration"] for c in split["clips"]) == 4
    assert split["clips"][1]["local_captions"] == [{"start": 0, "end": 1, "text": "Scena 2"}]
    assert len({c["id"] for c in split["clips"]}) == 3
    assert edit == narration_project()
    with pytest.raises(ValueError, match="Unsupported"):
        apply_prompt(edit, "Muzyka 5%; usuń wszystko", assets)
    assert edit == narration_project()
    with pytest.raises(ValueError, match="does not exist"):
        apply_prompt(edit, "Przybliż scenę 200", assets)


def test_manual_replacement_and_bounds():
    assets = [{"id": "0", "kind": "image", "name": "własne.jpg"}]
    result = apply_prompt(narration_project(), "Zamień zdjęcie 2 na własne.jpg", assets)["settings"]
    assert result["clips"][1]["asset_id"] == "0" and result["clips"][1]["source_mode"] == "manual"
    for prompt in ("Muzyka 101%", "Podziel scenę 1 po 0.1 s", "Podziel scenę 1 po 3 s"):
        with pytest.raises(ValueError):
            apply_prompt(narration_project(), prompt, assets)


def test_pcm_assembly_reorders_exact_ranges_and_inserts_silence(tmp_path):
    source, target = tmp_path / "source.wav", tmp_path / "output.wav"
    with wave.open(str(source), "wb") as writer:
        writer.setparams((1, 2, 30, 0, "NONE", "not compressed"))
        writer.writeframes(b"\x01\x00" * 30 + b"\x02\x00" * 30)
    assemble_narration(source, [{"duration": 1, "narration_start": 1}, {"duration": 1}, {"duration": 1, "narration_start": 0}], target)
    with wave.open(str(target), "rb") as reader:
        assert reader.readframes(90) == b"\x02\x00" * 30 + b"\0\0" * 30 + b"\x01\x00" * 30
    with pytest.raises(ValueError, match="beyond"):
        assemble_narration(source, [{"duration": 2, "narration_start": 1}], target)


def test_essay_and_download_boundaries():
    assert plain(True) == "True"
    assert plain("<b>Autor &amp; autor</b>") == "Autor & autor"
    assert paragraphs("Pierwsza scena.\n\nDruga scena.") == ["Pierwsza scena.", "Druga scena."]
    assert "Courtyard" in image_query("Mikołaj Kopernik", "Studiował w Krakowie.")
    assert safe_image_url("https://upload.wikimedia.org/wikipedia/commons/a/photo.jpg")
    for url in ("http://upload.wikimedia.org/a", "https://evil.example/a", "https://upload.wikimedia.org.evil.example/a", "https://upload.wikimedia.org:8443/a", "https://user@upload.wikimedia.org/a"):
        assert not safe_image_url(url)
    with pytest.raises(ValueError):
        paragraphs(" ")


def test_story_preserves_manual_photo_and_uses_measured_speech(tmp_path, monkeypatch):
    from app import story
    from app.database import Database
    from app.worker import maybe_apply
    settings = Settings(tmp_path)
    settings.prepare()
    database = Database(settings.database)
    project = database.create_project("Manual photograph")
    photo = story.asset_path(settings, project["id"], ".png")
    Image.new("RGB", (320, 180), "navy").save(photo)
    asset = story.save_asset(database, settings, project["id"], photo, "manual.png")
    command = {key: project[key] for key in ("name", "version", "topic", "script", "language", "settings")}
    command["script"] = "Krótki polski esej."
    command["settings"]["clips"] = [{"id": "stable", "asset_id": asset["id"], "duration": 9}]
    project = database.update_project(project["id"], command)
    audio = tmp_path / "generated.wav"
    with wave.open(str(audio), "wb") as writer:
        writer.setparams((1, 2, 22050, 0, "NONE", "not compressed"))
        writer.writeframes(b"\x01\x00" * 44100)
    monkeypatch.setattr(story, "local_voice", lambda *_: object())
    monkeypatch.setattr(story, "speak_scene", lambda *_: (audio, [{"start": 0, "end": 2, "text": command["script"]}]))
    monkeypatch.setattr(story.ImageSelector, "select", lambda *_: pytest.fail("Manual photo was replaced online"))
    result = story.build_story(database, settings, project, {"include_music": False}, lambda *_: None, lambda: False)
    clip = result["settings"]["clips"][0]
    assert (clip["id"], clip["asset_id"], clip["duration"], clip["narration_start"]) == ("stable", asset["id"], 2, 0)
    assert result["settings"]["timeline_narration"] and clip["source_mode"] == "manual"
    # A user edit during generation must survive; generated media remains available.
    changed = {key: project[key] for key in ("name", "version", "topic", "script", "language", "settings")}
    changed["name"] = "Newer draft"
    database.update_project(project["id"], changed)
    assert not maybe_apply(database, project, edit=result["settings"])
    assert database.project(project["id"])["name"] == "Newer draft"
    assert database.asset(result["settings"]["narration_asset_id"])


def test_exact_frame_durations_do_not_gain_a_frame_from_float_roundoff():
    from app.render import plan_scenes
    for frames in (61, 123, 245, 491, 982, 1964):
        plan = plan_scenes([{"id": "a", "asset_id": "a", "duration": frames / 30}], {"a": {"kind": "image"}})
        assert plan[0]["frames"] == frames


@pytest.mark.media
def test_narrated_render_reuses_visuals_for_style_and_audio_for_photo_edit(tmp_path):
    settings = Settings(tmp_path)
    settings.prepare()
    assets = []
    for index, colour in enumerate(("navy", "gold")):
        path = tmp_path / f"{index}.png"
        Image.new("RGB", (320, 180), colour).save(path)
        assets.append({"id": str(index), "name": path.name, "path": path.name, "kind": "image", "metadata": {}})
    path = tmp_path / "voice.wav"
    with wave.open(str(path), "wb") as output:
        output.setparams((1, 2, 22050, 0, "NONE", "not compressed"))
        output.writeframes(b"\x01\x00" * 88200)
    assets.append({"id": "voice", "name": "voice", "path": path.name, "kind": "audio", "metadata": {"has_audio": True, "segmented_narration": True, "audio_duration": 4}})
    payload = {"project": {"id": "story", "version": 1, "settings": narration_project()}, "assets": assets}
    def render(name):
        return render_video(settings, copy.deepcopy(payload), name, lambda *_: None, lambda: False)
    cold = render("story-cold")
    assert cold["cache"]["visual_rendered"] == 2
    payload["project"]["settings"]["subtitle_style"] = "cinematic"
    style = render("story-style")
    assert style["cache"]["visual_reused"] == 2 and style["cache"]["audio_reused"] == 1
    assert style["cache"]["captions_rendered"] == 2
    payload["project"]["settings"]["clips"][0]["effect"] = "zoom_in"
    photo = render("story-photo")
    assert photo["cache"]["visual_reused"] == 1 and photo["cache"]["visual_rendered"] == 1
    assert photo["cache"]["captions_reused"] == 1 and photo["cache"]["audio_reused"] == 1
    payload["project"]["settings"]["clips"].reverse()
    moved = render("story-moved")
    assert moved["cache"]["visual_reused"] == 2 and moved["cache"]["captions_reused"] == 2
    assert moved["cache"]["audio_rendered"] == 1
