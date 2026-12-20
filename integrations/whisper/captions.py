"""Offline-only Faster-Whisper and dependency-free line captions."""
from __future__ import annotations

import json
import math
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable, Iterable

MAX_CUES = 5000
MAX_SECONDS = 3600
REQUIRED_SNAPSHOT = ("model.bin", "config.json", "tokenizer.json", "preprocessor_config.json")


@dataclass(frozen=True)
class Word:
    start_ms: int
    end_ms: int
    text: str


@dataclass(frozen=True)
class Cue:
    start_ms: int
    end_ms: int
    text: str
    words: tuple[Word, ...] = ()
    speaker: str | None = None


def _ms(seconds: float) -> int:
    if not isinstance(seconds, (int, float)) or not math.isfinite(seconds) or not 0 <= seconds <= MAX_SECONDS:
        raise ValueError("Timestamp is outside the supported range.")
    return int(round(seconds * 1000))


def validate(cues: Iterable[Cue], duration_ms: int) -> tuple[Cue, ...]:
    if type(duration_ms) is not int or not 0 < duration_ms <= MAX_SECONDS * 1000:
        raise ValueError("Invalid caption duration.")
    out: list[Cue] = []
    for cue in cues:
        previous = out[-1].end_ms if out else 0
        if (len(out) >= MAX_CUES or type(cue.start_ms) is not int or type(cue.end_ms) is not int or
                not previous <= cue.start_ms < cue.end_ms <= duration_ms or
                not cue.text.strip() or len(cue.text) > 1200):
            raise ValueError("Caption order, bounds, or text is invalid.")
        word_end = cue.start_ms
        for word in cue.words:
            if not word_end <= word.start_ms < word.end_ms <= cue.end_ms or not word.text.strip():
                raise ValueError("Invalid word timing.")
            word_end = word.end_ms
        out.append(cue)
    return tuple(out)


def line_cues(cues: Iterable[Cue], duration_ms: int) -> tuple[Cue, ...]:
    """Preserve exact words at measured take boundaries; approximate word timings."""
    result: list[Cue] = []
    for cue in validate(cues, duration_ms):
        chunks = cue.text.split()
        span = cue.end_ms - cue.start_ms
        words = tuple(
            Word(cue.start_ms + index * span // len(chunks),
                 cue.start_ms + (index + 1) * span // len(chunks), text)
            for index, text in enumerate(chunks) if span >= len(chunks)
        )
        result.append(Cue(cue.start_ms, cue.end_ms, cue.text, words, cue.speaker))
    return tuple(result)


def timestamps(ms: int, *, separator: str) -> str:
    seconds, rem = divmod(ms, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02}{separator}{rem:03}"


def export(cues: Iterable[Cue], duration_ms: int, *, approximate: bool, format: str) -> str:
    normalized = validate(cues, duration_ms)
    if format == "json":
        return json.dumps({"schemaVersion": 1, "durationMs": duration_ms, "approximate": approximate,
                           "cues": [asdict(cue) for cue in normalized]}, ensure_ascii=False, indent=2) + "\n"
    if format not in ("srt", "vtt"):
        raise ValueError("Use srt, vtt, or json.")
    separator = "," if format == "srt" else "."
    header = "" if format == "srt" else "WEBVTT\n\n"
    blocks = []
    for index, cue in enumerate(normalized, 1):
        line = cue.text.replace("\r", "").replace("-->", "→")
        line = "\n".join(part.strip() for part in line.split("\n") if part.strip())
        if format == "vtt":
            line = line.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        blocks.append(f"{index}\n{timestamps(cue.start_ms, separator=separator)} --> "
                      f"{timestamps(cue.end_ms, separator=separator)}\n{line}\n")
    return header + "\n".join(blocks)


def local_transcribe(
    audio_path: Path, snapshot: Path, *, language: str | None = None,
    cancel: Callable[[], bool] = lambda: False, model_factory=None,
) -> tuple[tuple[Cue, ...], int]:
    """Read only the supplied local files. No model-name fallback."""
    if not audio_path.is_file():
        raise FileNotFoundError("Audio is not available locally.")
    if not snapshot.is_dir() or any(not (snapshot / name).is_file() for name in REQUIRED_SNAPSHOT):
        raise FileNotFoundError("Choose a complete local Faster-Whisper snapshot (including tokenizer.json).")
    if language is not None and not re.fullmatch("[a-z]{2,3}", language):
        raise ValueError("Use a 2–3-letter language code or automatic detection.")
    if cancel():
        raise InterruptedError("Transcription canceled.")
    if model_factory is None:
        try:
            from faster_whisper import WhisperModel
        except ImportError:
            raise RuntimeError("Install the optional Faster-Whisper environment first.") from None
        model_factory = WhisperModel
    model = model_factory(str(snapshot.resolve()), device="cpu", compute_type="int8", local_files_only=True)
    segments, info = model.transcribe(str(audio_path.resolve()), language=language, word_timestamps=True)
    duration = _ms(info.duration)
    out: list[Cue] = []
    for seg in segments:
        if cancel():
            raise InterruptedError("Transcription canceled.")
        start, end = max(_ms(seg.start), out[-1].end_ms if out else 0), min(_ms(seg.end), duration)
        sentence = seg.text.strip()
        if start >= end or not sentence:
            continue
        words: list[Word] = []
        for word in seg.words or ():
            w0, w1 = max(start, _ms(word.start), words[-1].end_ms if words else 0), min(end, _ms(word.end))
            if w0 < w1 and word.word.strip():
                words.append(Word(w0, w1, word.word))
        out.append(Cue(start, end, sentence, tuple(words)))
        if len(out) > MAX_CUES:
            raise ValueError("Too many caption cues.")
    if cancel():
        raise InterruptedError("Transcription canceled.")
    return validate(out, duration), duration
