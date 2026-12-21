"""Optional Gemini speech. No UI, worker, or CLI calls the provider implicitly."""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import io
import json
import os
import re
import sqlite3
import struct
import urllib.error
import urllib.request
import wave
from contextlib import closing
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable, Mapping

ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/interactions"
MODEL = "gemini-3.8-flash-tts"
VERSION = 1
MAX_BYTES = 6_000_000
MAX_WAV = 3_840_044  # 80 s of 24 kHz mono PCM plus a normal header
VOICE_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_./-]{0,127}", re.ASCII)
MODEL_RE = re.compile(r"gemini-[a-z0-9.-]+-tts(?:-[a-z0-9.-]+)?", re.ASCII)
LANGUAGE_RE = re.compile(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8}){0,3}", re.ASCII)


class SpeechError(RuntimeError):
    pass


class Rejected(SpeechError):
    """Known request rejection. The attempt still counts toward the budget."""


class OutcomeUnknown(SpeechError):
    """Review the request externally. Do not repeat it automatically."""


@dataclass(frozen=True)
class Casting:
    voice: str
    language: str = "en"
    direction: str = ""

    def __post_init__(self):
        if not isinstance(self.voice, str) or not VOICE_RE.fullmatch(self.voice):
            raise ValueError("Invalid provider voice ID.")
        if not isinstance(self.language, str) or not LANGUAGE_RE.fullmatch(self.language):
            raise ValueError("Use a valid language tag.")
        if not isinstance(self.direction, str) or len(self.direction) > 300:
            raise ValueError("Voice direction is limited to 300 characters.")


def validate_cast(cast: Mapping[int, Casting]) -> None:
    if not 1 <= len(cast) <= 3 or any(type(slot) is not int or slot not in (1, 2, 3) for slot in cast):
        raise ValueError("Use one to three voice slots (1, 2, or 3).")
    if not all(isinstance(value, Casting) for value in cast.values()):
        raise ValueError("Use a validated Casting per voice slot.")


@dataclass(frozen=True)
class Take:
    cache_key: str
    original_wav: bytes
    editing_wav: bytes
    original_sample_rate: int
    duration_seconds: float
    activity: tuple[float, ...]  # peak envelope in 20 ms bins, from 0 to 1
    cached: bool


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def send_json(key: str, payload: dict) -> dict:
    req = urllib.request.Request(
        ENDPOINT,
        method="POST",
        data=json.dumps(payload, ensure_ascii=False).encode(),
        headers={"Content-Type": "application/json", "x-goog-api-key": key},
    )
    try:
        with urllib.request.build_opener(NoRedirect()).open(req, timeout=35) as response:
            raw = response.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise OutcomeUnknown("Oversized speech response; do not retry automatically.")
        return json.loads(raw)
    except urllib.error.HTTPError as exc:
        if exc.code in {400, 401, 403, 404, 413, 422, 429}:
            raise Rejected(f"Gemini rejected the speech request (HTTP {exc.code}).") from None
        raise OutcomeUnknown(f"Ambiguous Gemini response (HTTP {exc.code}); do not retry.") from None
    except (OSError, ValueError):
        raise OutcomeUnknown("Speech request outcome unknown; do not retry.") from None


def extract_wav(response: dict) -> bytes:
    if response.get("status") not in (None, "completed"):
        raise OutcomeUnknown("Gemini did not confirm completion; do not retry.")
    blocks = [
        part for step in response["steps"] if step.get("type") == "model_output"
        for part in step["content"] if part.get("type") == "audio"
    ]
    if len(blocks) != 1:
        raise ValueError("Expected one unary audio block.")
    block = blocks[0]
    if block.get("mime_type", "audio/wav") not in ("audio/wav", "audio/wave", "audio/x-wav"):
        raise ValueError("Expected WAV audio; no raw-byte guessing.")
    data = base64.b64decode(block["data"], validate=True)
    if not 44 <= len(data) <= MAX_WAV or not data.startswith(b"RIFF") or data[8:12] != b"WAVE":
        raise ValueError("Invalid WAV container.")
    return data


def decode_take(key: str, data: bytes, cached: bool) -> Take:
    with wave.open(io.BytesIO(data), "rb") as src:
        rate, count = src.getframerate(), src.getnframes()
        if src.getnchannels() != 1 or src.getsampwidth() != 2 or rate not in (8_000, 16_000, 24_000, 48_000):
            raise ValueError("Unsupported provider WAV layout.")
        if not 0 < count <= rate * 80:
            raise ValueError("Empty or overlong provider audio.")
        frames = src.readframes(count)
    if len(frames) != 2 * count:
        raise ValueError("Truncated WAV.")
    source = [row[0] for row in struct.iter_unpack("<h", frames)]
    target = bytearray(count * (48_000 // rate) * 2)
    scale = 48_000 // rate
    # Deterministic integer linear interpolation to 48 kHz; keep original unchanged.
    for i, left in enumerate(source):
        right = source[min(i + 1, count - 1)]
        for j in range(scale):
            struct.pack_into("<h", target, (i * scale + j) * 2, (left * (scale - j) + right * j) // scale)
    out = io.BytesIO()
    with wave.open(out, "wb") as dst:
        dst.setparams((1, 2, 48_000, 0, "NONE", "not compressed"))
        dst.writeframes(target)
    window = rate // 50
    activity = tuple(round(max(abs(v) for v in source[i:i + window]) / 32768, 5) for i in range(0, count, window))
    return Take(key, data, out.getvalue(), rate, count / rate, activity, cached)


def _utc_day() -> str:
    return dt.datetime.now(dt.timezone.utc).date().isoformat()


class Speech:
    """Local cache/ledger. Configure enabled and daily cap outside user/project input."""
    def __init__(
        self, ledger: Path, *, enabled: bool = False, daily_limit: int = 0,
        model: str = MODEL, transport: Callable[[str, dict], dict] = send_json,
    ):
        if type(enabled) is not bool or type(daily_limit) is not int or not 0 <= daily_limit <= 500:
            raise ValueError("Speech budget must be an integer from 0 to 500.")
        if not isinstance(model, str) or not MODEL_RE.fullmatch(model):
            raise ValueError("A Gemini speech model ID is required.")
        self.ledger = ledger
        self.enabled, self.daily_limit = enabled, daily_limit
        self.model, self.transport = model, transport
        ledger.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db:
            with db:
                db.execute("""CREATE TABLE IF NOT EXISTS speech_attempt (
                  cache_key TEXT PRIMARY KEY, utc_day TEXT NOT NULL,
                  state TEXT NOT NULL CHECK(state IN ('reserved','rejected','unknown','succeeded')),
                  original_wav BLOB)""")
                db.execute("CREATE INDEX IF NOT EXISTS speech_attempt_day ON speech_attempt(utc_day)")

    def _connect(self):
        return sqlite3.connect(self.ledger, timeout=10)

    def _finish(self, key: str, state: str, original: bytes | None = None):
        with closing(self._connect()) as db, db:
            db.execute(
                "UPDATE speech_attempt SET state=?, original_wav=? WHERE cache_key=? AND state='reserved'",
                (state, original, key),
            )

    @staticmethod
    def cache_key(text: str, casting: Casting, model: str = MODEL) -> str:
        if not isinstance(text, str) or not 1 <= len(text.strip()) <= 1000 or len(text) > 1000:
            raise ValueError("A nonempty line of at most 1,000 characters is required.")
        return hashlib.sha256(json.dumps(
            [VERSION, model, text, asdict(casting), {"format": "audio/wav", "sample_rate": 24000}],
            sort_keys=True, ensure_ascii=False, separators=(",", ":"),
        ).encode()).hexdigest()

    @staticmethod
    def inspect_ledger(ledger: Path, keys: set[str]) -> tuple[dict[str, str], int]:
        """Plan-only snapshot: do not create a ledger or reserve quota."""
        if not ledger.exists():
            return {}, 0
        try:
            with closing(sqlite3.connect(f"{ledger.resolve().as_uri()}?mode=ro", uri=True, timeout=10)) as db:
                db.execute("BEGIN")
                states = {}
                for key in keys:
                    row = db.execute("SELECT state FROM speech_attempt WHERE cache_key=?", (key,)).fetchone()
                    if row:
                        states[key] = row[0]
                used, = db.execute("SELECT COUNT(*) FROM speech_attempt WHERE utc_day=?", (_utc_day(),)).fetchone()
                return states, used
        except sqlite3.Error:
            raise SpeechError("Speech ledger is unavailable. No network request was issued.") from None

    def synthesize(self, text: str, casting: Casting, *, allow_network: bool = False) -> Take:
        key = self.cache_key(text, casting, self.model)
        date = _utc_day()
        try:
            with closing(self._connect()) as db, db:
                db.execute("BEGIN IMMEDIATE")
                row = db.execute("SELECT state, original_wav FROM speech_attempt WHERE cache_key=?", (key,)).fetchone()
                if row and row[0] == "succeeded":
                    try:
                        return decode_take(key, row[1], True)
                    except (ValueError, TypeError, EOFError, wave.Error):
                        raise SpeechError("Cached audio is unreadable. No network request was issued.") from None
                if row:
                    raise OutcomeUnknown("This exact request already has an unresolved or rejected attempt. No retry issued.")
                if not self.enabled or not allow_network:
                    raise SpeechError("No cached take. Live speech is disabled for this operation.")
                api_key = os.environ.get("GEMINI_API_KEY")
                if not api_key:
                    raise SpeechError("GEMINI_API_KEY is not configured in the local process environment.")
                used, = db.execute("SELECT COUNT(*) FROM speech_attempt WHERE utc_day=?", (date,)).fetchone()
                if used >= self.daily_limit:
                    raise SpeechError("Daily speech request budget reached.")
                db.execute("INSERT INTO speech_attempt VALUES (?,?,'reserved',NULL)", (key, date))
        except sqlite3.Error:
            raise SpeechError("Speech ledger is unavailable. No network request was issued.") from None
        style = f"Language: {casting.language}." + (f" Direction: {casting.direction}" if casting.direction else "")
        payload = {
            "model": self.model,
            "input": [{"type": "user_input", "content": [{
                "type": "text", "text": text,
                "annotations": [{"type": "speech_metadata", "style": style}],
            }]}],
            "response_format": {"type": "audio", "mime_type": "audio/wav", "sample_rate": 24000},
            "generation_config": {"speech_config": [{"voice": casting.voice}]},
            "store": False,
        }
        try:
            original = extract_wav(self.transport(api_key, payload))
            take = decode_take(key, original, False)
        except Rejected:
            self._finish(key, "rejected")
            raise
        except Exception:
            self._finish(key, "unknown")
            raise OutcomeUnknown("No usable speech response. This exact request will not be retried.") from None
        try:
            self._finish(key, "succeeded", original)
        except sqlite3.Error:
            raise OutcomeUnknown("Speech returned but could not be saved. Do not retry.") from None
        return take
