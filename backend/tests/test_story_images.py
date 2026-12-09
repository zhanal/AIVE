"""Photo exhaustion must not break long stories or repeat network work per scene."""

from collections import Counter
import wave

import pytest
from PIL import Image

from app import story
from app.config import Settings, storage_path
from app.database import Database
from app.media import CancelledError


@pytest.fixture
def photo_project(tmp_path):
    settings = Settings(tmp_path)
    settings.prepare()
    database = Database(settings.database)
    return settings, database, database.create_project("Photo selection regression")


def matches(count):
    return [{"page_id": index, "title": f"Match {index}.png", "mime": "image/png"}
            for index in range(1, count + 1)]


def mock_commons(monkeypatch, choices, broken=()):
    calls = {"search": [], "download": []}

    def search(query):
        calls["search"].append(query)
        return choices

    def download(candidate, path, cancelled):
        calls["download"].append(candidate["page_id"])
        if candidate["page_id"] in broken:
            path.write_bytes(b"incomplete download")
            raise ValueError("Image unavailable")
        Image.new("RGB", (640, 480), "navy").save(path)

    monkeypatch.setattr(story.commons, "candidates", search)
    monkeypatch.setattr(story.commons, "download_image", download)
    return calls


def test_200_selections_share_one_search_and_balance_limited_matches(photo_project, monkeypatch):
    settings, database, project = photo_project
    calls = mock_commons(monkeypatch, matches(6))
    picker = story.ImageSelector(database, settings, project["id"], lambda: False)
    selected = [picker.select("Nicolaus Copernicus portrait") for _ in range(200)]
    counts = Counter(asset["metadata"]["commons"]["page_id"] for asset in selected)
    assert set(counts) == set(range(1, 7))
    assert max(counts.values()) - min(counts.values()) == 1
    assert calls == {"search": ["Nicolaus Copernicus portrait"], "download": list(range(1, 7))}
    assert len(database.assets(project["id"])) == 6
    assert picker.report()["image_selection"] == {
        "queries": 1, "downloaded": 6, "cache_hits": 194, "repeated_scenes": 194}
    assert "194 scene(s)" in picker.report()["warning"]


def test_overlapping_queries_share_assets_and_rebuild_reuses_downloads(photo_project, monkeypatch):
    settings, database, project = photo_project
    calls = mock_commons(monkeypatch, matches(2))
    picker = story.ImageSelector(database, settings, project["id"], lambda: False)
    first, second = picker.select("portrait"), picker.select("astronomer")
    assert first["id"] != second["id"]
    assert picker.select("portrait")["id"] == first["id"]
    # A new job refreshes search results but keeps valid project media.
    rebuilt = story.ImageSelector(database, settings, project["id"], lambda: False)
    rebuilt.reserve(first)
    assert rebuilt.select("portrait")["id"] == second["id"]
    assert calls["search"] == ["portrait", "astronomer", "portrait"]
    assert calls["download"] == [1, 2]
    assert "warning" not in rebuilt.report()


def test_failed_matches_are_tried_once_and_sixth_match_is_usable(photo_project, monkeypatch):
    settings, database, project = photo_project
    calls = mock_commons(monkeypatch, matches(6), broken=range(1, 6))
    picker = story.ImageSelector(database, settings, project["id"], lambda: False)
    selected = [picker.select("portrait") for _ in range(8)]
    assert len({asset["id"] for asset in selected}) == 1
    assert calls["download"] == list(range(1, 7))
    assert len(list((settings.data_dir / "projects" / project["id"] / "assets").iterdir())) == 1


def test_no_usable_matches_is_actionable_and_bounded(photo_project, monkeypatch):
    settings, database, project = photo_project
    calls = mock_commons(monkeypatch, matches(20), broken=range(1, 21))
    picker = story.ImageSelector(database, settings, project["id"], lambda: False)
    for _ in range(2):
        with pytest.raises(ValueError, match="Upload a photo or refine"):
            picker.select("unavailable")
    assert len(calls["search"]) == 1 and len(calls["download"]) == 16
    assert not database.assets(project["id"])
    assert not list((settings.data_dir / "projects" / project["id"] / "assets").iterdir())


def test_cancelled_download_cleans_partial_file_and_never_tries_next(photo_project, monkeypatch):
    settings, database, project = photo_project
    mock_commons(monkeypatch, matches(2))
    attempted = []

    def cancelled_download(candidate, path, cancelled):
        attempted.append(path)
        path.write_bytes(b"partial")
        raise CancelledError("Cancelled")

    monkeypatch.setattr(story.commons, "download_image", cancelled_download)
    picker = story.ImageSelector(database, settings, project["id"], lambda: False)
    with pytest.raises(CancelledError):
        picker.select("portrait")
    assert len(attempted) == 1 and not attempted[0].exists()
    assert not database.assets(project["id"])


def test_missing_cached_file_is_downloaded_again(photo_project, monkeypatch):
    settings, database, project = photo_project
    calls = mock_commons(monkeypatch, matches(1))
    picker = story.ImageSelector(database, settings, project["id"], lambda: False)
    first = picker.select("portrait")
    storage_path(settings, first["path"]).unlink()
    second = picker.select("portrait")
    assert first["id"] != second["id"]
    assert storage_path(settings, second["path"]).is_file()
    assert calls["download"] == [1, 1]


def test_story_finishes_with_reused_photos_and_reports_it(photo_project, monkeypatch):
    settings, database, project = photo_project
    calls = mock_commons(monkeypatch, matches(3))
    project["topic"] = "Mikołaj Kopernik"
    project["script"] = "\n\n".join(f"Scena numer {index}." for index in range(8))
    audio = settings.data_dir / "mock-speech.wav"
    with wave.open(str(audio), "wb") as writer:
        writer.setparams((1, 2, 22050, 0, "NONE", "not compressed"))
        writer.writeframes(b"\x01\x00" * 44100)
    monkeypatch.setattr(story, "local_voice", lambda *_: object())
    monkeypatch.setattr(story, "speak_scene", lambda voice, text, *_: (
        audio, [{"start": 0, "end": 2, "text": text}]))
    result = story.build_story(database, settings, project, {"include_music": False}, lambda *_: None, lambda: False)
    clips = result["settings"]["clips"]
    assert result["scene_count"] == 8 and result["duration"] == 16
    assert [clip["narration_start"] for clip in clips] == list(range(0, 16, 2))
    assert len({clip["asset_id"] for clip in clips}) == 3
    assert all(clip["source_mode"] == "automatic" for clip in clips)
    assert result["image_selection"]["repeated_scenes"] == 5
    assert "5 scene(s)" in result["warning"]
    assert calls["search"] == ["Nicolaus Copernicus portrait"]
    narration = database.asset(result["settings"]["narration_asset_id"])
    with wave.open(str(storage_path(settings, narration["path"])), "rb") as reader:
        assert reader.getnframes() == 16 * 22050
