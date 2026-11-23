"""External AI adapters and local transcription. No credentials leave the backend."""

import base64
import math
import os
import uuid
from functools import lru_cache
from pathlib import Path
from typing import Callable

import httpx

from .config import Settings
from .media import CancelledError, input_options, run_ffmpeg
from .schemas import GeneratedScript


def generate_script(topic: str, language: str, seconds: float) -> dict:
    if not os.environ.get("OPENAI_API_KEY"):
        raise ValueError("Configure OPENAI_API_KEY in backend/.env and restart the API and worker, or write the script manually.")
    if not topic.strip():
        raise ValueError("Enter a topic before generating a script.")
    from openai import OpenAI

    client = OpenAI(timeout=90, max_retries=0)
    try:
        response = client.responses.parse(
            model=os.environ.get("OPENAI_MODEL", "gpt-6.2-sol"),
            input=[{"role": "system", "content": "Write a concise, natural voice-over script. Return a short title and narration only; no stage directions. Do not invent factual claims. Follow the requested language and target speaking time."},
                   {"role": "user", "content": f"Language: {language}. Target: {seconds:.0f} seconds, approximately {round(seconds * 2.1)} words. Topic: {topic}"}],
            text_format=GeneratedScript,
            max_output_tokens=3000,
            store=False,
        )
    except Exception as error:
        # SDK exceptions may contain request details. Expose only a safe summary.
        status = getattr(error, "status_code", None)
        raise ValueError(f"OpenAI script generation failed{f' (HTTP {status})' if status else ''}. Check the key, model access, quota, and network before retrying.") from error
    finally:
        client.close()
    if response.status != "completed" or response.output_parsed is None:
        raise ValueError("OpenAI did not return a complete script. Adjust the topic or write it manually.")
    return response.output_parsed.model_dump()


def captions_from_alignment(alignment: dict | None) -> list[dict]:
    if not alignment:
        return []
    characters = alignment.get("characters", [])
    starts = alignment.get("character_start_times_seconds", [])
    ends = alignment.get("character_end_times_seconds", [])
    if not (len(characters) == len(starts) == len(ends)):
        raise ValueError("The narration provider returned inconsistent timing data.")
    captions, text, start, end = [], "", None, 0.0
    for character, raw_a, raw_b in zip(characters, starts, ends):
        a, b = float(raw_a), float(raw_b)
        if not math.isfinite(a) or not math.isfinite(b) or a < 0 or b < a or a < end - 0.1:
            raise ValueError("The narration provider returned invalid timestamps.")
        if start is None and character.strip():
            start = a
        text += character
        end = b
        if (character.isspace() and len(text.strip()) >= 34) or (character in ".!?" and len(text.strip()) >= 15):
            if text.strip() and start is not None and end > start:
                captions.append({"start": start, "end": end, "text": text.strip()})
            text, start = "", None
    if text.strip() and start is not None and end > start:
        captions.append({"start": start, "end": end, "text": text.strip()})
    return captions


def synthesize(script: str, voice_id: str, output: Path, max_bytes: int) -> list[dict]:
    key = os.environ.get("ELEVENLABS_API_KEY")
    if not key:
        raise ValueError("Configure ELEVENLABS_API_KEY in backend/.env and restart the API and worker, or import a narration recording.")
    if not script.strip():
        raise ValueError("Write or generate a script before creating narration.")
    if not voice_id:
        raise ValueError("Choose an ElevenLabs voice ID in the workspace or configure ELEVENLABS_VOICE_ID.")
    try:
        with httpx.Client(timeout=httpx.Timeout(180, connect=15)) as client:
            response = client.post(
                f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/with-timestamps",
                params={"output_format": "mp3_44100_128"},
                headers={"xi-api-key": key},
                json={"text": script, "model_id": os.environ.get("ELEVENLABS_MODEL", "eleven_multilingual_v2")},
            )
            response.raise_for_status()
            payload = response.json()
    except (httpx.HTTPError, ValueError) as error:
        status = getattr(getattr(error, "response", None), "status_code", None)
        raise ValueError(f"ElevenLabs narration failed{f' (HTTP {status})' if status else ''}. Check your key, voice access, quota, and network before retrying.") from error
    try:
        audio = base64.b64decode(payload["audio_base64"], validate=True)
    except (KeyError, ValueError, TypeError) as error:
        raise ValueError("ElevenLabs returned an unreadable audio response.") from error
    if not audio or len(audio) > max_bytes:
        raise ValueError("Generated narration is empty or exceeds the file-size limit.")
    captions = captions_from_alignment(payload.get("normalized_alignment") or payload.get("alignment"))
    output.write_bytes(audio)
    return captions


@lru_cache(maxsize=1)
def whisper_model(model_name: str, cache_directory: str):
    from faster_whisper import WhisperModel

    return WhisperModel(model_name, device="cpu", compute_type="int8", cpu_threads=2,
                        download_root=cache_directory)


def transcribe(settings: Settings, audio_path: Path, language: str | None,
               cancelled: Callable[[], bool], progress: Callable[[float, str], None]) -> list[dict]:
    import numpy as np

    # Decode through our bounded, local-only FFmpeg path. ndarray input also avoids
    # coupling faster-whisper's decoder to breaking changes in PyAV's open API.
    work = (settings.data_dir / "work" / ("transcription-" + uuid.uuid4().hex)).resolve()
    if not work.is_relative_to(settings.data_dir.resolve()):
        raise ValueError("Invalid transcription work directory.")
    work.mkdir(parents=True)
    raw_audio = work / "samples.f32"
    try:
        progress(5, "Decoding narration")
        run_ffmpeg([*input_options(audio_path), "-map", "0:a:0", "-vn", "-ac", "1", "-ar", "16000",
                    "-t", str(settings.max_media_seconds), "-f", "f32le", str(raw_audio)],
                   work, "decode.log", cancelled=cancelled, timeout=120)
        samples = np.fromfile(raw_audio, dtype=np.float32)
    finally:
        raw_audio.unlink(missing_ok=True)
        (work / "decode.log").unlink(missing_ok=True)
        work.rmdir()
    progress(10, "Loading the local speech model (first use may download it)")
    if cancelled():
        raise CancelledError("Transcription cancelled.")
    try:
        model = whisper_model(os.environ.get("WHISPER_MODEL", "base"), str(settings.data_dir / "models"))
    except Exception as error:
        raise ValueError("The local speech model could not load. Check your internet connection for its first download, available disk space, and WHISPER_MODEL setting, then retry.") from error
    if cancelled():
        raise CancelledError("Transcription cancelled.")
    segments, info = model.transcribe(samples, language=language or None, beam_size=5,
                                      word_timestamps=True, vad_filter=True)
    captions = []
    for segment in segments:
        if cancelled():
            raise CancelledError("Transcription cancelled.")
        words = segment.words or []
        text, start, end = "", None, 0.0
        for word in words:
            if start is None:
                start = word.start
            text += word.word
            end = word.end
            if len(text.strip()) >= 34:
                if end > start:
                    captions.append({"start": max(0, start), "end": end, "text": text.strip()})
                text, start = "", None
        if text.strip() and start is not None and end > start:
            captions.append({"start": max(0, start), "end": end, "text": text.strip()})
        elif not words and segment.text.strip() and segment.end > segment.start:
            captions.append({"start": max(0, segment.start), "end": segment.end, "text": segment.text.strip()})
        progress(min(95, 15 + 80 * segment.end / max(info.duration, 0.1)), "Transcribing speech locally")
    if not captions:
        raise ValueError("No speech was detected. Select a recording with audible speech or disable subtitles.")
    return captions
