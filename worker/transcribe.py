"""Speech -> text with word-level timestamps (faster-whisper).

Note: audio ko ffmpeg se raw PCM bana kar seedha numpy array mein
diya jata hai — isse PyAV/av version incompatibility se bachav hota hai.
"""
import subprocess
from dataclasses import dataclass

import numpy as np

from config import WHISPER_MODEL


@dataclass
class Word:
    text: str
    start: float
    end: float


_model = None


def get_model():
    global _model
    if _model is None:
        from faster_whisper import WhisperModel
        print(f"[whisper] model '{WHISPER_MODEL}' load ho raha hai...", flush=True)
        _model = WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8")
        print("[whisper] ready", flush=True)
    return _model


def extract_pcm(video_path):
    """ffmpeg se 16kHz mono s16le PCM nikalo (bytes)."""
    p = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", video_path, "-vn",
         "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
        capture_output=True, timeout=3600,
    )
    if p.returncode != 0:
        raise RuntimeError(f"audio extract fail: {p.stderr.decode()[:500]}")
    return p.stdout


def transcribe(video_path, lang=None):
    """
    Returns (words: list[Word], detected_language: str).
    lang: None/'auto' -> auto-detect, ya 'en'/'ur'/etc.
    """
    pcm = extract_pcm(video_path)
    if len(pcm) < 32000:  # <1 sec audio
        return [], "?"
    audio = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0

    language = None if lang in (None, "", "auto") else lang
    segments, info = get_model().transcribe(
        audio,
        language=language,
        word_timestamps=True,
        vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 400},
    )
    words = []
    for seg in segments:
        for w in (seg.words or []):
            t = (w.word or "").strip()
            if t:
                words.append(Word(t, float(w.start), float(w.end)))
    return words, getattr(info, "language", language or "?")
