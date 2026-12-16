"""Локальное распознавание русского языка из короткой записи PCM WAV."""

import json
import logging
import os
import wave
from functools import lru_cache
from importlib.util import find_spec
from io import BytesIO
from pathlib import Path
from struct import error as StructError
from threading import Lock

import numpy as np


VOICE_RATE = 16000
VOICE_SECONDS = 30
MAX_VOICE_FRAMES = VOICE_RATE * VOICE_SECONDS
MAX_VOICE_BYTES = 44 + 2 * MAX_VOICE_FRAMES
_model_lock = Lock()
logger = logging.getLogger(__name__)


class InvalidVoiceRecording(ValueError):
    pass


class VoiceUnavailable(RuntimeError):
    pass


def voice_model_path():
    override = os.environ.get("VOSK_MODEL_PATH", "").strip()
    if override:
        return Path(override).expanduser()
    data_home = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    return data_home / "vosk" / "vosk-model-small-ru-0.22"


def _vosk_available():
    return (voice_model_path() / "am" / "final.mdl").is_file() and find_spec("vosk") is not None


def _whisper_model_path():
    override = os.environ.get("DOCUMENT_WHISPER_MODEL_PATH", "").strip()
    if override:
        return Path(override).expanduser()
    data_home = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    return data_home / "ostis-documents" / "whisper-base"


def _whisper_available():
    model_dir = _whisper_model_path()
    return find_spec("faster_whisper") is not None and all(
        (model_dir / name).is_file()
        for name in ("model.bin", "config.json", "tokenizer.json", "vocabulary.txt")
    )


def voice_available():
    return _whisper_available() or _vosk_available()


@lru_cache(maxsize=1)
def _load_vosk(path):
    from vosk import Model

    return Model(model_path=str(path))


@lru_cache(maxsize=1)
def _load_whisper(path):
    from faster_whisper import WhisperModel

    return WhisperModel(str(path), device="cpu", compute_type="int8",
                        cpu_threads=4, local_files_only=True)


def _read_pcm(recording):
    message = "Не удалось прочитать запись. Попробуйте записать её ещё раз."
    try:
        with wave.open(BytesIO(recording), "rb") as audio:
            if (audio.getnchannels(), audio.getsampwidth(), audio.getframerate()) != (1, 2, VOICE_RATE):
                raise InvalidVoiceRecording(message)
            frames = audio.getnframes()
            if frames < 1 or frames > MAX_VOICE_FRAMES:
                raise InvalidVoiceRecording(message)
            samples = audio.readframes(frames)
            if len(samples) != 2 * frames:
                raise InvalidVoiceRecording(message)
            return samples
    except (wave.Error, EOFError, StructError) as exc:
        raise InvalidVoiceRecording(message) from exc


def _transcribe_whisper(samples):
    with _model_lock:
        model = _load_whisper(_whisper_model_path())
    segments, _ = model.transcribe(
        samples, language="ru", beam_size=1, temperature=0.0, without_timestamps=True,
        condition_on_previous_text=False, vad_filter=True,
        max_new_tokens=max(32, min(384, int(len(samples) / VOICE_RATE * 10) + 12)),
        vad_parameters={"min_speech_duration_ms": 100, "min_silence_duration_ms": 450},
    )
    return " ".join(segment.text.strip() for segment in segments if segment.text.strip())


def _transcribe_vosk(samples):
    from vosk import KaldiRecognizer

    with _model_lock:
        model = _load_vosk(voice_model_path())
    recognizer = KaldiRecognizer(model, VOICE_RATE)
    parts = []
    for offset in range(0, len(samples), 8000):
        if recognizer.AcceptWaveform(samples[offset:offset + 8000]):
            parts.append(json.loads(recognizer.Result())["text"])
    parts.append(json.loads(recognizer.FinalResult())["text"])

    return " ".join(part for part in parts if part)


def transcribe_voice(recording):
    pcm = _read_pcm(recording)
    samples = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768
    if np.max(np.abs(samples)) < 0.003:
        return ""

    if _whisper_available():
        try:
            return _transcribe_whisper(samples)
        except Exception as exc:
            logger.warning("Сбой распознавания Whisper: %s", type(exc).__name__)
    if _vosk_available():
        try:
            return _transcribe_vosk(pcm)
        except (ImportError, OSError, RuntimeError, ValueError, KeyError) as exc:
            logger.warning("Сбой распознавания Vosk: %s", type(exc).__name__)
    raise VoiceUnavailable("Распознавание голоса недоступно. Введите описание текстом.")
