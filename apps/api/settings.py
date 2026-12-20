"""Local-only configuration, shared by browser service and command client."""
import os
from pathlib import Path
import re
import secrets
from .store import content_dir

REPO = Path(__file__).resolve().parents[2]


def data_root() -> Path:
    explicit = os.environ.get("STUDIO_DATA_ROOT")
    if explicit:
        return Path(explicit).expanduser().resolve()
    if os.name == "nt":
        local = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local")))
        return local / "AgenticVideoEditing"
    return Path(os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local" / "share"))) / "agentic-video-editing"


def port() -> int:
    num = int(os.environ.get("STUDIO_PORT", "18790"))
    if not 1024 <= num <= 65535 or num == 18789:
        raise ValueError("Choose a Studio port from 1024 through 65535 other than OpenClaw's 18789.")
    return num


def origin() -> str:
    return f"http://127.0.0.1:{port()}"


def static_root() -> Path:
    return Path(os.environ.get("STUDIO_STUDIO_STATIC", REPO / "apps" / "studio" / "dist")).resolve()


def editor_root() -> Path:
    return REPO / ".build" / "openreel"


def cli_secret(*, create: bool) -> str:
    folder = content_dir(data_root(), "config")
    path = content_dir(data_root(), "config", "cli-token")
    if create:
        folder.mkdir(exist_ok=True, parents=True, mode=0o700)
        try:
            fd = os.open(path, os.O_WRONLY | os.O_EXCL | os.O_CREAT, 0o600)
        except FileExistsError:
            pass
        else:
            with os.fdopen(fd, "w", encoding="ascii") as key:
                key.write(secrets.token_hex(32))
    if os.name != "nt" and path.stat().st_mode & 0o077:
        raise RuntimeError("Protect the Studio CLI token with chmod 600.")
    secret = path.read_text(encoding="ascii")
    if not re.fullmatch(r"[a-f0-9]{64}", secret):
        raise RuntimeError("The Studio CLI token is invalid.")
    return secret
