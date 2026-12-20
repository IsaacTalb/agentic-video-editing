"""Four bundled synthetic speech takes. No runtime synthesis or paid service."""
from array import array
from base64 import b85decode
from functools import lru_cache
from hashlib import sha256
import sys
from zlib import decompress

from .demo_voice_data import VOICE_FIXTURES


def _linear_sample(code):
    flip = (~code) & 255
    magnitude = (((flip & 15) << 3) + 132) << ((flip >> 4) & 7)
    return (132-magnitude) if flip & 128 else (magnitude-132)


@lru_cache(maxsize=4)
def _clip(key: tuple[int, str]) -> bytes:
    _, digest, payload = VOICE_FIXTURES[key]
    fixture = decompress(b85decode(payload))
    if not 0 < len(fixture) <= 24_000 or sha256(fixture).hexdigest() != digest:
        raise ValueError("The stock voice fixture failed its integrity check.")
    samples = [_linear_sample(code) for code in fixture]
    out = array("h")
    for i, start in enumerate(samples):
        end = samples[i+1] if i+1 < len(samples) else 0
        out.extend((start, round((3*start+end)/4), round((start+end)/2), round((start+3*end)/4)))
    if sys.byteorder != "little":
        out.byteswap()
    return out.tobytes()


def bundled_line_pcm(text: str, voice_slot: int) -> bytes | None:
    """Return little-endian signed 16-bit mono PCM at 48 kHz for exact matches."""
    key = (voice_slot, text)
    return _clip(key) if key in VOICE_FIXTURES else None
