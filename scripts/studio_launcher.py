"""Project-local launch, diagnostics and update. Never kill by PID."""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import secrets
import shutil
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from contextlib import closing, contextmanager, redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
SERVICE = "agentic-video-editing"
HOST = "127.0.0.1"
class LocalHealthOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), LocalHealthOnly())


def data_root() -> Path:
    configured = os.environ.get("STUDIO_DATA_ROOT")
    if configured:
        return Path(configured).expanduser().resolve()
    if os.name == "nt":
        default = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))) / "AgenticVideoEditing"
    else:
        default = Path(os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local" / "share"))) / SERVICE
    return default.resolve()


def runtime(port: int) -> Path:
    return data_root() / "runtime" / str(port)


def atomic_text(path: Path, text: str):
    # Use an exclusive temp file to avoid truncating another process's data.
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(8)}")
    try:
        with tmp.open("x", encoding="utf-8") as f:
            f.write(text)
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def read_marker(port: int) -> dict:
    path = runtime(port) / "owner.json"
    try:
        if path.stat().st_size > 4096:
            return {}
        result = json.loads(path.read_text(encoding="utf-8"))
        if result.get("port") == port and re.fullmatch(r"[a-f0-9]{32}", str(result.get("nonce"))):
            return result
    except (OSError, ValueError, AttributeError):
        pass
    return {}


def health(port: int) -> bool:
    try:
        with OPENER.open(f"http://{HOST}:{port}/health", timeout=0.7) as response:
            if urlsplit(response.url).netloc != f"{HOST}:{port}":
                return False
            info = json.loads(response.read(4096))
            return info.get("service") == SERVICE
    except (OSError, ValueError, AttributeError):
        return False


def free(port: int) -> bool:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            if os.name != "nt":
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind((HOST, port))
            return True
    except OSError:
        return False


class InstallationBusy(RuntimeError):
    pass


@contextmanager
def installation_lock():
    path = data_root() / "locks" / "server.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as handle:
        handle.seek(0, os.SEEK_END)
        if handle.tell() == 0:
            handle.write(b"0")
            handle.flush()
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise InstallationBusy("A studio server already owns this data directory.") from exc
        yield
        # The OS releases the file lock when the handle closes, including after a crash.


def installation_released() -> bool:
    try:
        with installation_lock():
            return True
    except InstallationBusy:
        return False


def log_path(port: int) -> Path:
    return data_root() / "logs" / f"studio-{port}.log"


def serve(port: int, detached_log: bool):
    # The child owns the log, and closes it (including flush) before releasing the
    # installation lock. Do not inherit a parent-opened handle on Windows.
    with installation_lock():
        if not detached_log:
            asyncio.run(serve_async(port))
            return
        log = log_path(port)
        log.parent.mkdir(parents=True, exist_ok=True)
        with log.open("a", encoding="utf-8", errors="backslashreplace", buffering=1) as stream, redirect_stdout(stream), redirect_stderr(stream):
            try:
                asyncio.run(serve_async(port))
            except Exception:
                import traceback
                traceback.print_exc(file=stream)
                raise


async def serve_async(port: int):
    import uvicorn

    os.environ["STUDIO_PORT"] = str(port)
    os.environ["STUDIO_DATA_ROOT"] = str(data_root())
    # Claim the listening socket before writing an ownership marker.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        if os.name != "nt":
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind((HOST, port))
        listener.listen(128)
        listener.setblocking(False)
        run = runtime(port)
        run.mkdir(parents=True, exist_ok=True)
        nonce = secrets.token_hex(16)
        marker = run / "owner.json"
        stop_file = run / ("stop-" + nonce)
        server = uvicorn.Server(uvicorn.Config("apps.api.main:app", host=HOST, port=port,
                                               proxy_headers=False, timeout_graceful_shutdown=12))

        async def watch():
            while not server.started and not server.should_exit:
                await asyncio.sleep(0.05)
            if server.started:
                atomic_text(marker, json.dumps({"port": port, "pid": os.getpid(), "nonce": nonce}))
            while not server.should_exit:
                if stop_file.exists():
                    server.should_exit = True
                    break
                await asyncio.sleep(0.25)

        watcher = asyncio.create_task(watch())
        try:
            await server.serve(sockets=[listener])
        finally:
            watcher.cancel()
            if read_marker(port).get("nonce") == nonce:
                marker.unlink(missing_ok=True)
            stop_file.unlink(missing_ok=True)


def start(port: int, browser: bool):
    url = f"http://{HOST}:{port}"
    if not health(port):
        if not free(port):
            raise RuntimeError(f"Port {port} is busy. Choose another port using STUDIO_PORT (not 18789).")
        run = runtime(port)
        run.mkdir(parents=True, exist_ok=True)
        log = log_path(port)
        env = {**os.environ, "STUDIO_PORT": str(port), "STUDIO_DATA_ROOT": str(data_root())}
        child = subprocess.Popen(
            [sys.executable, "-m", "scripts.studio_launcher", "serve", "--port", str(port), "--detached-log"],
            cwd=ROOT, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            **({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW}
               if os.name == "nt" else {"start_new_session": True}),
        )
        deadline = time.monotonic() + 65
        while time.monotonic() < deadline:
            if health(port) and read_marker(port):
                break
            if child.poll() is not None and not health(port):
                raise RuntimeError(f"The studio could not start. See {log}")
            time.sleep(0.25)
        else:
            raise RuntimeError(f"The studio did not become ready. See {log}")
    print(f"Studio: {url}")
    if browser:
        webbrowser.open(url)


def stop(port: int):
    current = read_marker(port)
    reachable = health(port)
    if not current:
        if reachable:
            raise RuntimeError("This port isn't owned by this launcher's data directory; no process was stopped.")
        print("No running studio found. No process was stopped.")
        return
    if not reachable and installation_released():
        print("No running studio found. No process was stopped.")
        return
    # The nonce selects an owned server, not an OS process. Never force-kill.
    atomic_text(runtime(port) / ("stop-" + current["nonce"]), "")
    deadline = time.monotonic() + 23
    while time.monotonic() < deadline:
        owner = read_marker(port).get("nonce")
        if owner and owner != current["nonce"]:
            raise RuntimeError("A new studio instance started while stopping; it was left running.")
        if owner is None and installation_released():
            print("Studio stopped.")
            return
        time.sleep(0.15)
    raise RuntimeError("Studio is still stopping. Check the logs; automatic force-kill is disabled.")


def version(binary: str, arg: str):
    tool = shutil.which(binary)
    if tool is None:
        return None
    try:
        result = subprocess.run([tool, arg], capture_output=True, text=True, errors="replace", timeout=8)
        return result.stdout.splitlines()[0] if result.returncode == 0 and result.stdout else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def doctor(port: int, as_json: bool):
    root = data_root()
    parent = next((p for p in (root, *root.parents) if p.exists()), Path.home())
    providers = {name: "off (optional)" for name in ("gemini", "faster-whisper", "sculta", "openverse", "earshot", "local-llm")}
    result = {
        "service": SERVICE,
        "python": sys.version.split()[0],
        "supportedPython": (3, 11) <= sys.version_info[:2] < (3, 14),
        "versions": {name: version(name, arg) for name, arg in [
            ("git", "--version"), ("node", "--version"), ("ffmpeg", "-version"),
            ("ffprobe", "-version"), ("blender", "--version"), ("nvidia-smi", "--version"),
        ]},
        "port": port, "availability": "studio" if health(port) else "free" if free(port) else "busy",
        "dataRoot": str(root), "freeBytes": shutil.disk_usage(parent).free,
        "studioBuilt": (ROOT / "apps/studio/dist/index.html").is_file(),
        "editorBuilt": (ROOT / ".build/openreel/index.html").is_file(),
        "providers": providers,
    }
    if as_json:
        print(json.dumps(result, ensure_ascii=True))
    else:
        print(f"Studio port: {port} ({result['availability']})")
        print(f"Data: {root}")
        print(f"Python: {result['python']}; available space: {result['freeBytes'] // 1024**3} GiB")
        for name, info in result["versions"].items():
            print(f"{name}: {info or 'not found'}")
        print(f"Studio UI built: {result['studioBuilt']}; OpenReel built: {result['editorBuilt']}")
        print("External providers: off by default. See docs/WINDOWS.md.")


def command(args: list[str], cwd: Path = ROOT, check: bool = True):
    return subprocess.run(args, cwd=cwd, check=check)


def setup(port: int):
    tag = version("node", "--version") or ""
    match = re.fullmatch(r"v(\d+)\.(\d+)\.\d+", tag)
    numbers = tuple(map(int, match.groups())) if match else (0, 0)
    if not (22, 12) <= numbers < (25, 0):
        raise RuntimeError("Install Node 22.12+ (before 25) from https://nodejs.org/ and reopen the terminal.")
    for binary, link in {
        "git": "https://git-scm.com/download/win",
        "ffmpeg": "https://ffmpeg.org/download.html",
        "ffprobe": "https://ffmpeg.org/download.html",
    }.items():
        if not shutil.which(binary):
            raise RuntimeError(f"Install {binary} and make it available on PATH: {link}")
    if not (3, 11) <= sys.version_info[:2] < (3, 14):
        raise RuntimeError("Install Python 3.11 or 3.12 from https://www.python.org/downloads/windows/.")
    local_py = ROOT / (".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python")
    if not local_py.is_file():
        command([sys.executable, "-m", "venv", str(ROOT / ".venv")])
    command([str(local_py), "-m", "pip", "install", "-r", "requirements.txt"])
    workspace = ROOT / "apps/studio"
    # Literal verbs only. No prompts, media paths or user text are sent to cmd.
    npm = ["cmd.exe", "/d", "/c", "npm"] if os.name == "nt" else ["npm"]
    for words in (["ci", "--no-audit", "--no-fund"], ["run", "build"]):
        command(npm + words, cwd=workspace)
    print("Studio built. Run doctor.cmd then start.cmd on Windows.")


def git_text(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def backup() -> Path:
    root = data_root()
    path = root / "backups" / datetime.now(timezone.utc).strftime("before-update-%Y%m%d-%H%M%S-%f")
    path.mkdir(parents=True, exist_ok=False)
    for name in ("database", "config"):
        source = root / name
        if not source.is_dir():
            continue
        for entry in source.iterdir():
            if not entry.is_file() or entry.is_symlink() or entry.name.endswith(("-wal", "-shm")):
                continue
            dest = path / name / entry.name
            dest.parent.mkdir(exist_ok=True)
            if name == "database" and entry.suffix in (".db", ".sqlite", ".sqlite3"):
                with closing(sqlite3.connect(entry)) as source_db, closing(sqlite3.connect(dest)) as dest_db:
                    source_db.backup(dest_db)
            else:
                shutil.copy2(entry, dest)
    return path


def update(port: int):
    if git_text("status", "--porcelain"):
        raise RuntimeError("The checkout has local changes. Commit or save them before updating.")
    git_text("rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}")
    previous = git_text("rev-parse", "HEAD")
    if read_marker(port) or health(port):
        stop(port)
    recovery = backup()
    print(f"Recovery snapshot: {recovery}; previous code revision: {previous}")
    command(["git", "pull", "--ff-only"])
    setup(port)
    doctor(port, False)


def main() -> int:
    parser = argparse.ArgumentParser(description="Local studio launch and maintenance")
    parser.add_argument("action", choices=["serve", "start", "stop", "doctor", "setup", "update"])
    parser.add_argument("--port", type=int, default=os.getenv("STUDIO_PORT", "18790"))
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--detached-log", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535 or args.port == 18789:
        parser.error("Choose an unprivileged port (1024–65535) other than OpenClaw port 18789.")
    try:
        if args.action == "serve":
            serve(args.port, args.detached_log)
        elif args.action == "start":
            start(args.port, not args.no_browser)
        elif args.action == "stop":
            stop(args.port)
        elif args.action == "doctor":
            doctor(args.port, args.json)
        elif args.action == "setup":
            setup(args.port)
        elif args.action == "update":
            update(args.port)
        return 0
    except (OSError, subprocess.SubprocessError, RuntimeError, ImportError) as exc:
        print(f"Studio: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
