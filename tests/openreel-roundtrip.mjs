// Requires the separate --e2e editor and a disposable Studio test instance.
import assert from "node:assert/strict";
import { execFileSync, spawn } from "node:child_process";
import { createRequire } from "node:module";
import { mkdtempSync, readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const base = new URL("http://127.0.0.1:18792");
const dir = process.env.OPENREEL_TEST_OUTPUT || mkdtempSync(join(tmpdir(), "studio-openreel-"));
mkdirSync(dir, { recursive: true });
const data = mkdtempSync(join(tmpdir(), "studio-openreel-data-"));
const testBuild = join(root, ".build/openreel-e2e");
const python = process.env.OPENREEL_TEST_PYTHON || join(
  root, ".venv", process.platform === "win32" ? "Scripts" : "bin",
  process.platform === "win32" ? "python.exe" : "python",
);
let apiServer;
const sleep = n => new Promise(r => setTimeout(r, n));
async function stopStudio() {
  if (!apiServer || apiServer.exitCode !== null) return;
  const exited = new Promise(resolveExit => apiServer.once("exit", resolveExit));
  apiServer.kill();
  await Promise.race([exited, sleep(4500)]);
  if (apiServer.exitCode === null) apiServer.kill("SIGKILL");
}
async function startStudio() {
  apiServer = spawn(python, ["-c", [
    "import sys, uvicorn",
    "from pathlib import Path",
    "from apps.api import settings",
    "settings.editor_root = lambda: Path(sys.argv[1])",
    "uvicorn.run('apps.api.main:app', host='127.0.0.1', port=18792, log_level='warning')",
  ].join("; "), testBuild], {
    cwd: root,
    env: { ...process.env, STUDIO_PORT: "18792", STUDIO_DATA_ROOT: data },
    stdio: ["ignore", "inherit", "inherit"],
  });
  let childError;
  apiServer.once("error", err => { childError = err; });
  for (let i = 0; i < 120; i++) {
    if (childError) throw childError;
    if (apiServer.exitCode !== null) throw new Error("Disposable Studio failed to start. Check port 18792.");
    if (i > 1 && await fetch(new URL("/health", base)).then(r => r.ok, () => false)) return;
    await sleep(125);
  }
  throw new Error("Disposable Studio health timed out.");
}
const ffmpeg = process.env.FFMPEG || "ffmpeg";
const portrait = process.argv.includes("--portrait");
const width = portrait ? 180 : 320;
const height = portrait ? 320 : 180;
function sampledColor(file, time) {
  return execFileSync(ffmpeg, ["-v", "error", "-ss", String(time), "-i", file,
    "-map", "0:v:0", "-frames:v", "1", "-vf", "scale=1:1", "-pix_fmt", "rgb24",
    "-c:v", "rawvideo", "-threads", "1", "-f", "rawvideo", "-"]);
}
function sampledPeak(file, time) {
  const pcm = execFileSync(ffmpeg, ["-v", "error", "-ss", String(time), "-i", file,
    "-map", "0:a:0", "-t", "0.1", "-ac", "1", "-ar", "48000", "-f", "s16le", "-"]);
  assert.ok(pcm.length >= 9000, `missing audio near ${time}s`);
  let peak = 0;
  for (let pos = 0; pos + 1 < pcm.length; pos += 2) peak = Math.max(peak, Math.abs(pcm.readInt16LE(pos)));
  return peak;
}
const check = (file) => {
  const report = JSON.parse(execFileSync(process.env.FFPROBE || "ffprobe", [
    "-v", "error", "-show_streams", "-show_format", "-of", "json", file,
  ], { encoding: "utf8" }));
  assert.ok(Math.abs(Number(report.format.duration) - 3) < .12);
  const video = report.streams.find(s => s.codec_type === "video");
  assert.ok(video);
  assert.deepEqual([video.width, video.height], [width, height]);
  assert.equal(video.r_frame_rate, "24/1");
  assert.ok(report.streams.some(s => s.codec_type === "audio"));
  execFileSync(ffmpeg, ["-v", "error", "-xerror", "-i", file, "-f", "null", "-"]);
  const [r1, , b1] = sampledColor(file, 1.25);
  const [r2, , b2] = sampledColor(file, 1.65);
  assert.ok(r1 > 150 && b1 < 70 && b2 > 150 && r2 < 70,
    `decoded frames do not show the intended red/blue cut: ${[r1, b1, r2, b2]}`);
  assert.ok(sampledPeak(file, 1.60) > 1000, "missing cue after the 1.5s cut");
  assert.ok(sampledPeak(file, .80) < 250 && sampledPeak(file, 2.40) < 250, "cue leaked outside the cut");
  return report;
};
const renderClip = (file, color) => execFileSync(ffmpeg, ["-v", "error", "-y",
  "-f", "lavfi", "-i", `color=${color}:size=${width}x${height}:rate=24:duration=2`,
  "-c:v", "libvpx", "-threads", "1", "-deadline", "realtime", file,
]);
const red = join(dir, "red.webm"), blue = join(dir, "blue.webm"), cue = join(dir, "cue.wav");
renderClip(red, "red");
renderClip(blue, "blue");
execFileSync(ffmpeg, ["-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=0.25", "-af", "adelay=1500,apad=whole_dur=3", "-c:a", "pcm_s16le", cue]);
const fixture = JSON.parse(readFileSync(join(root, "examples/space.json"), "utf8"));
fixture.title = "Disposable Native Editor Round-trip";
fixture.format = portrait ? "9:16" : "16:9";
fixture.fps = 24;

function limitedProof() {
  const proof = join(dir, "limited-ffmpeg-proof.mp4");
  execFileSync(ffmpeg, ["-v", "error", "-y", "-i", red, "-i", blue, "-i", cue,
    "-filter_complex", "[0:v]trim=duration=1.5,setpts=PTS-STARTPTS[a];[1:v]trim=duration=1.5,setpts=PTS-STARTPTS[b];[a][b]concat=n=2:v=1:a=0[out]",
    "-map", "[out]", "-map", "2:a", "-t", "3", "-c:v", "libx264", "-threads", "1",
    "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000", "-movflags", "+faststart", proof,
  ]);
  return { proof, report: check(proof) };
}

if (process.argv.includes("--verify-fixture")) {
  const { proof, report } = limitedProof();
  console.log(JSON.stringify({ fixtureOnly: true, nativeExport: "not tested", layout: fixture.format,
    duration: report.format.duration, file: proof }));
  process.exit(0);
}
const marker = JSON.parse(readFileSync(join(testBuild, "studio-build.json"), "utf8"));
assert.equal(marker.e2e, true);
const require = createRequire(join(root, ".build/openreel-upstream/apps/web/package.json"));
const { chromium, expect } = require("@playwright/test");

const processApp = await chromium.launch({
  executablePath: process.env.CHROMIUM_EXECUTABLE || undefined,
  args: ["--disable-dev-shm-usage", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"],
});
const contexts = [];
try {
  async function context() {
    const instance = await processApp.newContext({ viewport: { width: 1366, height: 768 } });
    contexts.push(instance);
    // The editor should not require outside requests for this scenario.
    await instance.route("**/*", async route => {
      const target = new URL(route.request().url());
      if (target.origin === base.origin || ["blob:", "data:"].includes(target.protocol)) return route.continue();
      return route.abort();
    });
    await instance.addInitScript(() => localStorage.setItem("openreel-onboarding-complete", "true"));
    return instance;
  }
  if (await fetch(new URL("/health", base), { signal: AbortSignal.timeout(1500) }).then(() => true, () => false)) {
    throw new Error("Refusing to mutate an existing server on test port 18792.");
  }
  await startStudio();
  const first = await context();
  const session = await first.request.get(new URL("/api/session", base).href);
  assert.ok(session.ok());
  const { csrf } = await session.json();
  const projectResponse = await first.request.post(new URL("/api/projects", base).href, {
    data: fixture,
    headers: { Origin: base.origin, "X-Studio-CSRF": csrf },
  });
  assert.ok(projectResponse.ok(), await projectResponse.text());
  const { id } = await projectResponse.json();
  const address = new URL(`/editor/?project=${encodeURIComponent(id)}`, base).href;
  async function open(instance) {
    const tab = await instance.newPage();
    tab.on("pageerror", err => console.error("Editor page error:", String(err)));
    await tab.goto(address, { waitUntil: "domcontentloaded" });
    await tab.getByRole("button", { name: "Open Studio timeline" }).click();
    await tab.waitForFunction(() => window.crossOriginIsolated === true && !!window.__openreelE2E);
    // A fresh, empty project has a program MONITOR but not a presented frame.
    // The native renderer output itself is checked after clips have been imported.
    const monitor = tab.getByRole("img", { name: /^Program (preview|frame)( |$)/ });
    try {
      await expect(tab.getByRole("button", { name: "Save to Studio" })).toBeVisible({ timeout: 30000 });
      await expect(tab.locator('[data-tour="assets"]')).toBeVisible({ timeout: 30000 });
      await expect(monitor).toBeVisible({ timeout: 30000 });
    } catch (error) {
      console.error("Native editor readiness:", (await tab.locator("body").innerText()).slice(0, 1200));
      throw error;
    }
    return tab;
  }
  const page = await open(first);
  const stale = await open(await context());
  await page.locator('[data-tour="assets"] input[type="file"]').first().setInputFiles([red, blue, cue]);
  for (const file of ["red.webm", "blue.webm", "cue.wav"]) {
    await page.getByLabel(`Select media ${file}`).waitFor({ timeout: 90000 });
  }
  const state = await page.evaluate(async () => {
    const store = window.__openreelE2E.project;
    const get = () => store.getState();
    function assertSuccess(action, label) {
      if (action?.success !== true) throw new Error(`${label}: ${JSON.stringify(action)}`);
    }
    const media = Object.fromEntries(get().project.mediaLibrary.items.map(item => [item.name, item]));
    const videoTrack = get().project.timeline.tracks.find(track => track.type === "video").id;
    const alpha = await get().placeMediaClip(media["red.webm"].id, videoTrack, 0);
    assertSuccess(alpha, "add red");
    const redClip = get().project.timeline.tracks.flatMap(track => track.clips).find(clip => clip.mediaId === media["red.webm"].id);
    assertSuccess(await get().trimClip(redClip.id, 0, 1.5), "trim red");
    assertSuccess(await get().placeMediaClip(media["blue.webm"].id, videoTrack, 2), "add blue");
    const blueClip = get().project.timeline.tracks.flatMap(track => track.clips).find(clip => clip.mediaId === media["blue.webm"].id);
    assertSuccess(await get().trimClip(blueClip.id, 0, 1.5), "trim blue");
    assertSuccess(await get().moveClip(blueClip.id, 1.5, videoTrack), "move blue");
    const audioTrack = get().project.timeline.tracks.find(track => track.type === "audio")?.id;
    assertSuccess(await get().placeMediaClip(media["cue.wav"].id, audioTrack, 0), "add audio");
    return get().getFullProject().timeline.tracks.flatMap(track => track.clips)
      .map(clip => [clip.id, clip.mediaId, clip.startTime, clip.duration]);
  });
  assert.equal(state.length, 3);
  assert.equal(state.filter(([, , , duration]) => duration === 1.5).length, 2);
  assert.deepEqual(state.map(([, , at]) => at).sort(), [0, 0, 1.5]);
  await page.getByRole("button", { name: "Save to Studio" }).click();
  await expect(page.getByText(/Saved Studio revision/)).toBeVisible({ timeout: 30000 });
  await stale.getByRole("button", { name: "Save to Studio" }).click();
  await expect(stale.getByText(/Another tab changed this revision/)).toBeVisible({ timeout: 30000 });
  await first.close();
  await stopStudio();
  await startStudio();
  const fresh = await context();
  const reopened = await open(fresh);
  const restored = await reopened.evaluate(() => {
    const project = window.__openreelE2E.project.getState().getFullProject();
    return {
      clips: project.timeline.tracks.flatMap(track => track.clips).map(clip => [clip.id, clip.mediaId, clip.startTime, clip.duration]),
      media: project.mediaLibrary.items.map(item => item.blob?.size || 0),
      duration: project.timeline.duration,
    };
  });
  assert.deepEqual(restored.clips, state);
  assert.equal(restored.media.length, 3);
  assert.ok(restored.media.every(n => n > 0));
  assert.equal(restored.duration, 3);
  await reopened.screenshot({ path: join(dir, "openreel-roundtrip.png") });
  console.log(JSON.stringify({ roundTrip: "native package survives a fresh browser context", layout: fixture.format, clips: restored.clips.length, linkedAssets: restored.media.length }));
  let nativeFailed;
  try {
    const bytes = await reopened.evaluate(async ({ width, height }) => {
      const hook = window.__openreelE2E;
      const engine = hook.audio.getExportEngine();
      await engine.initialize();
      const source = hook.project.getState().getFullProject();
      // The pinned native engine streams to a file and returns status/stats,
      // not a Blob. Use a real origin-private file for headless acceptance;
      // the interactive editor continues to use its own save picker.
      const root = await navigator.storage.getDirectory();
      const name = "studio-e2e-native.webm";
      const handle = await root.getFileHandle(name, { create: true });
      const destination = await handle.createWritable({ keepExistingData: false });
      try {
        const stream = engine.exportVideo(source, {
          format: "webm", codec: "vp9", width, height, frameRate: 24, smartRender: false,
        }, destination, { encoderPreference: "prefer-software" });
        let output;
        do { output = await stream.next(); } while (!output.done);
        if (!output.value?.success) throw new Error(JSON.stringify(output.value?.error ?? "Native export failed"));
        // The engine finalizes and closes the writable on a successful export.
        const file = await handle.getFile();
        if (!file.size || file.size > 32 * 1024 * 1024) throw new Error("Unexpected native fixture file size.");
        return [...new Uint8Array(await file.arrayBuffer())];
      } finally {
        await destination.abort().catch(() => {});
        await root.removeEntry(name).catch(() => {});
      }
    }, { width, height });
    const nativeFile = join(dir, "native.webm");
    writeFileSync(nativeFile, Buffer.from(bytes));
    const report = check(nativeFile);
    console.log(JSON.stringify({ nativeExport: "verified", duration: report.format.duration, file: nativeFile }));
  } catch (error) {
    nativeFailed = error;
  }
  if (nativeFailed) {
    // Proof only for the two known unmodified colour sources and one WAV.
    // This is deliberately NOT a general translator for edited OpenReel timelines.
    const { proof, report } = limitedProof();
    console.log(JSON.stringify({ nativeExport: "pending", reason: String(nativeFailed), limitedFfmpegProof: proof, duration: report.format.duration }));
    process.exitCode = 2;
  }
} finally {
  await stopStudio();
  for (const ctx of contexts) await ctx.close().catch(() => {});
  await processApp.close();
}
