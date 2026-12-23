"""Offline 3D shot renderer. Never calls a speech provider or executes shot text."""
import argparse
import base64
import hashlib
import json
import math
import os
import subprocess
import tempfile
import wave
from array import array
from pathlib import Path

from integrations.audio.cli import SAMPLE_RATE as RATE, SOUNDS, synthesize

ROOT = Path(__file__).resolve().parents[2]
THREE = ROOT / "apps/studio/node_modules/three"
FPS = 30
STEP = RATE // FPS


def load(path):
    if path.stat().st_size > 200_000:
        raise ValueError("Oversized JSON")
    return json.loads(path.read_text(encoding="utf-8-sig"))


def dialogue(path, count):
    manifest = load(path)
    takes = manifest.get("takes", [])
    if manifest.get("state") != "complete" or len(takes) != count:
        raise ValueError("Need one complete dialogue take per shot")
    for i, take in enumerate(takes, 1):
        name = f"line-{i:03}.wav"
        source = path.parent / name
        if take["line"] != i or take["file"] != name or source.is_symlink():
            raise ValueError("Invalid take order or path")
        with wave.open(str(source), "rb") as wav:
            n = wav.getnframes()
            if wav.getparams()[:3] != (1, 2, RATE) or not RATE // 4 <= n <= 30 * RATE:
                raise ValueError("Expected 0.25–30s mono 48k PCM16")
            data = wav.readframes(n)
            if len(data) != 2*n or not math.isclose(take["duration_seconds"], n/RATE, abs_tol=.000001):
                raise ValueError("Incomplete or mismatched take")
            if "sha256" in take and hashlib.sha256(source.read_bytes()).hexdigest() != take["sha256"]:
                raise ValueError("Take changed after export")
            samples = array("h", data)
            if max(map(abs, samples)) < 32:
                raise ValueError("Silent dialogue take")
            yield samples


def cue_sample(item):
    first = math.ceil(item["start"]/STEP)
    last = (item["end"] - 1)//STEP
    return STEP * round(first + item["beat"].get("hit", 0) * (last - first))


def plan(shots, manifest=None):
    if not isinstance(shots, list) or not 1 <= len(shots) <= 40:
        raise ValueError("Expected 1–40 shots")
    takes = dialogue(manifest, len(shots)) if manifest else None
    mix = array("h")
    timeline = []
    for shot in shots:
        if shot["scene"] not in ("solid", "explode", "orbit", "assemble"):
            raise ValueError("Unknown scene")
        for key in ("title", "caption"):
            if not isinstance(shot[key], str) or not shot[key].strip() or len(shot[key]) > 100:
                raise ValueError("Use short titles and captions")
        if shot.get("sfx") is not None and shot["sfx"] not in SOUNDS:
            raise ValueError("Unknown SFX")
        if not 0 <= shot.get("hit", 0) < 1 or not .25 <= shot["seconds"] <= 30:
            raise ValueError("Invalid cue or shot length")
        start = len(mix)
        mix.extend(next(takes) if takes else array("h", [0]) * round(RATE * shot["seconds"]))
        if len(mix) > 120 * RATE:
            raise ValueError("Maximum duration is 120s")
        timeline.append(dict(beat=shot, start=start, end=len(mix), voiced=bool(manifest)))
    # Leave headroom for overlapping accents. Final loudness is set in FFmpeg.
    if manifest and any(item["beat"].get("sfx") for item in timeline):
        mix = array("h", (round(sample * .75) for sample in mix))
    bank = {}
    for item in timeline:
        shot = item["beat"]
        if not shot.get("sfx"):
            continue
        sound = SOUNDS[shot["sfx"]]
        if sound.name not in bank:
            bank[sound.name] = array("h", synthesize(sound))
        offset = cue_sample(item) - round(sound.anchor*RATE)
        for j, sample in enumerate(bank[sound.name], offset):
            if 0 <= j < len(mix):
                gain = .18 if manifest else .8
                mix[j] = min(32767, max(-32768, mix[j] + round(gain*sample)))
    return timeline, mix


def capture(timeline, folder, mode):
    from playwright.sync_api import sync_playwright

    modules = {"scene.js": Path(__file__).with_name("scene.js"),
               "three.module.js": THREE / "build/three.module.js",
               "three.core.js": THREE / "build/three.core.js",
               "RoundedBoxGeometry.js": THREE / "examples/jsm/geometries/RoundedBoxGeometry.js"}
    origin = "http://127.0.0.1/"
    html = """<script type="importmap">{"imports":{"three":"./three.module.js"}}</script>
              <script type="module" src="./scene.js"></script>"""

    def serve(route):
        url = route.request.url
        if url == origin:
            route.fulfill(body=html, content_type="text/html")
        elif url.startswith(origin) and url[len(origin):] in modules:
            route.fulfill(path=modules[url[len(origin):]], content_type="text/javascript")
        else:
            route.abort()

    args = [] if mode == "auto" else ["--use-angle=" + mode]
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.getenv("AVE_TEST_CHROMIUM"), args=args)
        page = browser.new_page(service_workers="block")
        page.route("**/*", serve)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(origin)
        page.wait_for_function("typeof window.draw === 'function'", timeout=15000)
        gpu = page.evaluate("window.gpu")
        print("WebGL:", gpu, flush=True)

        def draw(index, sample):
            item = timeline[index]
            u = (sample - item["start"]) / (item["end"] - item["start"])
            data = page.evaluate("params => window.draw(params)", dict(
                beat=item["beat"], index=index, count=len(timeline), t=sample/RATE, u=u))
            if errors:
                raise ValueError(errors[0])
            return base64.b64decode(data)

        # Exercise every caption and a backwards seek before the expensive pass.
        seeks = {}
        for i in reversed(range(len(timeline))):
            start = math.ceil(timeline[i]["start"]/STEP) * STEP
            seeks[start] = hashlib.sha256(draw(i, start)).digest()
        index = 0
        for frame, sample in enumerate(range(0, timeline[-1]["end"], STEP)):
            if sample >= timeline[index]["end"]:
                index += 1
            image = draw(index, sample)
            if sample in seeks and hashlib.sha256(image).digest() != seeks[sample]:
                raise ValueError("Non-repeatable seek")
            (folder / f"{frame:05}.jpg").write_bytes(image)
        browser.close()
    return gpu


def ffmpeg(*args):
    return subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-n", *args],
                          check=True, timeout=300, stdout=subprocess.PIPE).stdout


def check_motion(segment):
    if any(sum(v > 40 for v in img) < len(img)*.02 for img in segment):
        raise ValueError("Dark frame")
    changes = [sum(abs(a-b) for a,b in zip(prev, img))/len(img)
               for prev, img in zip(segment, segment[1:])]
    if not changes or sum(value > .65 for value in changes) < len(changes)*.65:
        raise ValueError("Insufficient motion")
    return round(sum(changes)/len(changes), 3)


def verify(movie, timeline, frames):
    raw = subprocess.check_output(["ffprobe", "-v", "error", "-show_streams", "-of", "json", movie], timeout=30)
    video, audio = json.loads(raw)["streams"]
    if (video["codec_name"], video["width"], video["height"], video["pix_fmt"],
        video["avg_frame_rate"], int(video["nb_frames"]), audio["codec_name"]) != (
            "h264", 1080, 1920, "yuv420p", "30/1", frames, "aac"):
        raise ValueError("Unexpected export format")
    if (any(abs(float(s["start_time"])) > 1/FPS for s in (video, audio))
            or abs(float(audio["duration"]) - timeline[-1]["end"]/RATE) > .05):
        raise ValueError("Audio length mismatch")
    pcm = array("h", ffmpeg("-i", movie, "-vn", "-ac", "1", "-ar", "48000", "-f", "s16le", "-"))
    for item in timeline:
        if item.get("voiced") and max(map(abs, pcm[item["start"]:item["end"]]), default=0) < 32:
            raise ValueError("Silent exported shot")
    # Decode the moving subject, excluding title/captions/progress.
    pixels = ffmpeg("-i", movie, "-vf", "crop=840:840:120:540,scale=48:48,format=gray",
                    "-f", "rawvideo", "-")
    size = 48*48
    images = [pixels[i:i+size] for i in range(0, len(pixels), size)]
    if len(images) != frames or any(max(img) < 40 for img in images):
        raise ValueError("Missing or dark frames")
    motion = []
    for item in timeline:
        segment = images[math.ceil(item["start"]/STEP):math.ceil(item["end"]/STEP)]
        motion.append(check_motion(segment))
    return motion


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("shots", type=Path)
    parser.add_argument("output", type=Path, help="New output directory")
    parser.add_argument("--dialogue", type=Path, help="Reviewed voice export manifest.json")
    parser.add_argument("--angle", choices=["auto", "d3d11", "swiftshader"], default="auto")
    args = parser.parse_args()
    timeline, mix = plan(load(args.shots), args.dialogue)
    frames = math.ceil(len(mix)/STEP)
    args.output.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(dir=args.output) as tmp:
        work = Path(tmp)
        with wave.open(str(work / "mix.wav"), "wb") as wav:
            wav.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
            wav.writeframes(mix.tobytes())
        gpu = capture(timeline, work, args.angle)
        movie = work / "short.mp4"
        ffmpeg("-framerate", "30", "-i", work / "%05d.jpg", "-i", work / "mix.wav",
               "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
               "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
               "-c:v", "libx264", "-profile:v", "high", "-crf", "17",
               "-af", "alimiter=limit=0.22:attack=5:release=60:latency=1,"
               f"loudnorm=I=-14:TP=-1.5:LRA=9,aresample=48000,apad,atrim=end_sample={len(mix)}",
               "-ar", "48000", "-c:a", "aac", "-b:a", "192k",
               "-movflags", "+faststart", movie)
        motion = verify(movie, timeline, frames)
        picks = [str((b["start"]+b["end"])//(2*STEP)) for b in timeline]
        select = "+".join("eq(n\\," + p + ")" for p in picks)
        ffmpeg("-i", movie, "-vf", f"select={select},scale=270:480,tile=4x{math.ceil(len(picks)/4)}",
               "-frames:v", "1", args.output / "sheet.jpg")
        report = dict(renderer=gpu, frames=frames, fps=FPS, sample_rate=RATE, motion=motion,
                      dialogue=bool(args.dialogue), shots=timeline)
        (args.output / "qa.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf8")
        movie.rename(args.output / "short.mp4")
        print(args.output / "short.mp4", frames, motion)


if __name__ == "__main__":
    main()
