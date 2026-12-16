import pytest
from fastapi.testclient import TestClient

from app.config import Settings, settings_from_env
from app.main import create_app


@pytest.mark.parametrize("origin", ["http://editor.example.com", "https://editor.example.com/path", "https://user:pass@example.com", "https://example.com?token=1", "https://example.com:bad", "//example.com"])
def test_invalid_public_origins_rejected(tmp_path, origin):
    with pytest.raises(ValueError):
        Settings(tmp_path, frontend_origin=origin)


def test_environment_origins_are_used(tmp_path, monkeypatch):
    monkeypatch.setenv("VIDEO_EDITOR_STORAGE", str(tmp_path))
    monkeypatch.setenv("VIDEO_EDITOR_API_ORIGIN", "https://editor.example.com/")
    monkeypatch.setenv("VIDEO_EDITOR_FRONTEND_ORIGIN", "https://editor.example.com/")
    settings = settings_from_env()
    assert settings.api_origin == settings.frontend_origin == "https://editor.example.com"


def test_hosted_writes_accept_only_configured_browser_origin(tmp_path):
    settings = Settings(tmp_path, api_origin="https://editor.example.com", frontend_origin="https://editor.example.com")
    with TestClient(create_app(settings), base_url="https://editor.example.com") as client:
        headers = {"X-Editor-Request": "1", "Origin": settings.frontend_origin}
        assert client.get("/health").status_code == 200
        assert client.post("/api/projects", json={"name": "Hosted"}, headers=headers).status_code == 201
        assert client.post("/api/projects", json={"name": "Blocked"}, headers={**headers, "Origin": "http://localhost:3000"}).status_code == 403
        assert client.get("/health", headers={"Host": "other.example.com"}).status_code == 400
