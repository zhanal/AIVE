import base64
import wave
from types import SimpleNamespace

import httpx
import pytest

from app import providers
from app.schemas import GeneratedScript
from app.config import Settings


def test_openai_structured_contract_and_no_hidden_retry(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    captured = {}

    class Client:
        def __init__(self, **kwargs):
            captured["config"] = kwargs
            self.responses = self

        def parse(self, **kwargs):
            captured["request"] = kwargs
            return SimpleNamespace(status="completed", output_parsed=GeneratedScript(title="Tytuł", narration="Krótka historia."))

        def close(self):
            captured["closed"] = True

    monkeypatch.setattr("openai.OpenAI", Client)
    assert providers.generate_script("A local cafe", "pl", 30)["narration"] == "Krótka historia."
    assert captured["config"]["max_retries"] == 0
    assert captured["request"]["store"] is False
    assert captured["request"]["text_format"] is GeneratedScript
    assert "Language: pl" in captured["request"]["input"][1]["content"]
    assert captured["closed"]


def test_elevenlabs_timestamp_audio_contract(tmp_path, monkeypatch):
    monkeypatch.setenv("ELEVENLABS_API_KEY", "test-key")
    client_type = httpx.Client
    requests = []

    def handler(request):
        requests.append(request)
        assert request.headers["xi-api-key"] == "test-key"
        assert request.url.path.endswith("/voice-id/with-timestamps")
        return httpx.Response(200, json={"audio_base64": base64.b64encode(b"test-audio").decode(), "alignment": {
            "characters": list("Hej!"), "character_start_times_seconds": [0, .1, .2, .3],
            "character_end_times_seconds": [.1, .2, .3, .4]}})

    monkeypatch.setattr(providers.httpx, "Client", lambda **kwargs: client_type(transport=httpx.MockTransport(handler), **kwargs))
    output = tmp_path / "voice.mp3"
    result = providers.synthesize("Hej!", "voice-id", output, 1000)
    assert output.read_bytes() == b"test-audio"
    assert result == [{"start": 0, "end": .4, "text": "Hej!"}]
    assert len(requests) == 1


@pytest.mark.parametrize("alignment", [
    {"characters": ["x"], "character_start_times_seconds": [], "character_end_times_seconds": []},
    {"characters": ["x"], "character_start_times_seconds": [float("nan")], "character_end_times_seconds": [1]},
    {"characters": ["x"], "character_start_times_seconds": [2], "character_end_times_seconds": [1]},
])
def test_provider_invalid_timing_is_rejected(alignment):
    with pytest.raises(ValueError):
        providers.captions_from_alignment(alignment)


def test_missing_api_keys_are_actionable(monkeypatch, tmp_path):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        providers.generate_script("topic", "pl", 30)
    with pytest.raises(ValueError, match="ELEVENLABS_API_KEY"):
        providers.synthesize("words", "voice", tmp_path / "output.mp3", 1000)


@pytest.mark.parametrize("code, expected", [
    ("credit_balance_exhausted", "credits are exhausted"),
    ("project_spend_limit_exceeded", "project spending limit"),
    ("rate_limit_exceeded", "temporarily rate-limited"),
    ("private-unknown-code", "rate or quota limit"),
])
def test_openai_failures_explain_recovery_without_leaking_or_retrying(monkeypatch, code, expected):
    from openai import RateLimitError

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    calls, closed = [], []

    def parse(**kwargs):
        calls.append(kwargs)
        raise RateLimitError("private-response-marker", response=httpx.Response(
            429, request=httpx.Request("POST", "https://api.openai.com/v1/responses")),
            body={"code": code, "message": "private-response-marker"})

    monkeypatch.setattr("openai.OpenAI", lambda **kwargs: SimpleNamespace(
        responses=SimpleNamespace(parse=parse), close=lambda: closed.append(True)))
    with pytest.raises(ValueError) as caught:
        providers.generate_script("A test film", "pl", 15)
    message = str(caught.value)
    assert expected in message and "HTTP 429" in message
    assert "private-response-marker" not in message and "private-unknown-code" not in message
    assert len(calls) == 1 and closed == [True]


def test_elevenlabs_payment_failure_preserves_no_audio_and_does_not_retry(tmp_path, monkeypatch):
    monkeypatch.setenv("ELEVENLABS_API_KEY", "test-key")
    client_type = httpx.Client
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(402, json={"detail": {"message": "private-response-marker"}})

    monkeypatch.setattr(providers.httpx, "Client", lambda **kwargs: client_type(
        transport=httpx.MockTransport(handler), **kwargs))
    output = tmp_path / "voice.mp3"
    with pytest.raises(ValueError) as caught:
        providers.synthesize("Krótki test.", "voice-id", output, 1000)
    assert "HTTP 402" in str(caught.value) and "selected voice" in str(caught.value)
    assert "Free plan, even with credits remaining" in str(caught.value)
    assert "private-response-marker" not in str(caught.value)
    assert len(requests) == 1 and not output.exists()


@pytest.mark.media
def test_transcription_decodes_samples_with_ffmpeg_instead_of_pyav(tmp_path, monkeypatch):
    import numpy as np

    settings = Settings(tmp_path)
    settings.prepare()
    source = tmp_path / "speech.wav"
    with wave.open(str(source), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(22050)
        output.writeframes(b"\x00\x00" * 22050)

    class Model:
        def transcribe(self, samples, **kwargs):
            assert isinstance(samples, np.ndarray) and samples.dtype == np.float32
            assert len(samples) == 16000
            assert kwargs["language"] == "en"
            return iter([SimpleNamespace(words=[SimpleNamespace(word="Hello", start=.1, end=.6)], end=.6)]), SimpleNamespace(duration=1)

    monkeypatch.setattr(providers, "whisper_model", lambda *_: Model())
    assert providers.transcribe(settings, source, "en", lambda: False, lambda *_: None) == [{"start": .1, "end": .6, "text": "Hello"}]
    assert not list((tmp_path / "work").iterdir())
