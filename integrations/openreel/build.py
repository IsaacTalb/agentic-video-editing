"""Build the pinned local OpenReel web application from a dedicated checkout."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WORK = ROOT / ".build"
SOURCE = WORK / "openreel-upstream"
DIST = WORK / "openreel"
LOCK = json.loads((HERE / "upstream.lock").read_text(encoding="utf-8"))


def call(cwd: Path, *args: str, env=None, capture=False) -> str:
    executable = shutil.which(args[0])
    if not executable:
        raise SystemExit(f"Missing {args[0]}; install the version listed in docs/OPENREEL.md.")
    result = subprocess.run(
        [executable, *args[1:]],
        cwd=cwd,
        env=env,
        check=True,
        stdout=subprocess.PIPE if capture else None,
        text=capture,
    )
    return (result.stdout or "").strip()


def patch_file(relative: str, old: str, new: str) -> None:
    target = SOURCE / relative
    text = target.read_text(encoding="utf-8")
    if new in text:
        return
    if old not in text:
        raise SystemExit(f"OpenReel patch context not found: {relative}")
    if text.count(old) != 1:
        raise SystemExit(f"Ambiguous OpenReel patch context: {relative}")
    target.write_text(text.replace(old, new), encoding="utf-8")


def prepare() -> None:
    if not call(ROOT, "node", "--version", capture=True).startswith(f"v{LOCK['node']}."):
        raise SystemExit(f"OpenReel requires Node {LOCK['node']}.x in this project.")
    WORK.mkdir(exist_ok=True)
    if SOURCE.is_symlink() or SOURCE.resolve().parent != WORK.resolve():
        raise SystemExit("Unsafe OpenReel checkout location.")
    SOURCE.mkdir(exist_ok=True)
    if not (SOURCE / ".git").exists():
        if any(SOURCE.iterdir()):
            raise SystemExit("OpenReel checkout is not empty; move it aside and retry.")
        call(SOURCE, "git", "init", "--quiet")
    head = subprocess.run(
        ["git", "-C", str(SOURCE), "rev-parse", "HEAD"], capture_output=True, text=True,
    )
    if head.returncode:
        call(SOURCE, "git", "fetch", "--depth", "1", LOCK["repository"], LOCK["revision"])
        call(SOURCE, "git", "checkout", "--detach", "FETCH_HEAD")
    if call(SOURCE, "git", "rev-parse", "HEAD", capture=True) != LOCK["revision"]:
        raise SystemExit("OpenReel checkout does not match upstream.lock; move it aside and retry.")
    package = json.loads((SOURCE / "package.json").read_text(encoding="utf-8"))
    if package.get("version") != LOCK["version"] or package.get("packageManager") != f"pnpm@{LOCK['pnpm']}":
        raise SystemExit("OpenReel source metadata disagrees with upstream.lock.")
    patch_file("apps/web/vite.config.ts", 'base: isDesktop ? "./" : "/",', 'base: isDesktop ? "./" : "/editor/",')
    patch_file(
        "apps/web/src/main.tsx",
        'import { registerServiceWorker } from "./services/service-worker";',
        "// Studio owns the origin. Do not add OpenReel's root service worker.",
    )
    patch_file("apps/web/src/main.tsx", "  void registerServiceWorker();", "  // Studio serves all editor assets locally.")
    shutil.copyfile(ROOT / "packages/openreel-bridge/StudioBridge.tsx", SOURCE / "apps/web/src/StudioBridge.tsx")
    patch_file(
        "apps/web/src/main.tsx",
        'import App from "./App";',
        'import App from "./App";\nimport { StudioBridge } from "./StudioBridge";',
    )
    patch_file(
        "apps/web/src/main.tsx",
        "let application: React.ReactNode = <App />;",
        "let application: React.ReactNode = <StudioBridge><App /></StudioBridge>;",
    )
    patch_file(
        "apps/web/index.html",
        '<link rel="manifest" href="/manifest.json" />',
        '<!-- No independent application manifest under the Studio origin. -->',
    )
    patch_file(
        "apps/web/index.html",
        '<div id="root"></div>',
        """<div id="root"></div>
    <a href="/" id="studio-back">Back to Studio</a>""",
    )
    patch_file(
        "apps/web/index.html",
        "<title>OpenReel Video - Professional Video Editor</title>",
        """<title>OpenReel Video · Studio</title>
    <style>
      #studio-back { z-index: 9999; position: fixed; bottom: .45rem; right: .55rem; padding: .4rem .65rem; border-radius: .25rem; color: #fafafa; background: #292932; border: 1px solid #383846; font: 12px system-ui; text-decoration: none; }
      #studio-back:focus-visible { outline: 2px solid #a5b4fc; outline-offset: 2px; }
    </style>""",
    )
    patch_file(
        "packages/core/src/media/ffmpeg-fallback.ts",
        'const FFMPEG_CORE_BASE_URL = "https://unpkg.com/@ffmpeg/core@0.12.6/dist/esm";',
        'const FFMPEG_CORE_BASE_URL = "/editor/ffmpeg-core";',
    )
    # Vite rewrites static HTML/public references; runtime strings need the mount prefix.
    directories = [entry.name for entry in (SOURCE / "apps/web/public").iterdir() if entry.is_dir()]
    files = [p.name for p in (SOURCE / "apps/web/public").iterdir() if p.is_file()]
    folder = "|".join(re.escape(x) for x in sorted(directories + ["ort"]))
    standalone = "|".join(re.escape(x) for x in sorted(files))
    pattern = re.compile(r"""(["'`])/(?:(?:""" + folder + r""")/|(?:""" + standalone + r""")(?=["'`?#]))""")
    for tree in ("apps/web/src", "packages/core/src"):
        for target in (SOURCE / tree).rglob("*"):
            if target.suffix not in {".ts", ".tsx"} or ".test." in target.name:
                continue
            text = target.read_text(encoding="utf-8")
            result = pattern.sub(lambda m: m.group(1) + "/editor/" + m.group(0)[2:], text)
            if result != text:
                target.write_text(result, encoding="utf-8")


def build(e2e: bool = False) -> None:
    prepare()
    print("Pinned OpenReel source verified and patched.", flush=True)
    env = {**os.environ, "COREPACK_HOME": str(SOURCE / ".corepack"),
           "ELECTRON_SKIP_BINARY_DOWNLOAD": "1", "CI": "true",
           "npm_config_store_dir": str(SOURCE / ".pnpm-store"),
           "npm_config_cache": str(SOURCE / ".npm-cache")}
    env.pop("VITE_OPENREEL_E2E", None)
    if e2e:
        env["VITE_OPENREEL_E2E"] = "1"
    pnpm = ("corepack", f"pnpm@{LOCK['pnpm']}")
    version = call(SOURCE, *pnpm, "--version", env=env, capture=True)
    if version != LOCK["pnpm"]:
        raise SystemExit(f"Expected pinned pnpm {LOCK['pnpm']}, got {version}.")
    print("Installing the locked OpenReel web workspaces (this can take several minutes).", flush=True)
    call(SOURCE, *pnpm, "--filter", "@openreel/web...", "install", "--frozen-lockfile",
         "--ignore-scripts", "--store-dir", str(SOURCE / ".pnpm-store"), env=env)
    # pnpm 11 may trigger a full-workspace install when running another script
    # after a filtered install, including the Electron app. Invoke the exact
    # locked workspace executables directly, not via another pnpm run.
    print("Building FFT, WAV and beat WASM.", flush=True)
    core = SOURCE / "packages/core"
    for module, output in (("fft", "fft"), ("wav", "wav"), ("beat-detection", "beat")):
        call(core, "node", "node_modules/assemblyscript/bin/asc.js",
             f"src/wasm/{module}/assembly/index.ts", "-o", f"src/wasm/{module}/build/{output}.wasm",
             "--optimize", "--runtime", "stub", env=env)
    web = SOURCE / "apps/web"
    print("Type-checking OpenReel and the Studio bridge.", flush=True)
    call(web, "node", "node_modules/typescript/bin/tsc", "--noEmit", env=env)
    print("Bundling the OpenReel /editor/ route.", flush=True)
    call(web, "node", "node_modules/vite/bin/vite.js", "build", env=env)
    dist = web / "dist"
    local_ffmpeg = SOURCE / "node_modules/@ffmpeg/core/dist/esm"
    ffmpeg_out = dist / "ffmpeg-core"
    ffmpeg_out.mkdir(exist_ok=True)
    for asset in ("ffmpeg-core.js", "ffmpeg-core.wasm"):
        shutil.copyfile(local_ffmpeg / asset, ffmpeg_out / asset)
    shutil.copyfile(SOURCE / "LICENSE", dist / "LICENSE-OpenReel.txt")
    (dist / "studio-build.json").write_text(
        json.dumps({"openReelRevision": LOCK["revision"], "e2e": e2e}) + "\n", encoding="utf-8",
    )
    destination = WORK / "openreel-e2e" if e2e else DIST
    temp = WORK / (destination.name + "-staging")
    if temp.exists():
        shutil.rmtree(temp)
    shutil.copytree(dist, temp)
    previous = WORK / (destination.name + "-previous")
    if previous.exists():
        shutil.rmtree(previous)
    if destination.exists():
        destination.rename(previous)
    try:
        temp.rename(destination)
    except OSError:
        if previous.exists():
            previous.rename(destination)
        raise
    if previous.exists():
        shutil.rmtree(previous)
    print(f"OpenReel built at {destination} (/editor/).")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--e2e", action="store_true", help="Build a separate test-only output with upstream test hooks.")
    parser.add_argument("--prepare", action="store_true", help="Only obtain and patch pinned source.")
    args = parser.parse_args()
    try:
        prepare() if args.prepare else build(args.e2e)
    except subprocess.CalledProcessError as error:
        sys.exit(f"Pinned OpenReel step failed ({error.returncode}).")
