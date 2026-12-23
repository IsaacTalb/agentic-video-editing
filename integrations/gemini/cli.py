"""Explicit local CLI: plan or export reviewable mono 48 kHz dialogue takes."""
from __future__ import annotations

import argparse
import hashlib
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import tempfile

from apps.api.settings import data_root
from apps.api.store import Problem, content_dir

from . import tts

MAX_LINES = 40
MAX_SCRIPT_BYTES = 200_000
LEDGER_SEGMENTS = ("voice", "gemini.sqlite3")


@dataclass(frozen=True)
class Line:
    slot: int
    text: str
    casting: tts.Casting
    key: str


def _unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("Duplicate JSON field.")
        obj[key] = value
    return obj


def _load(path: Path, model: str) -> list[Line]:
    if not path.is_file():
        raise ValueError("Choose a regular voice script file.")
    with path.open("rb") as src:
        raw = src.read(MAX_SCRIPT_BYTES + 1)
    if len(raw) > MAX_SCRIPT_BYTES:
        raise ValueError("Voice script is too large.")
    try:
        project = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique_object)
    except (UnicodeError, json.JSONDecodeError, RecursionError):
        raise ValueError("Voice script must be valid UTF-8 JSON.") from None
    if not isinstance(project, dict) or set(project) != {"cast", "lines"}:
        raise ValueError("Voice script must contain only cast and lines.")
    raw_cast, raw_lines = project["cast"], project["lines"]
    if not isinstance(raw_cast, dict) or not 1 <= len(raw_cast) <= 3 or set(raw_cast) - {"1", "2", "3"}:
        raise ValueError("Use one to three voice slots (1, 2, or 3).")
    cast = {}
    for slot, item in raw_cast.items():
        if not isinstance(item, dict) or "voice" not in item or item.keys() - {"voice", "language", "direction"}:
            raise ValueError("A cast entry requires voice and accepts language and direction.")
        cast[int(slot)] = tts.Casting(**item)
    tts.validate_cast(cast)
    if not isinstance(raw_lines, list) or not 1 <= len(raw_lines) <= MAX_LINES:
        raise ValueError(f"Use 1–{MAX_LINES} lines per voice script.")
    lines = []
    for item in raw_lines:
        if not isinstance(item, dict) or set(item) != {"slot", "text"}:
            raise ValueError("Each line requires exactly slot and text.")
        slot, text = item["slot"], item["text"]
        if type(slot) is not int or slot not in cast:
            raise ValueError("Each line must reference a configured numeric voice slot.")
        try:
            key = tts.Speech.cache_key(text, cast[slot], model)
        except UnicodeEncodeError:
            raise ValueError("Line text or direction contains invalid Unicode.") from None
        lines.append(Line(slot, text, cast[slot], key))
    return lines


def _config() -> tuple[bool, int, str]:
    enabled = os.environ.get("STUDIO_GEMINI_TTS_ENABLED", "0")
    budget = os.environ.get("STUDIO_GEMINI_TTS_DAILY_LIMIT", "0")
    model = os.environ.get("STUDIO_GEMINI_TTS_MODEL", tts.MODEL)
    if enabled not in {"0", "1"}:
        raise ValueError("STUDIO_GEMINI_TTS_ENABLED must be 0 or 1.")
    if not re.fullmatch(r"[0-9]{1,3}", budget) or int(budget) > 500:
        raise ValueError("Speech budget must be an integer from 0 to 500.")
    if not tts.MODEL_RE.fullmatch(model):
        raise ValueError("A Gemini speech model ID is required.")
    return enabled == "1", int(budget), model


def _write_json(path: Path, payload: dict):
    # Write a complete file before replacing the previous snapshot; no paths are script-controlled.
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


def _print(payload: dict, *, compact: bool = False):
    # ASCII-escaped JSON works in the Windows terminal and for OpenClaw callers.
    print(json.dumps(payload, indent=None if compact else 2))


def _generate(args, lines, ledger, model, enabled, budget, plan):
    if plan["blocked_unique"]:
        raise tts.OutcomeUnknown("A previous attempt is unresolved or rejected. Review the ledger before proceeding; no retry issued.")
    if new := plan["new_requests"]:
        if not args.allow_network or args.max_new_requests is None:
            raise tts.SpeechError("No cached take for every line. Live speech requires --allow-network and --max-new-requests.")
        if not enabled or not plan["key_configured"]:
            raise tts.SpeechError("Owner enable and GEMINI_API_KEY are required in the local process environment.")
        if new > args.max_new_requests or new > plan["remaining_today_utc"]:
            raise tts.SpeechError("This batch exceeds the explicit run cap or remaining daily request budget.")
    speech = tts.Speech(ledger, enabled=enabled, daily_limit=budget, model=model, transport=tts.send_json)
    target = content_dir(data_root(), "voice", "exports")
    target.mkdir(parents=True, exist_ok=True, mode=0o700)
    batch = Path(tempfile.mkdtemp(prefix="dialogue-", dir=target))
    manifest = {"schema_version": 1, "provider": "gemini", "model": model, "media_role": "dialogue",
                "state": "incomplete", "takes": []}
    _write_json(batch / "manifest.json", manifest)
    allowed_keys = plan["new_keys"] if args.allow_network else set()
    for index, line in enumerate(lines, 1):
        # Only cache misses approved by this run's snapshot can make a network request.
        take = speech.synthesize(line.text, line.casting, allow_network=line.key in allowed_keys)
        wav = f"line-{index:03}.wav"
        with (batch / wav).open("xb") as dest:
            dest.write(take.editing_wav)
        manifest["takes"].append({"line": index, "slot": line.slot, "file": wav, "cached": take.cached,
                                  "sha256": hashlib.sha256(take.editing_wav).hexdigest(),
                                  "sample_rate": 48000, "source_sample_rate": take.original_sample_rate,
                                  "duration_seconds": round(take.duration_seconds, 6)})
        _write_json(batch / "manifest.json", manifest)
    manifest["state"] = "complete"
    _write_json(batch / "manifest.json", manifest)
    _print({"manifest": str(batch / "manifest.json"), "takes": len(lines),
            "new_requests": sum(not take["cached"] for take in manifest["takes"])}, compact=args.json)
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="studio.cmd voice")
    sub = parser.add_subparsers(dest="action", required=True)
    for action in ("plan", "generate"):
        cmd = sub.add_parser(action)
        cmd.add_argument("script", type=Path)
        cmd.add_argument("--json", action="store_true", help="print compact JSON")
        if action == "generate":
            cmd.add_argument("--allow-network", action="store_true",
                             help="explicitly approve sending uncached lines to Gemini in this run")
            cmd.add_argument("--max-new-requests", type=int, help="explicit per-run cap for live requests")
    args = parser.parse_args(argv)
    if args.action == "generate" and args.max_new_requests is not None and not 0 <= args.max_new_requests <= MAX_LINES:
        parser.error(f"--max-new-requests must be 0–{MAX_LINES}")
    try:
        enabled, budget, model = _config()
        lines = _load(args.script, model)
        ledger = content_dir(data_root(), *LEDGER_SEGMENTS)
        keys = {line.key for line in lines}
        states, used = tts.Speech.inspect_ledger(ledger, keys)
        new_keys = keys - states.keys()
        plan = {
            "provider": "gemini", "model": model, "owner_enabled": enabled,
            "key_configured": bool(os.environ.get("GEMINI_API_KEY")),
            "daily_limit_utc": budget, "used_today_utc": used, "remaining_today_utc": max(0, budget - used),
            "new_requests": len(new_keys), "blocked_unique": sum(status != "succeeded" for status in states.values()),
        }
        if args.action == "plan":
            seen = set()
            plan["lines"] = []
            for index, line in enumerate(lines, 1):
                status = states.get(line.key, "shared-new" if line.key in seen else "new")
                plan["lines"].append({"line": index, "slot": line.slot, "characters": len(line.text), "status": status})
                seen.add(line.key)
            _print(plan, compact=args.json)
            return 0
        return _generate(args, lines, ledger, model, enabled, budget, {**plan, "new_keys": new_keys})
    except (Problem, OSError, sqlite3.Error, RuntimeError, ValueError) as exc:
        if isinstance(exc, (tts.SpeechError, ValueError)):
            message = str(exc)
        else:
            message = "Cannot complete this voice operation. Check the local voice data folder and files."
        print(json.dumps({"error": message}) if args.json else message, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
