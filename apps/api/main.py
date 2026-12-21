"""Loopback Studio API: versioned projects, offline jobs, local media."""
import asyncio
from contextlib import asynccontextmanager
from hashlib import sha256
import mimetypes
from pathlib import Path, PurePosixPath
import secrets
import shutil
import time
from uuid import uuid4

from fastapi import FastAPI, File, Form, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.background import BackgroundTask

from apps.worker.queue import Queue
from . import settings
from .contract import Archive, CaptionEdit, Duplicate, Edit, Episode, JobRequest, MEDIA_EXTENSIONS, Restore
from .file_formats import media_signature, validate_native
from .local_planner import router as planner_router
from .portable import MAX_ARCHIVE, read_snapshot, scratch, write_snapshot
from .store import OUTPUT_TYPES, Problem, Store, content_dir, fingerprint

MAX_UPLOAD = 256 * 1024 * 1024
MAX_JSON = 1024 * 1024
SESSION_COOKIE = "studio_session"
SESSION_TTL = 8 * 60 * 60
EDITOR_HEADERS = {
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Embedder-Policy": "require-corp",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self' 'wasm-unsafe-eval' blob:; "
        "connect-src 'self' blob:; worker-src 'self' blob:; img-src 'self' blob: data:; "
        "media-src 'self' blob: data:; font-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; "
        "frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    ),
}
MEDIA_TYPES = {
    ".mp4": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm",
    ".wav": "audio/wav", ".mp3": "audio/mpeg", ".ogg": "audio/ogg", ".flac": "audio/flac",
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp",
    ".glb": "model/gltf-binary", ".srt": "text/plain", ".vtt": "text/vtt",
}


def render_ready():
    try:
        from integrations.ffmpeg.render import render_episode
        return bool(callable(render_episode) and shutil.which("ffmpeg") and shutil.which("ffprobe"))
    except ImportError:
        return False


def error_response(code, detail, data=None):
    return JSONResponse({"detail": detail, **(data or {})}, status_code=code)


@asynccontextmanager
async def lifespan(application):
    application.state.store = Store(settings.data_root())
    application.state.key = settings.cli_secret(create=True)
    application.state.sessions = {}
    queue = Queue(application.state.store)
    queue.thread.start()
    try:
        yield
    finally:
        queue.stop.set()
        await asyncio.to_thread(queue.thread.join, 10)


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(planner_router)


def store(request):
    return request.app.state.store


@app.exception_handler(Problem)
async def problem(_request, error):
    return error_response(error.code, error.detail, error.data)


@app.exception_handler(RequestValidationError)
async def validation(_request, error):
    fields = [{"field": ".".join(str(component) for component in issue["loc"]), "code": issue["type"]} for issue in error.errors()[:24]]
    return error_response(422, "Input does not match the Studio contract.", {"issues": fields})


@app.middleware("http")
async def protect(request, call_next):
    local = settings.origin()
    if request.headers.get("host") != local.removeprefix("http://"):
        return error_response(403, "Use Studio's printed loopback address.")
    if request.headers.get("sec-fetch-site") in {"cross-site", "same-site"}:
        return error_response(403, "Cross-site requests are not allowed.")
    origin = request.headers.get("origin")
    if origin is not None and origin != local:
        return error_response(403, "Foreign browser origin.")
    path = request.url.path
    protected = path.startswith("/api/") and path != "/api/session"
    if protected:
        authorization = request.headers.get("authorization", "")
        cli = secrets.compare_digest(authorization.encode(), ("Bearer " + request.app.state.key).encode())
        session = request.app.state.sessions.get(request.cookies.get(SESSION_COOKIE))
        valid = bool(session and time.monotonic() < session[1])
        if not (cli or valid):
            return error_response(401, "Open Studio in a browser or use its local CLI.")
        if request.method not in {"GET", "HEAD"}:
            if not cli and (origin != local or not secrets.compare_digest(
                request.headers.get("x-studio-csrf", "").encode(), session[0].encode()
            )):
                return error_response(403, "Browser write requires matching origin and CSRF token.")
            # Clients must declare size. Enforce at most 1 MiB except for streamable multipart media.
            if path == "/api/projects/import":
                limit = MAX_ARCHIVE
            elif path == "/api/media":
                limit = MAX_UPLOAD + 65536
            elif path.endswith("/openreel"):
                limit = MAX_UPLOAD
            else:
                limit = MAX_JSON
            declared = request.headers.get("content-length", "")
            if not declared or not declared.isascii() or not declared.isdigit() or len(declared) > 12:
                return error_response(411, "A valid Content-Length is required.")
            if int(declared) > limit:
                return error_response(413, "Request exceeds the local upload limit.")
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    if path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    if path.startswith("/editor"):
        response.headers.update(EDITOR_HEADERS)
    return response


@app.get("/health")
def health():
    return {"service": "agentic-video-editing", "status": "ok"}


@app.get("/api/session")
async def session(request: Request):
    pool = request.app.state.sessions
    current = time.monotonic()
    for key, (_, expiry) in list(pool.items()):
        if expiry <= current:
            pool.pop(key, None)
    existing = request.cookies.get(SESSION_COOKIE)
    if existing in pool:
        return JSONResponse({"csrf": pool[existing][0]})
    if len(pool) >= 64:
        pool.pop(next(iter(pool)))
    token, csrf = secrets.token_hex(24), secrets.token_hex(24)
    pool[token] = (csrf, current + SESSION_TTL)
    response = JSONResponse({"csrf": csrf})
    response.set_cookie(SESSION_COOKIE, token, httponly=True, samesite="strict", max_age=SESSION_TTL, path="/")
    return response


@app.get("/api/capabilities")
def capabilities():
    return {
        "renderer": render_ready(),
        "editor": (settings.editor_root() / "index.html").is_file(),
        "nativePackageSaveAvailable": (settings.editor_root() / "index.html").is_file(),
        "liveProviders": [],
        "features": ["projects", "revisions", "offline-demo", "immutable-media", "queue", "portable-snapshot-v1", "stock-caption-revisions"],
        "renderScope": "Supported offline templates; native OpenReel edits are not eligible for automated export.",
    }


@app.get("/api/examples/{example_key}")
def example(example_key: str):
    # Only committed stock templates, never an arbitrary caller-provided file.
    source = {"space": "space.json", "gear": "gear.json", "three-voices": "three-voices.json", "stickman": "stickman.json"}.get(example_key)
    if source is None:
        raise Problem(404, "That studio example is not available.")
    return Episode.model_validate_json((settings.REPO / "examples" / source).read_bytes()).model_dump()


@app.get("/api/projects")
def projects(request: Request):
    return {"projects": store(request).projects()}


@app.post("/api/projects", status_code=201)
def create_project(request: Request, episode: Episode):
    return store(request).create(episode.model_dump())


@app.post("/api/projects/import", status_code=201)
async def import_project_snapshot(request: Request):
    if request.headers.get("content-type") != "application/zip":
        raise Problem(415, "Send a Studio project snapshot as application/zip.")
    workspace = store(request)
    path = content_dir(scratch(workspace), uuid4().hex + ".zip")
    total = 0
    try:
        with path.open("xb") as file:
            async for chunk in request.stream():
                total += len(chunk)
                if total > MAX_ARCHIVE:
                    raise Problem(413, "Snapshot exceeds 512 MiB.")
                file.write(chunk)
        return await asyncio.to_thread(read_snapshot, workspace, path)
    finally:
        path.unlink(missing_ok=True)


@app.get("/api/projects/{project_id}/snapshot")
def project_snapshot(request: Request, project_id: str, revision: int = Query(ge=1),
                     assets: str = Query(default="", max_length=2304)):
    workspace = store(request)
    path = content_dir(scratch(workspace), uuid4().hex + ".zip")
    try:
        write_snapshot(workspace, project_id, revision, assets.split(",") if assets else [], path)
        return FileResponse(path, media_type="application/zip", filename="studio-project.zip",
                            background=BackgroundTask(path.unlink, missing_ok=True))
    except BaseException:
        path.unlink(missing_ok=True)
        raise


@app.get("/api/projects/{project_id}")
def project(request: Request, project_id: str):
    return store(request).project(project_id)


@app.get("/api/projects/{project_id}/versions")
def versions(request: Request, project_id: str):
    return {"versions": store(request).versions(project_id)}


@app.get("/api/projects/{project_id}/versions/{revision}")
def version(request: Request, project_id: str, revision: int):
    return store(request).project(project_id, revision)


@app.patch("/api/projects/{project_id}")
def change_project(request: Request, project_id: str, edit: Edit):
    return store(request).change(project_id, edit.revision, episode=edit.episode.model_dump(), dry_run=edit.dryRun)


@app.post("/api/projects/{project_id}/restore")
def restore_project(request: Request, project_id: str, edit: Restore):
    return store(request).change(project_id, edit.revision, source=edit.sourceRevision)


@app.post("/api/projects/{project_id}/duplicate", status_code=201)
def duplicate_project(request: Request, project_id: str, edit: Duplicate):
    original = store(request).project(project_id)
    episode = original["episode"]
    episode["title"] = edit.title or (episode["title"][:151] + " (copy)")
    return store(request).create(episode, native_from=(project_id, original["revision"]))


@app.post("/api/projects/{project_id}/archive")
def archive_project(request: Request, project_id: str, edit: Archive):
    return store(request).change(project_id, edit.revision, archived=edit.archived)


@app.get("/api/projects/{project_id}/openreel")
def openreel_file(request: Request, project_id: str):
    path, revision = store(request).native_file(project_id)
    return FileResponse(path, media_type="application/octet-stream", headers={"X-Studio-Revision": str(revision)})


@app.put("/api/projects/{project_id}/openreel")
async def save_openreel(request: Request, project_id: str):
    expected = request.headers.get("x-studio-revision", "")
    if not (expected.isascii() and expected.isdigit() and 1 <= len(expected) <= 10 and int(expected) > 0):
        raise Problem(400, "Include the expected X-Studio-Revision.")
    if request.headers.get("content-type") != "application/octet-stream":
        raise Problem(415, "Send the native OpenReel package as application/octet-stream.")
    workspace = store(request)
    scratch = content_dir(workspace.root, "temp")
    scratch.mkdir(exist_ok=True, mode=0o700)
    temporary = content_dir(workspace.root, "temp", uuid4().hex + ".oreel")
    digest, size = sha256(), 0
    try:
        with temporary.open("xb") as file:
            async for chunk in request.stream():
                if size + len(chunk) > MAX_UPLOAD:
                    raise Problem(413, "Native package exceeds 256 MiB.")
                size += len(chunk)
                digest.update(chunk)
                file.write(chunk)
        validate_native(temporary, size)
        project = workspace.save_native(project_id, int(expected), temporary, digest.hexdigest())
        return JSONResponse(project, headers={"X-Studio-Revision": str(project["revision"])})
    finally:
        temporary.unlink(missing_ok=True)


@app.get("/api/projects/{project_id}/plan")
def plan(request: Request, project_id: str):
    project = store(request).project(project_id)
    episode = project["episode"]
    duration, blocked = None, None
    if project["hasOpenReel"]:
        blocked = "Use OpenReel to export this native timeline."
    else:
        try:
            from integrations.ffmpeg.render import build_plan, RenderError
            try:
                layout = build_plan(episode)
                duration = layout[-1]["end"] / episode["fps"]
            except RenderError as error:
                # This preflight only validates local recipe names; no process output is involved.
                blocked = str(error)
        except ImportError:
            blocked = "Offline recipe planner is not installed."
    return {
        "estimatedDurationSeconds": duration, "offlineRenderBlocked": blocked,
        "projectId": project_id, "revision": project["revision"], "inputHash": fingerprint(episode),
        "offline": True, "shots": [{
            "id": shot["id"], "lineIds": [line["id"] for line in shot["lines"]],
            "prop": shot["prop"], "action": shot["action"], "camera": shot["camera"],
            "cues": shot["cues"],
        } for shot in episode["shots"]],
    }


@app.get("/api/media")
def media(request: Request, category: str | None = None):
    return {"media": [x for x in store(request).media() if category is None or x["category"] == category]}


@app.post("/api/media", status_code=201)
async def import_media(
    request: Request, file: UploadFile = File(...), category: str = Form(...),
):
    raw = (file.filename or "").replace("\\", "/")
    name = PurePosixPath(raw).name
    ext = Path(name).suffix.lower()
    if not name or len(name) > 200 or any(ord(c) < 32 for c in name) or ext not in MEDIA_EXTENSIONS.get(category, set()):
        raise Problem(415, "Choose a supported local file for that media category.")
    workspace = store(request)
    scratch = content_dir(workspace.root, "temp")
    scratch.mkdir(exist_ok=True, mode=0o700)
    temporary = content_dir(workspace.root, "temp", uuid4().hex + ".upload")
    digest, total, head = sha256(), 0, bytearray()
    try:
        with temporary.open("xb") as output:
            while chunk := await file.read(1024 * 1024):
                total += len(chunk)
                if total > MAX_UPLOAD:
                    raise Problem(413, "Media exceeds 256 MiB.")
                if len(head) < 1024 * 1024:
                    head.extend(chunk[: 1024 * 1024 - len(head)])
                digest.update(chunk)
                output.write(chunk)
        if not total or not media_signature(bytes(head), ext, total):
            raise Problem(415, "File content does not match the format or uses unsupported external resources.")
        return workspace.add_media(name=name, ext=ext, category=category, size=total, digest=digest.hexdigest(), temp=temporary)
    finally:
        await file.close()
        temporary.unlink(missing_ok=True)


@app.get("/api/media/{asset_id}/file")
@app.head("/api/media/{asset_id}/file")
def media_file(request: Request, asset_id: str):
    row, path = store(request).media_file(asset_id)
    return FileResponse(path, media_type=MEDIA_TYPES[path.suffix], filename=row["name"], content_disposition_type="inline")


def project_caption_state(project):
    from integrations.ffmpeg.render import build_plan, RenderError
    from integrations.ffmpeg.stock_captions import stock_captions

    if project["hasOpenReel"]:
        raise Problem(409, "Edit captions in OpenReel for a native timeline.")
    try:
        state = stock_captions(build_plan(project["episode"]), project["episode"].get("captionTrack"))
    except RenderError:
        raise Problem(409, "Captions need a script supported by the stock renderer.") from None
    return {"revision": project["revision"], **state}


@app.get("/api/projects/{project_id}/captions")
def get_project_captions(request: Request, project_id: str, format: str | None = None):
    from integrations.ffmpeg.stock_captions import subtitle_text

    state = project_caption_state(store(request).project(project_id))
    if format is None:
        return state
    if format not in {"srt", "vtt"}:
        raise Problem(400, "Choose srt or vtt.")
    if state["needsReview"]:
        raise Problem(409, "Review saved captions against the current script before downloading.")
    return Response(subtitle_text(state, format),
                    media_type="text/vtt" if format == "vtt" else "text/plain",
                    headers={"Content-Disposition": f'attachment; filename="captions.{format}"'})


@app.patch("/api/projects/{project_id}/captions")
def save_project_captions(request: Request, project_id: str, edit: CaptionEdit):
    workspace = store(request)
    project = workspace.project(project_id)
    if project["revision"] != edit.revision or project["archived"]:
        raise Problem(409, "Reopen the latest unarchived project before saving captions.")
    state = project_caption_state(project)
    track = edit.track
    if track is not None:
        if track.sourceHash != state["sourceHash"]:
            raise Problem(409, "Review the caption timing against the current script.")
        if any(cue.endFrame > state["durationFrames"] for cue in track.cues):
            raise Problem(422, "A caption extends past the end of the current script.")
    episode = dict(project["episode"], captionTrack=track.model_dump() if track is not None else None)
    return workspace.change(project_id, edit.revision, episode=episode)


def job_view(workspace, job):
    job["files"] = []
    if job["state"] == "succeeded":
        for name in OUTPUT_TYPES:
            path = content_dir(workspace.output(job["id"]), name)
            if path.is_file():
                job["files"].append(name)
    return job


@app.get("/api/jobs")
def jobs(request: Request):
    workspace = store(request)
    return {"jobs": [job_view(workspace, job) for job in workspace.jobs()]}


@app.post("/api/jobs", status_code=202)
def enqueue(request: Request, job: JobRequest):
    if not render_ready():
        raise Problem(503, "The offline renderer needs FFmpeg and ffprobe. Run Studio doctor.")
    workspace = store(request)
    project = workspace.project(job.projectId, job.revision)
    if project["episode"].get("captionTrack") is not None and not project["hasOpenReel"]:
        if project_caption_state(project)["needsReview"]:
            raise Problem(409, "Review saved captions against the current script before rendering.")
    return job_view(workspace, workspace.enqueue(job))


@app.get("/api/jobs/{job_id}")
def job(request: Request, job_id: str):
    workspace = store(request)
    return job_view(workspace, workspace.job(job_id))


@app.post("/api/jobs/{job_id}/cancel")
def cancel(request: Request, job_id: str):
    workspace = store(request)
    return job_view(workspace, workspace.update_job(job_id, "cancel"))


@app.post("/api/jobs/{job_id}/resume")
def resume(request: Request, job_id: str):
    if not render_ready():
        raise Problem(503, "The offline renderer is not available.")
    workspace = store(request)
    return job_view(workspace, workspace.update_job(job_id, "resume"))


@app.get("/api/jobs/{job_id}/files/{name}")
@app.head("/api/jobs/{job_id}/files/{name}")
def output_file(request: Request, job_id: str, name: str, download: bool = False):
    workspace = store(request)
    if name not in OUTPUT_TYPES or workspace.job(job_id)["state"] != "succeeded":
        raise Problem(404, "Finished output not found.")
    path = content_dir(workspace.output(job_id), name)
    if not path.is_file():
        raise Problem(404, "Finished output not found.")
    return FileResponse(path, media_type=OUTPUT_TYPES[name], filename=name, content_disposition_type="attachment" if download else "inline")


@app.get("/editor")
def editor_redirect():
    return RedirectResponse("/editor/")


if (settings.editor_root() / "index.html").is_file():
    app.mount("/editor", StaticFiles(directory=settings.editor_root(), html=True), name="editor")
else:
    @app.get("/editor/")
    def editor_missing():
        return error_response(503, "OpenReel has not been built. See docs/OPENREEL.md.")


@app.get("/")
def studio():
    index = settings.static_root() / "index.html"
    if not index.is_file():
        return error_response(503, "Studio UI assets are missing. Run setup.cmd before launch.")
    return FileResponse(index, media_type="text/html", headers={"Cache-Control": "no-store"})


@app.get("/assets/{name:path}")
def frontend_asset(name: str):
    if "/" in name or "\\" in name:
        raise Problem(404, "Studio asset not found.")
    path = content_dir(settings.static_root(), "assets", name)
    if not path.is_file():
        raise Problem(404, "Studio asset not found.")
    return FileResponse(path, media_type=mimetypes.guess_type(path.name)[0])
