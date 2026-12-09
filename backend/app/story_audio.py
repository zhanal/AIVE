"""Local Polish speech, original ambient music and bounded-memory narration assembly."""

import hashlib
import json
import math
import re
import wave
from pathlib import Path

import httpx
import numpy as np

from .media import CancelledError

VOICE_REVISION = "670c4b326e8dfbdbbe6c14a9c5f56d4bb93dcd05"
VOICE_NAME = "pl_PL-darkman-medium"
VOICE_BASE = f"https://huggingface.co/rhasspy/piper-voices/resolve/{VOICE_REVISION}/pl/pl_PL/darkman/medium/"


def check_cancelled(cancelled):
    if cancelled():
        raise CancelledError("Story creation cancelled; completed assets remain available.")


def local_voice(settings, cancelled=lambda: False):
    from piper import PiperVoice
    directory = settings.data_dir / "models" / "piper"
    directory.mkdir(parents=True, exist_ok=True)
    for name in (VOICE_NAME + ".onnx", VOICE_NAME + ".onnx.json", "MODEL_CARD"):
        destination = directory / name
        if destination.is_file():
            continue
        temporary = destination.with_suffix(destination.suffix + ".part")
        try:
            with httpx.stream("GET", VOICE_BASE + name, follow_redirects=True, timeout=90) as response:
                response.raise_for_status()
                size = 0
                with temporary.open("wb") as output:
                    for chunk in response.iter_bytes(256 * 1024):
                        check_cancelled(cancelled)
                        size += len(chunk)
                        if size > 80 * 1024 * 1024:
                            raise ValueError("The local voice download exceeded its size limit.")
                        output.write(chunk)
            temporary.replace(destination)
        except httpx.HTTPError as error:
            raise ValueError("Could not download the Polish voice. Check internet access and retry.") from error
        finally:
            temporary.unlink(missing_ok=True)
    return PiperVoice.load(directory / (VOICE_NAME + ".onnx"))


def phrases(text):
    """Read sentence/phrase-sized chunks, so captions use measured speech timings."""
    sentences = re.split(r"(?<=[.!?;])\s+", text.strip())
    result = []
    for sentence in sentences:
        words, current = sentence.split(), ""
        for word in words:
            if current and len(current) + len(word) + 1 > 90:
                result.append(current)
                current = word
            else:
                current = (current + " " + word).strip()
        if current:
            result.append(current)
    return result


def speak_scene(voice, text, directory, cancelled):
    from piper import SynthesisConfig
    key = hashlib.sha256(json.dumps([VOICE_REVISION, text, "speech-v1"], ensure_ascii=False).encode()).hexdigest()
    output, receipt = directory / f"{key}.wav", directory / f"{key}.json"
    if output.is_file() and receipt.is_file():
        return output, json.loads(receipt.read_text(encoding="utf-8"))
    directory.mkdir(parents=True, exist_ok=True)
    captions, samples = [], 0
    temporary = directory / f"{key}.part.wav"
    try:
        with wave.open(str(temporary), "wb") as combined:
            combined.setparams((1, 2, 22050, 0, "NONE", "not compressed"))
            for index, phrase in enumerate(phrases(text)):
                check_cancelled(cancelled)
                chunk = directory / f"{key}-{index}.wav"
                try:
                    with wave.open(str(chunk), "wb") as target:
                        voice.synthesize_wav(phrase, target, syn_config=SynthesisConfig(length_scale=1.05, noise_scale=0.5, noise_w_scale=0.333))
                    with wave.open(str(chunk), "rb") as source:
                        if source.getparams()[:3] != (1, 2, 22050):
                            raise ValueError("Unexpected local voice audio format.")
                        frames = source.getnframes()
                        combined.writeframes(source.readframes(frames))
                    captions.append({"start": samples / 22050, "end": (samples + frames) / 22050, "text": phrase})
                    samples += frames
                finally:
                    chunk.unlink(missing_ok=True)
            # 735 samples are exactly one 30fps frame at 22050Hz.
            padding = (-samples) % 735
            combined.writeframes(b"\0\0" * padding)
        temporary.replace(output)
        receipt.write_text(json.dumps(captions, ensure_ascii=False), encoding="utf-8")
        return output, captions
    finally:
        temporary.unlink(missing_ok=True)


def assemble_narration(source_path: Path, clips: list[dict], output: Path, cancelled=lambda: False):
    """Reorder PCM ranges without decoding 200 independent inputs or buffering a film."""
    with wave.open(str(source_path), "rb") as source, wave.open(str(output), "wb") as target:
        if source.getcomptype() != "NONE":
            raise ValueError("Scene narration requires uncompressed WAV audio.")
        target.setparams(source.getparams())
        rate, stride = source.getframerate(), source.getnchannels() * source.getsampwidth()
        silence = (b"\x80" if source.getsampwidth() == 1 else b"\0") * stride * 65536
        for clip in clips:
            count = round(clip["duration"] * rate)
            start = clip.get("narration_start")
            if start is not None:
                offset = round(start * rate)
                if offset + count > source.getnframes() + 1:
                    raise ValueError("A scene points beyond its narration. Rebuild the story from the essay.")
                source.setpos(min(offset, source.getnframes()))
            while count:
                check_cancelled(cancelled)
                size = min(count, 65536)
                data = source.readframes(size) if start is not None else silence[:size * stride]
                target.writeframes(data.ljust(size * stride, b"\0"))
                count -= size


def ambient(output: Path, seconds=48):
    """Original, deterministic soft chord bed; no downloaded music or third-party recording."""
    rate = 24000
    chords = ((48, 55, 59, 64), (45, 52, 55, 60), (41, 48, 52, 57), (43, 50, 55, 60))
    with wave.open(str(output), "wb") as target:
        target.setparams((2, 2, rate, 0, "NONE", "not compressed"))
        for index in range(seconds):
            t = (np.arange(rate) + index * rate) / rate
            stereo = np.zeros((rate, 2))
            for chord_index, notes in enumerate(chords):
                # Overlapping twelve-second pads with soft attack/release.
                local = (t - chord_index * 12) % seconds
                envelope = np.where(local < 15, np.sin(np.pi * np.minimum(local, 15) / 15) ** 2, 0)
                for note_index, note in enumerate(notes):
                    frequency = 440 * 2 ** ((note - 69) / 12)
                    tone = np.sin(2 * np.pi * frequency * t) + 0.18 * np.sin(4 * np.pi * frequency * t + 0.2)
                    pan = 0.25 + 0.5 * note_index / 3
                    stereo[:, 0] += tone * envelope * math.sqrt(1 - pan) * 0.055
                    stereo[:, 1] += tone * envelope * math.sqrt(pan) * 0.055
            target.writeframes((np.clip(stereo, -0.9, 0.9) * 32767).astype("<i2").tobytes())
