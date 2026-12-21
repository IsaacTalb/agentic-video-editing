"""Narrow authenticated client for the local Studio. No arbitrary process commands."""
from argparse import ArgumentParser
from hashlib import sha256
import http.client
import json
import os
from pathlib import Path
import shutil
import sys
from urllib.parse import quote, urlencode
from uuid import uuid4

from . import settings
from .contract import CATEGORIES
from .import_scope import ImportScopeError, open_approved_file, import_roots, _canonical_local
from .portable import MAX_ARCHIVE


class ClientError(Exception):
    def __init__(self, detail, code=1):
        super().__init__(detail)
        self.code = code


def _preflight(connection):
    connection.request("GET", "/health")
    health = connection.getresponse()
    if health.status != 200:
        raise ClientError("This port is not serving Agentic Video Editing. Run Studio doctor.")
    result = json.loads(health.read(4097))
    if not isinstance(result, dict) or result.get("service") != "agentic-video-editing":
        raise ClientError("This port is not serving Agentic Video Editing. Run Studio doctor.")


def _response(connection):
    response = connection.getresponse()
    raw = response.read(4 * 1024 * 1024 + 1)
    if len(raw) > 4 * 1024 * 1024:
        raise ClientError("The local API response is too large.")
    result = json.loads(raw)
    if response.status >= 400:
        raise ClientError(result.get("detail", "Studio rejected the request."), 3 if response.status in (401, 403, 409) else 2)
    return result


def request(method, path, data=None):
    try:
        token = settings.cli_secret(create=False)
        connection = http.client.HTTPConnection("127.0.0.1", settings.port(), timeout=15)
        try:
            _preflight(connection)
            payload = json.dumps(data, ensure_ascii=False).encode("utf-8") if data is not None else None
            connection.request(method, path, body=payload, headers={
                "Authorization": "Bearer " + token,
                "Content-Type": "application/json",
            })
            return _response(connection)
        finally:
            connection.close()
    except (OSError, http.client.HTTPException):
        raise ClientError("Studio could not be reached. Run start.cmd and use the same configured port and data root.") from None
    except (ValueError, RuntimeError):
        raise ClientError("Studio returned invalid data or its local configuration is not readable.") from None


def media_upload(path, category):
    try:
        with open_approved_file(path) as (name, file):
            size = os.fstat(file.fileno()).st_size
            if not 0 < size <= 256 * 1024 * 1024:
                raise ClientError("Choose a nonempty file no larger than 256 MiB.")
            if any(ord(c) < 32 for c in name):
                raise ClientError("Filename contains invalid control characters.")
            boundary = uuid4().hex
            label = name.replace("\\", "\\\\").replace('"', '\\"')
            head = (f'--{boundary}\r\nContent-Disposition: form-data; name="category"\r\n\r\n{category}\r\n'
                    f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{label}"\r\n'
                    'Content-Type: application/octet-stream\r\n\r\n').encode("utf-8")
            tail = f"\r\n--{boundary}--\r\n".encode("ascii")
            token = settings.cli_secret(create=False)
            connection = http.client.HTTPConnection("127.0.0.1", settings.port(), timeout=30)
            try:
                _preflight(connection)
                connection.putrequest("POST", "/api/media")
                connection.putheader("Authorization", "Bearer " + token)
                connection.putheader("Content-Type", "multipart/form-data; boundary=" + boundary)
                connection.putheader("Content-Length", str(len(head) + size + len(tail)))
                connection.endheaders()
                connection.send(head)
                remaining = size
                while remaining:
                    chunk = file.read(min(remaining, 1024 * 1024))
                    if not chunk:
                        raise ClientError("The chosen file changed during import.")
                    connection.send(chunk)
                    remaining -= len(chunk)
                connection.send(tail)
                return _response(connection)
            finally:
                connection.close()
    except ImportScopeError as error:
        raise ClientError(str(error)) from None
    except (OSError, ValueError, RuntimeError, http.client.HTTPException):
        raise ClientError("Media import could not connect or the selected file is no longer available.") from None


def snapshot_import(path):
    try:
        with open_approved_file(path) as (_, file):
            size = os.fstat(file.fileno()).st_size
            if not 0 < size <= MAX_ARCHIVE:
                raise ClientError("Choose a nonempty snapshot no larger than 512 MiB.")
            token = settings.cli_secret(create=False)
            connection = http.client.HTTPConnection("127.0.0.1", settings.port(), timeout=90)
            try:
                _preflight(connection)
                def chunks():
                    remaining = size
                    while remaining:
                        chunk = file.read(min(1024 * 1024, remaining))
                        if not chunk:
                            raise ClientError("The selected file changed during import.")
                        remaining -= len(chunk)
                        yield chunk

                connection.request("POST", "/api/projects/import", body=chunks(), headers={
                    "Authorization": "Bearer " + token,
                    "Content-Type": "application/zip", "Content-Length": str(size),
                })
                return _response(connection)
            finally:
                connection.close()
    except ImportScopeError as error:
        raise ClientError(str(error)) from None
    except (OSError, ValueError, RuntimeError, http.client.HTTPException):
        raise ClientError("Snapshot import could not reach Studio or read the approved file.") from None


def snapshot_export(pid, revision, assets, filename):
    target = None
    wrote = False
    try:
        candidate = Path(filename).expanduser().absolute()
        parent = _canonical_local(candidate.parent)
        invalid_name = any(ord(c) < 32 or c in '<>:"|?*' for c in candidate.name)
        if invalid_name or candidate.is_reserved() or candidate.suffix.lower() != ".zip" or not any(
            parent.is_relative_to(root) for root in import_roots()
        ):
            raise ClientError("Choose a new .zip file in an owner-approved import/export folder.")
        target = parent / candidate.name
        if target.exists() or target.is_symlink():
            raise ClientError("Snapshot destination already exists; choose a new filename.")
        query = urlencode({"revision": revision, "assets": ",".join(assets)})
        connection = http.client.HTTPConnection("127.0.0.1", settings.port(), timeout=90)
        try:
            _preflight(connection)
            connection.request("GET", f"/api/projects/{path_id(pid)}/snapshot?{query}",
                               headers={"Authorization": "Bearer " + settings.cli_secret(create=False)})
            response = connection.getresponse()
            if response.status != 200:
                result = json.loads(response.read(102400))
                raise ClientError(result.get("detail", "Studio could not create the snapshot."), 2)
            size = response.length
            if response.getheader("Content-Type") != "application/zip" or not isinstance(size, int) or not 0 < size <= MAX_ARCHIVE:
                raise ClientError("Studio returned an invalid snapshot response.")
            digest = sha256()
            remaining = size
            with target.open("xb") as file:
                wrote = True
                while remaining:
                    chunk = response.read(min(1024 * 1024, remaining))
                    if not chunk:
                        raise ClientError("Snapshot download was interrupted.")
                    file.write(chunk)
                    digest.update(chunk)
                    remaining -= len(chunk)
            return {"file": str(target), "revision": revision, "size": size, "sha256": digest.hexdigest()}
        finally:
            connection.close()
    except BaseException as error:
        if wrote:
            target.unlink(missing_ok=True)
        if isinstance(error, ImportScopeError):
            raise ClientError(str(error)) from None
        if isinstance(error, (OSError, ValueError, RuntimeError, http.client.HTTPException)):
            raise ClientError("Snapshot export failed; check Studio and the approved destination folder.") from None
        raise


def path_id(value):
    return quote(value, safe="")


def read_episode(path, label="episode"):
    try:
        if path == "-":
            raw = sys.stdin.buffer.read(1024 * 1024 + 1)
        else:
            with Path(path).open("rb") as source:
                raw = source.read(1024 * 1024 + 1)
        if len(raw) > 1024 * 1024:
            raise ClientError(f"{label.capitalize()} JSON exceeds 1 MiB.")
        return json.loads(raw.decode("utf-8-sig"))
    except (OSError, ValueError):
        raise ClientError(f"Choose a readable UTF-8 {label} JSON file.") from None


def render(project_id, revision, quality, key=None):
    key = key or sha256(f"render:{project_id}:{revision}:{quality}".encode()).hexdigest()
    return request("POST", "/api/jobs", {
        "projectId": project_id, "revision": revision, "quality": quality, "idempotencyKey": key,
    })


def parser():
    cli = ArgumentParser(description="Talk only to this install's loopback video studio. Add --json anywhere for machine-readable output.")
    commands = cli.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor")
    commands.add_parser("editorial", help="Validate a short-form production brief without the server.")
    commands.add_parser("props", help="Build reusable Sculta props locally.")
    commands.add_parser("voice", help="Plan or generate explicitly enabled Gemini speech takes.")
    commands.add_parser("sfx", help="Choose or generate short local transition sounds.")
    commands.add_parser("capabilities")
    projects = commands.add_parser("projects").add_subparsers(dest="action", required=True)
    projects.add_parser("list")
    project = commands.add_parser("project").add_subparsers(dest="action", required=True)
    project.add_parser("create").add_argument("--file", required=True, help="Episode JSON, or - for stdin")
    project.add_parser("import").add_argument("--file", required=True)
    export = project.add_parser("export")
    export.add_argument("--id", required=True)
    export.add_argument("--revision", type=int, required=True)
    export.add_argument("--asset", action="append", default=[], help="Include a local media ID (repeatable).")
    export.add_argument("--out", required=True, help="New ZIP in an owner-approved folder.")
    for action in ("show", "versions", "duplicate", "restore", "archive", "unarchive"):
        sub = project.add_parser(action)
        sub.add_argument("--id", required=True)
        if action == "duplicate":
            sub.add_argument("--title")
        if action in ("restore", "archive", "unarchive"):
            sub.add_argument("--revision", type=int, required=True)
        if action == "restore":
            sub.add_argument("--source-revision", type=int, required=True)
    script = commands.add_parser("script").add_subparsers(dest="action", required=True).add_parser("apply")
    script.add_argument("--id", required=True)
    script.add_argument("--file", required=True)
    script.add_argument("--revision", required=True, type=int)
    script.add_argument("--dry-run", action="store_true")
    media = commands.add_parser("media").add_subparsers(dest="action", required=True)
    media.add_parser("list").add_argument("--type", choices=sorted(CATEGORIES))
    media_import = media.add_parser("import")
    media_import.add_argument("--type", required=True, choices=sorted(CATEGORIES))
    media_import.add_argument("--file", required=True)
    captions = commands.add_parser("captions").add_subparsers(dest="action", required=True)
    captions.add_parser("show").add_argument("--id", required=True)
    caption_apply = captions.add_parser("apply")
    caption_apply.add_argument("--id", required=True)
    caption_apply.add_argument("--revision", required=True, type=int)
    caption_apply.add_argument("--file", required=True, help="Caption track JSON; - reads stdin")
    demo = commands.add_parser("demo")
    demo.add_argument("--offline", action="store_true", required=True)
    demo.add_argument("--quality", choices=("draft", "standard", "final"), default="draft")
    demo.add_argument("--example", choices=("space", "gear", "three-voices", "stickman"), default="space")
    for name in ("render", "produce"):
        sub = commands.add_parser(name)
        sub.add_argument("--id", required=True)
        sub.add_argument("--revision", type=int, required=True)
        sub.add_argument("--quality", choices=("draft", "standard", "final"), default="draft")
        sub.add_argument("--key")
        if name == "produce":
            sub.add_argument("--offline", required=True, action="store_true")
    commands.add_parser("plan").add_argument("--id", required=True)
    jobs = commands.add_parser("jobs").add_subparsers(dest="action", required=True)
    for action in ("show", "cancel", "resume", "list"):
        sub = jobs.add_parser(action)
        if action != "list":
            sub.add_argument("--id", required=True)
    commands.add_parser("qa").add_argument("--id", required=True, help="Completed render job ID")
    return cli


def run(args):
    command = args.command
    if command == "doctor":
        try:
            server = request("GET", "/api/capabilities")
        except ClientError:
            server = None
        sculta_wasm = bool(shutil.which("node")) and (settings.REPO / "integrations/sculta/node_modules/sculta-3d/bin/sculta.mjs").is_file()
        return {"url": settings.origin(), "python": ".".join(map(str, sys.version_info[:3])),
                "tools": {key: bool(shutil.which(key)) for key in ("git", "node", "pnpm", "ffmpeg", "ffprobe", "blender", "sculta")},
                "production": {"scultaLocalDiscovered": sculta_wasm, "transitionSfx": "offline",
                               "geminiOwnerEnabled": os.getenv("STUDIO_GEMINI_TTS_ENABLED") == "1",
                               "geminiKeyConfigured": bool(os.getenv("GEMINI_API_KEY")),
                               "geminiConnectionChecked": False},
                "server": server}
    if command == "capabilities":
        return request("GET", "/api/capabilities")
    if command == "projects":
        return request("GET", "/api/projects")
    if command == "project" and args.action == "create":
        return request("POST", "/api/projects", read_episode(args.file))
    if command == "project" and args.action == "export":
        return snapshot_export(args.id, args.revision, args.asset, args.out)
    if command == "project" and args.action == "import":
        return snapshot_import(args.file)
    if command == "media":
        if args.action == "import":
            return media_upload(args.file, args.type)
        return request("GET", "/api/media" + ("?" + urlencode({"category": args.type}) if args.type else ""))
    if command == "demo":
        ep = settings.REPO / "examples" / (args.example + ".json")
        if not ep.is_file():
            raise ClientError("This offline example has not been installed.")
        project = request("POST", "/api/projects", read_episode(str(ep)))
        return render(project["id"], project["revision"], args.quality, uuid4().hex)
    if command in {"render", "produce"}:
        return render(args.id, args.revision, args.quality, args.key)
    if command == "jobs":
        if args.action == "list":
            return request("GET", "/api/jobs")
        url = "/api/jobs/" + path_id(args.id)
        if args.action == "show":
            return request("GET", url)
        return request("POST", url + "/" + args.action, {})
    if command == "qa":
        return request("GET", "/api/jobs/" + path_id(args.id) + "/files/qa.json")
    url = "/api/projects/" + path_id(args.id)
    if command == "captions":
        if args.action == "show":
            return request("GET", url + "/captions")
        track = read_episode(args.file, "caption track")
        if not isinstance(track, dict):
            raise ClientError("Provide a caption track object with sourceHash and cues.")
        return request("PATCH", url + "/captions", {"revision": args.revision, "track": track})
    if command == "plan":
        return request("GET", url + "/plan")
    if command == "script":
        return request("PATCH", url, {"episode": read_episode(args.file), "revision": args.revision, "dryRun": args.dry_run})
    if args.action in {"show", "versions"}:
        return request("GET", url + ("/versions" if args.action == "versions" else ""))
    if args.action == "duplicate":
        return request("POST", url + "/duplicate", {"title": args.title})
    if args.action == "restore":
        return request("POST", url + "/restore", {"revision": args.revision, "sourceRevision": args.source_revision})
    return request("POST", url + "/archive", {"revision": args.revision, "archived": args.action == "archive"})


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    # Fixed local workflows; never import a module named by untrusted input.
    local_args = [argument for argument in args if argument != "--json"]
    if local_args and local_args[0] in {"editorial", "props", "voice", "sfx"}:
        command = local_args[0]
        if command == "editorial":
            from integrations.editorial.preflight import main as local_main
        elif command == "props":
            from integrations.sculta.cli import main as local_main
        elif command == "voice":
            from integrations.gemini.cli import main as local_main
        else:
            from integrations.audio.cli import main as local_main
        return local_main([*local_args[1:], *(["--json"] if "--json" in args else [])])
    formatted = "--json" not in args
    args = [arg for arg in args if arg != "--json"]
    try:
        result = run(parser().parse_args(args))
        encoder = json.dumps(result, ensure_ascii=False, indent=2 if formatted else None)
        if getattr(sys.stdout, "buffer", None):
            sys.stdout.buffer.write((encoder + "\n").encode("utf-8"))
        else:
            print(encoder)
        return 0
    except ClientError as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=True), file=sys.stderr)
        return error.code


if __name__ == "__main__":
    raise SystemExit(main())
