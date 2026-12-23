"""Generate original transition accents with no external dependencies."""
import argparse
import json
import math
import random
import struct
import sys
import wave
from dataclasses import asdict, dataclass
from pathlib import Path

SAMPLE_RATE = 48_000
PEAK_DBFS = -8.0
TAU = 2 * math.pi


@dataclass(frozen=True)
class Sound:
    name: str
    duration: float
    anchor: float
    usage: str
    seed: int


SOUNDS = {
    item.name: item for item in (
        Sound("soft-click", 0.16, 0.006, "Button, UI overlay, caption reveal", 121),
        Sound("air-swish", 0.48, 0.25, "Motion cut; start before the cut", 223),
        Sound("low-impact", 0.70, 0.012, "Payoff or logo hit; avoid over speech", 327),
        Sound("short-riser", 1.60, 1.50, "Build into a reveal; start well before it", 429),
        Sound("slice", 0.32, 0.11, "Fast blade cut", 511),
        Sound("broken", 0.56, 0.01, "Dry crack and descending debris", 512),
        Sound("pieces", 0.82, 0.01, "Small fragments scattering", 513),
        Sound("happy", 0.75, 0.01, "Bright major lift", 601),
        Sound("sad", 1.35, 0.01, "Falling minor sigh", 602),
        Sound("enjoy", 0.94, 0.01, "Playful bounce", 603),
        Sound("excite", 0.87, 0.01, "Quick ascending run", 604),
        Sound("wonder", 1.52, 0.01, "Floating bell reveal", 605),
    )
}


CHIMES = {
    "happy": (523, 659, 784),
    "sad": (392, 311, 262),
    "enjoy": (440, 659, 554, 880),
    "excite": (330, 440, 554, 659, 880, 1109),
    "wonder": (523, 784, 1175, 1568),
}


def synthesize(sound: Sound) -> bytes:
    """Return faded, peak-limited PCM16LE mono frames."""
    rng = random.Random(sound.seed)
    low = 0.0
    mid = 0.0
    frames = []
    for index in range(round(sound.duration * SAMPLE_RATE)):
        t = index / SAMPLE_RATE
        d = max(0.0, t - sound.anchor)
        white = rng.uniform(-1, 1)
        low += 0.08 * (white - low)
        mid += 0.32 * (white - mid)
        air = mid - low
        if sound.name == "soft-click":
            amp = 0.0 if t < sound.anchor else math.exp(-d * 64)
            signal = amp * (0.7 * math.sin(TAU * 870 * d) + 0.18 * white)
        elif sound.name == "air-swish":
            amp = math.exp(-((t - sound.anchor) / 0.11) ** 2)
            signal = amp * (0.9 * air + 0.07 * math.sin(TAU * (220 * t + 1000 * t * t)))
        elif sound.name == "low-impact":
            amp = 0.0 if t < sound.anchor else math.exp(-d * 7)
            phase = 48 * d + 2.8 * (1 - math.exp(-d * 17))
            signal = amp * (0.82 * math.sin(TAU * phase) + 0.18 * air * math.exp(-d * 75))
        elif sound.name == "slice":
            signal = math.exp(-((t - sound.anchor) / 0.045) ** 2) * (
                white - mid + 0.25 * math.sin(TAU * (3000 * t - 6400 * t * t)))
        elif sound.name in ("broken", "pieces"):
            crack = sound.name == "broken"
            signal = 0.0
            for n, delay in enumerate((0, .019, .048, .095, .17, .28, .43, .60)):
                age = t - sound.anchor - delay * (.55 if crack else 1)
                if age >= 0:
                    freq = (390 if crack else 2300) * (1 + (n * 7 % 5) / 4)
                    signal += math.exp(-age * (50 if crack else 25)) / (1 + n * .22) * (
                        (white if crack else air) + .45 * math.sin(TAU * freq * age))
        elif sound.name in CHIMES:
            notes = CHIMES[sound.name]
            signal = 0.0
            for n, freq in enumerate(notes):
                age = t - sound.anchor - n * .7 * sound.duration / len(notes)
                if age >= 0:
                    phase = TAU * freq * age
                    signal += min(1, age * 180) * math.exp(-6 * age / sound.duration) * (
                        math.sin(phase) + .24 * math.sin(2.01 * phase))
        else:
            amp = min(t / sound.anchor, 1) ** 2 * math.exp(-d * 32)
            phase = 180 * t + 210 * t * t
            signal = amp * (0.38 * air + 0.14 * math.sin(TAU * phase) + 0.035 * math.sin(TAU * 2 * phase))
        envelope = min(1.0, t / 0.004, (sound.duration - (index + 1) / SAMPLE_RATE) / 0.025)
        frames.append(signal * max(0.0, envelope))
    scale = 32_767 * 10 ** (PEAK_DBFS / 20) / max(map(abs, frames))
    return struct.pack(f"<{len(frames)}h", *(round(value * scale) for value in frames))


def describe(sound: Sound) -> dict:
    record = asdict(sound)
    record.update(
        file=f"{sound.name}.wav",
        sample_rate=SAMPLE_RATE,
        channels=1,
        pcm_bits=16,
        peak_dbfs=PEAK_DBFS,
        provenance="Original procedural synthesis; no samples, downloads, or uploads.",
    )
    return record


def export(sounds: list[Sound], out_dir: Path, manifest: bool) -> list[dict]:
    out_dir.mkdir(parents=True, exist_ok=True)
    records = [describe(sound) for sound in sounds]
    targets = [out_dir / record["file"] for record in records]
    if manifest:
        targets.append(out_dir / "sfx-manifest.json")
    for target in targets:
        if target.exists() or target.is_symlink():
            raise FileExistsError(f"Refusing to overwrite {target}")
    created = []
    try:
        for sound, target in zip(sounds, targets):
            pcm = synthesize(sound)
            with target.open("xb") as raw:
                created.append(target)
                with wave.open(raw, "wb") as wav:
                    wav.setparams((1, 2, SAMPLE_RATE, 0, "NONE", "not compressed"))
                    wav.writeframes(pcm)
        if manifest:
            with targets[-1].open("x", encoding="utf-8") as file:
                created.append(targets[-1])
                json.dump({"schema_version": 1, "sounds": records}, file, indent=2)
                file.write("\n")
    except BaseException:
        for target in created:
            target.unlink(missing_ok=True)
        raise
    return records


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="studio sfx", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    list_parser = sub.add_parser("list", help="List sounds, durations and cut anchors")
    single = sub.add_parser("generate", help="Generate a single transition WAV")
    single.add_argument("--preset", choices=SOUNDS, required=True)
    pack = sub.add_parser("pack", help="Generate the full audition pack and manifest")
    for command in (single, pack):
        command.add_argument("--out-dir", type=Path, required=True)
    for command in (list_parser, single, pack):
        command.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    sounds = [SOUNDS[args.preset]] if args.command == "generate" else list(SOUNDS.values())
    try:
        if args.command == "list":
            records = [describe(sound) for sound in sounds]
        else:
            records = export(sounds, args.out_dir, args.command == "pack")
    except OSError as error:
        print(f"sfx: {error}", file=sys.stderr)
        return 1
    result = {"sounds": records}
    if args.command != "list":
        result["out_dir"] = str(args.out_dir.resolve())
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        if "out_dir" in result:
            print(f"Wrote to {result['out_dir']}")
        for record in records:
            print(f"{record['name']}: {record['duration']:.2f}s, cut at {record['anchor']:.3f}s - {record['usage']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
