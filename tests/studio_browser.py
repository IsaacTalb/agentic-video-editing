"""Optional Playwright acceptance check against an isolated, real local studio.

From the repository root after building apps/studio/dist:
  python -m pip install playwright
  python -m playwright install chromium
  python tests/studio_browser.py

Set AVE_TEST_CHROMIUM to use a specific local Chromium executable.
Set AVE_SCREENSHOTS to write demo-only screenshots to a directory.
Set AVE_TEST_ONLY=planner to run only the stubbed model proposal flow.
Set AVE_TEST_SCULTA_GLB to a generated GLB to exercise 3D capture and decode.
Optional AVE_TEST_TURNTABLE_OUTPUT must name a new directory for the demo clip.
Set AVE_TEST_ONLY=character to generate and exercise the original skinned-wave fixture.
Set AVE_TEST_ONLY=stickman to render a Director project made in the browser.
"""
from pathlib import Path
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen
import wave

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def check_planner(page, origin):
    # Only the local-model transport is stubbed. The test must still
    # persist projects through the real application on explicit create.
    episode = json.loads((ROOT / "examples" / "space.json").read_text(encoding="utf8"))
    episode["title"] = "Uncommitted planner proposal"
    page.route("**/api/local-models", lambda route: route.fulfill(
        json={"enabled": True, "status": "ready", "models": ["fixture-local-model"]}))
    def local_generation(route):
        assert route.request.post_data_json == {"model": "fixture-local-model", "idea": "Make one quiet short"}
        route.fulfill(json={"episode": episode})
    page.route("**/api/proposals", local_generation)
    page.goto(origin)
    page.get_by_text("Draft from an idea", exact=False).click()
    page.get_by_role("button", name="Check local models").click()
    expect(page.get_by_label("Local model")).to_have_value("fixture-local-model")
    page.get_by_label("Video idea").fill("Make one quiet short")
    page.get_by_role("button", name="Generate proposal").click()
    editor = page.get_by_label("Review episode JSON")
    expect(editor).to_be_visible()
    expect(page.get_by_role("button",name="Uncommitted planner proposal",exact=False)).to_have_count(0)
    edited = dict(episode, title="Reviewed planner project")
    editor.fill(json.dumps(edited, ensure_ascii=False))
    page.get_by_role("button", name="Create project from proposal").click()
    expect(page.get_by_role("heading", name="Script", exact=True)).to_be_visible()
    expect(page.get_by_label("Project title")).to_have_value("Reviewed planner project")
    print("Local planner UI acceptance passed: model discovery, stubbed generation, review/edit, explicit persistence.")


def verify_turntable(page, folder):
    # The media is rendered in the real viewer and downloaded with a browser click.
    button = page.get_by_role("button", name="Make turntable clip", exact=True)
    expect(button).to_be_enabled()
    button.click()
    expect(page.get_by_role("button", name="Cancel recording", exact=True)).to_be_visible()
    page.get_by_role("button", name="Cancel recording", exact=True).click()
    expect(page.get_by_text("Recording canceled.", exact=True)).to_be_visible()
    expect(page.get_by_role("link", name="Download turntable", exact=False)).to_have_count(0)
    expect(button).to_be_enabled()
    button.click()
    download = page.get_by_role("link", name="Download turntable", exact=False)
    try:
        expect(download).to_be_visible(timeout=185000)
    except AssertionError as exc:
        detail = page.locator(".model").inner_text()
        raise AssertionError(f"Turntable did not produce a download: {detail}") from exc
    with page.expect_download() as capture:
        download.click()
    artifact = capture.value
    assert artifact.suggested_filename == "turntable.webm"
    file = folder / artifact.suggested_filename
    artifact.save_as(file)
    probe = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-count_frames", "-show_streams", "-show_format", "-of", "json", str(file)
    ]))
    assert len(probe["streams"]) == 1, probe
    video = probe["streams"][0]
    assert (video["width"], video["height"]) == (720, 1280), video
    assert int(video["nb_read_frames"]) == 48, video
    end = float(probe["format"]["duration"])
    assert abs(end - 2) < 1 / 24 + .002, probe
    # framemd5 decodes all frames. Distinct, separated frames prove the prop moved.
    frame_data = subprocess.check_output([
        "ffmpeg", "-v", "error", "-xerror", "-i", str(file), "-vsync", "0", "-f", "framemd5", "-"
    ], text=True)
    hashes = [row.rsplit(",", 1)[-1].strip() for row in frame_data.splitlines() if row and not row.startswith("#")]
    assert len(hashes) == int(video["nb_read_frames"]) and len(set(hashes)) >= 30
    samples = subprocess.check_output([
        "ffmpeg", "-v", "error", "-xerror", "-i", str(file), "-vf",
        r"select=eq(n\,6)+eq(n\,18),scale=36:64", "-vsync", "0",
        "-frames:v", "2", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"
    ])
    stride = 36 * 64 * 3
    assert len(samples) == stride * 2
    first, second = samples[:stride], samples[stride:]
    assert sum(abs(x-y) > 35 for x, y in zip(first, second)) >= 60, "The clip appears static or empty."
    if output := os.environ.get("AVE_TEST_TURNTABLE_OUTPUT"):
        destination = Path(output)
        destination.mkdir(parents=True, exist_ok=False)
        shutil.copyfile(file, destination / artifact.suggested_filename)
    print(f"Turntable: {video['codec_name']} {video['width']}x{video['height']}, {len(hashes)} decoded frames, {end:.3f} s.")



def check_character(page, origin, folder):
    source = folder / "original-host-wave.glb"
    subprocess.run([sys.executable, str(ROOT / "tests/fixtures/make_wave_fixture.py"), str(source)], check=True)
    page.goto(origin)
    page.get_by_role("button", name="Media", exact=True).click()
    page.locator("input[type=file]").set_input_files(source)
    page.get_by_role("button", name=source.name, exact=False).click()
    expect(page.get_by_label("Embedded animation")).to_have_value("0", timeout=25000)
    expect(page.get_by_label("Embedded animation").locator("option")).to_have_text("Wave")
    page.get_by_role("button", name="Play animation").click()
    expect(page.get_by_role("button", name="Stop animation")).to_have_attribute("aria-pressed", "true")
    page.get_by_role("button", name="Stop animation").click()
    page.get_by_role("button", name="Make animation clip").click()
    link = page.get_by_role("link", name="Download animation WebM")
    try:
        expect(link).to_be_visible(timeout=185000)
    except AssertionError as exc:
        raise AssertionError("Animation clip missing: " + page.locator(".model").inner_text()) from exc
    with page.expect_download() as capture:
        link.click()
    file = folder / "original-host-wave.webm"
    capture.value.save_as(file)
    report = json.loads(subprocess.check_output(["ffprobe","-v","error","-count_frames",
        "-show_streams","-show_format","-of","json",str(file)]))
    [video] = report["streams"]
    assert (video["codec_name"],video["width"],video["height"],int(video["nb_read_frames"])) == ("vp8",720,1280,72), report
    assert abs(float(report["format"]["duration"])-3) < .045, report
    frames = subprocess.check_output(["ffmpeg","-v","error","-xerror","-i",str(file),"-vsync","0","-f","framemd5","-"],text=True)
    hashes = [line.rsplit(",",1)[-1].strip() for line in frames.splitlines() if line and not line.startswith("#")]
    assert len(hashes) == 72 and len(set(hashes)) >= 20
    if output := os.environ.get("AVE_TEST_CHARACTER_OUTPUT"):
        dest = Path(output)
        dest.mkdir(parents=True,exist_ok=False)
        shutil.copyfile(file,dest / file.name)
    print(f"Original skinned GLB: Wave exported 72 portrait frames; {report['format']['duration']}s; full decode and motion passed.")


def check_stickman(page, origin):
    page.goto(origin)
    panel = page.get_by_role("region", name="Stickman Director")
    panel.get_by_text("Create from script", exact=True).click()
    panel.get_by_label("Stickman title").fill("Director browser proof")
    panel.get_by_label("Animation style").select_option("stickman-neon")
    panel.get_by_label("Stickman script").fill("Start here.\nNow you see it.")
    panel.get_by_role("button", name="Create stickman storyboard").click()
    expect(page.get_by_label("Project title")).to_have_value("Director browser proof")
    expect(page.get_by_label("Line 1", exact=True)).to_have_value("Start here.")
    page.get_by_role("button", name="Render draft", exact=True).click()
    expect(page.get_by_role("link", name="Review MP4")).to_be_visible(timeout=120000)
    with page.expect_download() as download:
        page.get_by_role("link", name="captions.vtt", exact=True).click()
    cues=Path(download.value.path()).read_text(encoding="utf-8")
    assert "Start here." in cues and "Now you see it." in cues
    print("Stickman Director: submitted Neon script in Studio; queued draft and decoded caption file passed.")


def run():
    with tempfile.TemporaryDirectory(prefix="AVE browser smoke ") as scratch:
        data = Path(scratch)
        audio = data / "Test Bell.wav"
        with wave.open(str(audio), "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(48000)
            wav.writeframes(bytes(48000 // 4 * 2))
        with socket.socket() as socket_test:
            socket_test.bind(("127.0.0.1", 0))
            port = socket_test.getsockname()[1]
        origin = f"http://127.0.0.1:{port}"
        env = {**os.environ, "STUDIO_DATA_ROOT": str(data / "Workspace 資料"), "STUDIO_PORT": str(port)}
        argv = [sys.executable, "-m", "uvicorn", "apps.api.main:app", "--host", "127.0.0.1", "--port", str(port)]
        server = subprocess.Popen(argv, env=env, cwd=ROOT, stdout=subprocess.DEVNULL)
        try:
            for _ in range(100):
                if server.poll() is not None:
                    raise RuntimeError("Studio server exited before browser test.")
                try:
                    with urlopen(origin + "/health", timeout=0.5) as health:
                        assert health.status == 200
                    break
                except OSError:
                    time.sleep(0.1)
            with sync_playwright() as playwright:
                launch: dict = {"headless": True}
                if executable := os.environ.get("AVE_TEST_CHROMIUM"):
                    launch["executable_path"] = executable
                prop = os.environ.get("AVE_TEST_SCULTA_GLB")
                mode = os.environ.get("AVE_TEST_ONLY")
                if prop or mode == "character":
                    launch["args"] = ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"]
                browser = playwright.chromium.launch(**launch)
                page = browser.new_page(viewport={"width": 1366, "height": 768})
                expect.set_options(timeout=10000)
                if mode == "character":
                    check_character(page,origin,data)
                    browser.close()
                    return
                if mode == "stickman":
                    check_stickman(page,origin)
                    browser.close()
                    return
                if prop:
                    page.goto(origin)
                    page.get_by_role("button", name="Media", exact=True).click()
                    source = Path(prop)
                    page.locator("input[type=file]").set_input_files(source)
                    asset = page.get_by_role("button", name=source.name, exact=False)
                    expect(asset).to_be_visible()
                    asset.click()
                    expect(page.get_by_role("button", name="Fit / reset view", exact=True)).to_be_enabled(timeout=20000)
                    expect(page.locator(".model-canvas canvas")).to_have_count(1)
                    page.get_by_role("button", name="Turntable", exact=True).click()
                    end_preview=page.get_by_role("button", name="Stop turntable", exact=True)
                    expect(end_preview).to_be_visible()
                    end_preview.click()
                    verify_turntable(page, data)
                    print("Sculta GLB browser acceptance: import, interactive WebGL preview and turntable.")
                    browser.close()
                    return
                if os.environ.get("AVE_TEST_ONLY") == "planner":
                    check_planner(page, origin)
                    browser.close()
                    return
                page.goto(origin)
                expect(page.get_by_role("heading", name="Projects", exact=True)).to_be_visible()
                expect(page.get_by_role("heading", name="A Little Space")).to_be_visible()
                page.get_by_role("button", name="Open editable example").click()
                expect(page.get_by_label("Line 1", exact=True)).to_have_value("You said you needed space.")
                expect(page.get_by_role("heading", name="Script", exact=True)).to_be_visible()
                if os.environ.get("AVE_TEST_ONLY") == "example":
                    print("Example acceptance passed: project card opened a real editable project.")
                    browser.close()
                    return
                page.goto(origin)
                page.get_by_role("button", name="New project").click()
                page.get_by_label("Project title", exact=True).fill("Rooftop demo · စမ်းသပ်မှု")
                page.get_by_role("button", name="Create project").click()
                expect(page.get_by_role("heading", name="Script", exact=True)).to_be_visible()
                page.get_by_role("button", name="Add line").click()
                page.get_by_label("Line 1", exact=True).fill("A little space, please.")
                page.get_by_role("button", name="Review changes").click()
                expect(page.get_by_text("1 dialogue lines and 1 scenes changed.")).to_be_visible()
                page.get_by_role("button", name="Save", exact=True).click()
                expect(page.get_by_text("Project saved.", exact=True)).to_be_visible()
                page.reload()
                expect(page.get_by_label("Line 1", exact=True)).to_have_value("A little space, please.")
                project_url = page.url
                page.get_by_label("Line 1", exact=True).fill("A little more space, please.")
                page.get_by_role("button", name="Save", exact=True).click()
                expect(page.get_by_text("Project saved.", exact=True)).to_be_visible()
                page.get_by_role("button", name="Version history").click()
                page.once("dialog", lambda dialog: dialog.accept())
                page.get_by_role("button", name="Restore", exact=True).first.click()
                expect(page.get_by_label("Line 1", exact=True)).to_have_value("A little space, please.")

                page.get_by_role("button", name="Sound", exact=True).click()
                page.locator("input[type=file]").set_input_files(audio)
                expect(page.get_by_role("button", name="Test Bell.wav", exact=False)).to_be_visible()
                page.get_by_role("button", name="Test Bell.wav", exact=False).click()
                expect(page.locator("audio")).to_be_visible()
                expect(page.get_by_text("0.25 s", exact=True)).to_be_visible()
                expect(page.get_by_role("link", name="Download original")).to_have_attribute("download", "Test Bell.wav")
                page.get_by_role("combobox", name="Sound category").select_option("dialogue")
                expect(page.get_by_role("button", name="Test Bell.wav", exact=False)).to_have_count(0)
                page.get_by_role("combobox", name="Sound category").select_option("sfx")
                expect(page.get_by_role("button", name="Test Bell.wav", exact=False)).to_be_visible()
                page.get_by_role("button", name="Test Bell.wav", exact=False).click()

                screenshots = os.environ.get("AVE_SCREENSHOTS")
                if screenshots:
                    Path(screenshots).mkdir(parents=True, exist_ok=True)
                    page.screenshot(path=str(Path(screenshots)/"studio-sound-1366.png"))
                page.goto(project_url)
                for width, height in [(1366, 768), (1920, 1080), (390, 844)]:
                    page.set_viewport_size({"width": width,"height": height})
                    expect(page.get_by_label("Line 1", exact=True)).to_have_value("A little space, please.")
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), f"horizontal overflow at {width}"
                    if screenshots:
                        page.screenshot(path=str(Path(screenshots)/f"studio-script-{width}.png"))
                page.get_by_role("button", name="Menu", exact=True).click()
                page.get_by_role("button", name="Projects", exact=True).click()
                expect(page.get_by_role("heading", name="Projects", exact=True)).to_be_visible()

                page.set_viewport_size({"width":1366,"height":768})
                page.goto(project_url)
                render = page.get_by_role("button", name="Render draft", exact=True)
                expect(page.get_by_label("Line 1", exact=True)).to_be_visible()
                page.get_by_role("button", name="Captions", exact=True).click()
                cue = page.get_by_label("Caption 1 text")
                expect(cue).to_have_value("A little space, please.")
                cue.fill("စမ်းသပ်ချက် — hello!\nSecond line.")
                page.get_by_label("Cue 1 start frame").fill("1")
                page.get_by_role("button", name="Save captions", exact=True).click()
                expect(page.get_by_text("Caption track saved.", exact=True)).to_be_visible()
                page.reload()
                expect(cue).to_have_value("စမ်းသပ်ချက် — hello!\nSecond line.")
                expect(page.get_by_label("Cue 1 start frame")).to_have_value("1")
                with page.expect_download() as result:
                    page.get_by_role("link", name="Download saved SRT").click()
                assert "စမ်းသပ်ချက် — hello!\nSecond line." in Path(result.value.path()).read_text(encoding="utf-8")
                for width in (390, 1366):
                    page.set_viewport_size({"width":width,"height":768})
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                    if screenshots:
                        page.screenshot(path=str(Path(screenshots)/f"studio-captions-{width}.png"))
                render_checked = render.is_enabled()
                if render_checked:
                    render.click()
                    expect(page.get_by_text("Render added to the local queue.", exact=True)).to_be_visible(timeout=10000)
                    expect(page.get_by_role("link", name="Review MP4")).to_be_visible(timeout=120000)
                    expect(page.locator("video")).to_be_visible()
                    with page.expect_download() as result:
                        page.get_by_role("link", name="captions.vtt", exact=True).click()
                    output = Path(result.value.path()).read_text(encoding="utf-8")
                    assert output.count(" --> ") == 1
                    assert "စမ်းသပ်ချက် — hello!\nSecond line." in output
                    with page.expect_download() as result:
                        page.get_by_role("link", name="Review MP4", exact=True).click()
                    embedded = subprocess.run(
                        ["ffmpeg", "-v", "error", "-i", str(result.value.path()), "-map", "0:s:0", "-f", "srt", "-"],
                        check=True, capture_output=True, encoding="utf-8", timeout=30,
                    ).stdout
                    assert embedded.count(" --> ") == 1
                    assert "စမ်းသပ်ချက် — hello!\nSecond line." in embedded
                else:
                    print("Browser render check skipped: FFmpeg renderer not enabled by this workspace.")
                print("Studio browser acceptance passed: create, script diff, save, reload, version restore, WAV import, audition, responsive."
                      + (" Draft queue and playback controls also passed." if render_checked else ""))
                check_planner(page, origin)
                browser.close()
        finally:
            if server.poll() is None:
                server.terminate()
                try:
                    server.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait(timeout=5)


if __name__ == "__main__":
    run()
