"""Format checks shared by local media ingestion and project portability."""
import json
import struct

from .store import Problem


def media_signature(head: bytes, ext: str, total: int):
    if ext == ".glb":
        if len(head) < 20 or head[:4] != b"glTF":
            return False
        version, declared, length, kind = struct.unpack_from("<IIII", head, 4)
        if version != 2 or declared != total or kind != 0x4E4F534A or length > len(head) - 20:
            return False
        try:
            data = json.loads(head[20:20 + length])
            return (isinstance(data, dict) and all(
                isinstance(entry, dict) and ("uri" not in entry or (
                    isinstance(entry["uri"], str) and entry["uri"].startswith("data:")
                ))
                for key in ("images", "buffers")
                for entry in data.get(key, [])
            ) and not data.get("extensionsRequired"))
        except (ValueError, TypeError, RecursionError):
            return False
    if ext in {".vtt", ".srt"}:
        try:
            decoded = head[: min(total, 65536)].decode("utf-8-sig", errors="ignore")
            return ("-->" in decoded or decoded.startswith("WEBVTT")) and "\x00" not in decoded
        except UnicodeError:
            return False
    return {
        ".webm": head.startswith(bytes.fromhex("1a45dfa3")),
        ".mp4": head[4:8] == b"ftyp",
        ".mov": head[4:8] in {b"ftyp", b"moov", b"wide", b"mdat"},
        ".wav": head[:4] in {b"RIFF", b"RF64"} and head[8:12] == b"WAVE",
        ".mp3": head.startswith(b"ID3") or (len(head) > 1 and head[0] == 255 and head[1] & 0xE0 == 0xE0),
        ".ogg": head.startswith(b"OggS"),
        ".flac": head.startswith(b"fLaC"),
        ".png": head.startswith(bytes.fromhex("89504e470d0a1a0a")),
        ".jpg": head.startswith(bytes.fromhex("ffd8ff")),
        ".jpeg": head.startswith(bytes.fromhex("ffd8ff")),
        ".webp": head.startswith(b"RIFF") and head[8:12] == b"WEBP",
    }.get(ext, False)


def validate_native(path, size):
    with path.open("rb") as file:
        head = file.read(16)
        if len(head) != 16 or head[:12] != b"OREELPACK01\n":
            raise Problem(415, "The file is not an OpenReel package.")
        metadata_bytes = struct.unpack_from("<I", head, 12)[0]
        if not 2 <= metadata_bytes <= min(size - 16, 32 * 1024 * 1024):
            raise Problem(415, "The OpenReel package metadata size is invalid.")
        try:
            if not isinstance(json.loads(file.read(metadata_bytes).decode("utf-8")), dict):
                raise ValueError()
        except (UnicodeError, ValueError, RecursionError):
            raise Problem(415, "The OpenReel package metadata is not valid UTF-8 JSON.") from None
