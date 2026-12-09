import copy
from types import SimpleNamespace

import pytest

from app.prompt_plans import ProposedCommands, prepare_plan
from app.schemas import EditSettings


@pytest.fixture
def project():
    return {"version": 3, "settings": EditSettings(timing_mode="scenes", clips=[
        {"id": "first", "asset_id": "photo", "duration": 5},
        {"id": "second", "asset_id": "photo", "duration": 9}]).model_dump()}


ASSETS = [{"id": "photo", "kind": "image", "name": "portret.jpg"}]


def test_polish_sentence_creates_reviewable_plan_without_mutation(project):
    before = copy.deepcopy(project)
    plan = prepare_plan(project, ASSETS, "Proszę przybliżyć drugą scenę, ustawić muzykę na 8% i włączyć napisy filmowe.")
    assert plan["commands"] == ["przybliz scene 2", "muzyka 8%", "napisy filmowe"]
    assert plan["project_version"] == 3 and plan["scene_count_after"] == 2
    assert project == before


def test_split_and_search_preflight_without_network_or_generated_assets(project):
    plan = prepare_plan(project, ASSETS, "Podziel scenę 2 po 3 s; Znajdź zdjęcie 3: Frombork; Przybliż scenę 3")
    assert plan["scene_count_before"] == 2 and plan["scene_count_after"] == 3
    assert "Photos will be searched" in plan["warning"]
    assert len(ASSETS) == 1 and len(project["settings"]["clips"]) == 2


def test_literal_photo_names_are_not_split_into_commands(project):
    assets = [{"id": "photo", "kind": "image", "name": "Bach and music.jpg"}]
    plan = prepare_plan(project, assets, "Replace image 1 with Bach and music.jpg")
    assert plan["commands"] == ["Replace image 1 with Bach and music.jpg"]


@pytest.mark.parametrize("prompt", ["Muzyka 5%; usuń wszystko", "Przybliż scenę 200", "Podziel scenę 1 po 8 s", "Zamień zdjęcie 1 na foreign-id", ""])
def test_invalid_or_partial_plan_never_changes_project(project, prompt):
    before = copy.deepcopy(project)
    with pytest.raises(ValueError):
        prepare_plan(project, ASSETS, prompt)
    assert project == before


def test_openai_contract_and_invalid_model_commands_are_validated(project, monkeypatch):
    import openai
    captured, closed = {}, []
    def parse(**kwargs):
        captured.update(kwargs)
        return SimpleNamespace(status="completed", output_parsed=ProposedCommands(commands=["music 5%"], clarification=""))
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("OPENAI_EDIT_MODEL", "test-model")
    monkeypatch.setattr(openai, "OpenAI", lambda **_: SimpleNamespace(responses=SimpleNamespace(parse=parse), close=lambda: closed.append(True)))
    result = prepare_plan(project, ASSETS, "Make the music quieter", "openai")
    assert result["commands"] == ["music 5%"] and closed
    assert captured["model"] == "test-model" and captured["store"] is False
    assert "test-key" not in str(captured)
    monkeypatch.setattr("app.prompt_plans.interpret_with_openai", lambda *_: ["music 5%; remove everything"])
    with pytest.raises(ValueError):
        prepare_plan(project, ASSETS, "anything", "openai")
    monkeypatch.setattr("app.prompt_plans.interpret_with_openai", lambda *_: ["replace image 1 with foreign-id"])
    with pytest.raises(ValueError):
        prepare_plan(project, ASSETS, "anything", "openai")


def test_openai_unconfigured_never_silently_calls_or_switches_provider(project, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(ValueError, match="Configure OPENAI_API_KEY"):
        prepare_plan(project, ASSETS, "Change the music", "openai")
