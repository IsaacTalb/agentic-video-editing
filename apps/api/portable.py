"""Versioned, bounded local snapshot transfer. ZIP entries are never extracted by name."""
from hashlib import sha256
from pathlib import Path
from struct import unpack
from tempfile import TemporaryDirectory
from typing import Literal
from uuid import uuid4
from zipfile import BadZipFile, ZIP_STORED, ZipFile

from pydantic import Field, ValidationError, field_validator

from .contract import Episode, ID, MEDIA_EXTENSIONS, Strict
from .file_formats import media_signature, validate_native
from .store import Problem, content_dir, encode, now

MAX_ARCHIVE = 512 * 1024 * 1024
MAX_MANIFEST = 1024 * 1024
MAX_MEMBER = 256 * 1024 * 1024
MAX_MEDIA = 32
CHUNK = 1024 * 1024


class Blob(Strict):
    size: int = Field(ge=1, le=MAX_MEMBER)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class Media(Blob):
    id: str = Field(pattern=ID)
    category: str
    name: str = Field(min_length=1, max_length=200)

    @field_validator("name")
    @classmethod
    def filename_only(cls, value):
        if any(ord(c) < 32 or c in "/\\" for c in value):
            raise ValueError("Asset name must be a local filename")
        return value


class Manifest(Strict):
    schemaVersion: Literal[1]
    sourceProjectId: str = Field(pattern=ID)
    sourceRevision: int = Field(ge=1)
    episode: Episode
    openReel: Blob | None = None
    media: list[Media] = Field(max_length=MAX_MEDIA)


def scratch(workspace):
    folder = content_dir(workspace.root, "temp")
    folder.mkdir(exist_ok=True, mode=0o700)
    return folder


def transfer(source, output, size):
    digest, total, head = sha256(), 0, bytearray()
    while chunk := source.read(CHUNK):
        total += len(chunk)
        if total > size:
            raise Problem(422, "Snapshot entry does not match its declared size.")
        if len(head) < CHUNK:
            head.extend(chunk[: CHUNK - len(head)])
        digest.update(chunk)
        output.write(chunk)
    if total != size:
        raise Problem(422, "Snapshot entry does not match its declared size.")
    return digest.hexdigest(), bytes(head)


def write_snapshot(workspace, pid, revision, asset_ids, output):
    if len(asset_ids) > MAX_MEDIA or len(set(asset_ids)) != len(asset_ids):
        raise Problem(422, "Choose up to 32 distinct local media IDs.")
    project = workspace.project(pid, revision)
    native, files, media = None, [], []
    if project["hasOpenReel"]:
        with workspace.connection() as con:
            stored = workspace._native(con, pid, revision)
        path = content_dir(workspace.root, "projects", "native-packages", stored)
        if not path.is_file():
            raise Problem(404, "The saved OpenReel package is missing.")
        native = Blob(size=path.stat().st_size, sha256=stored.removesuffix(".oreel"))
        files.append(("timeline.oreel", path, native))
    for index, ident in enumerate(asset_ids):
        row, path = workspace.media_file(ident)
        item = Media(**{k: row[k] for k in ("id", "name", "category", "size", "sha256")})
        media.append(item)
        files.append((f"media/{index}", path, item))
    manifest = Manifest(schemaVersion=1, sourceProjectId=pid, sourceRevision=revision,
                        episode=project["episode"], openReel=native, media=media)
    metadata = encode(manifest.model_dump()).encode("utf-8")
    if len(metadata) > MAX_MANIFEST or sum(entry.size for _, _, entry in files) + len(metadata) > MAX_ARCHIVE - 65536:
        raise Problem(413, "The snapshot would exceed 512 MiB; select fewer files.")
    with ZipFile(output, "x", compression=ZIP_STORED, allowZip64=False) as archive:
        archive.writestr("manifest.json", metadata)
        for name, path, expected in files:
            with path.open("rb") as source, archive.open(name, "w") as target:
                digest, _ = transfer(source, target, expected.size)
            if digest != expected.sha256:
                raise Problem(409, "A stored original no longer matches its recorded hash.")


def read_snapshot(workspace, source):
    """Validate every byte in isolated staging before creating a project or registering assets."""
    try:
        # Our writer emits a single-disk non-Zip64 file with no archive comment.
        # Bound the central directory before ZipFile reads it into memory.
        with source.open("rb") as raw:
            total_size = raw.seek(0, 2)
            if not 22 < total_size <= MAX_ARCHIVE:
                raise Problem(422, "The snapshot file size is invalid.")
            raw.seek(-22, 2)
            signature, disk, directory_disk, entries_on_disk, count, size, offset, comment_size = unpack(
                "<4s4H2IH", raw.read(22)
            )
            if (signature != b"PK\x05\x06" or disk or directory_disk or comment_size
                    or not 1 <= count == entries_on_disk <= MAX_MEDIA + 2
                    or not 1 <= size <= 16384 or offset + size != total_size - 22):
                raise Problem(422, "The snapshot directory does not match the Studio format.")
        with ZipFile(source) as archive, TemporaryDirectory(prefix="snapshot-", dir=scratch(workspace)) as folder:
            records = archive.infolist()
            entries = {x.filename: x for x in records}
            if len(records) != len(entries) or not 1 <= len(records) <= MAX_MEDIA + 2:
                raise Problem(422, "The snapshot contains an invalid entry list.")
            if any(e.compress_type != ZIP_STORED or e.flag_bits & 1 or
                   not 0 < e.file_size <= MAX_MEMBER or e.file_size != e.compress_size for e in records):
                raise Problem(422, "Snapshot entries must be nonempty, stored and unencrypted.")
            if sum(e.file_size for e in records) > MAX_ARCHIVE - 65536:
                raise Problem(413, "Snapshot contents exceed the local limit.")
            if "manifest.json" not in entries or entries["manifest.json"].file_size > MAX_MANIFEST:
                raise Problem(422, "Snapshot manifest is missing or too large.")
            with archive.open("manifest.json") as raw:
                metadata = raw.read(MAX_MANIFEST + 1)
            manifest = Manifest.model_validate_json(metadata)
            expected = {"manifest.json"}
            expected.update(f"media/{i}" for i, _ in enumerate(manifest.media))
            if manifest.openReel:
                expected.add("timeline.oreel")
            if set(entries) != expected or len({m.id for m in manifest.media}) != len(manifest.media):
                raise Problem(422, "Snapshot entries do not match the manifest.")
            staged = []
            for index, media in enumerate(manifest.media):
                ext = Path(media.name).suffix.lower()
                if ext not in MEDIA_EXTENSIONS.get(media.category, set()):
                    raise Problem(415, "An asset has an unsupported format.")
                dest = Path(folder) / str(index)
                head = stage(archive, f"media/{index}", dest, media)
                if not media_signature(head, ext, media.size):
                    raise Problem(415, "An asset does not match its declared format.")
                staged.append((media, ext, dest))
            native = None
            if manifest.openReel:
                dest = Path(folder) / "timeline.oreel"
                stage(archive, "timeline.oreel", dest, manifest.openReel)
                validate_native(dest, manifest.openReel.size)
                native = (manifest.openReel, dest)
            return install(workspace, manifest, staged, native)
    except (BadZipFile, ValidationError, UnicodeError, NotImplementedError, RecursionError, RuntimeError) as exc:
        raise Problem(422, "The file is not a valid Studio snapshot.") from exc


def stage(archive, key, dest, expected):
    if archive.getinfo(key).file_size != expected.size:
        raise Problem(422, "Snapshot entry does not match its declared size.")
    with archive.open(key) as raw, dest.open("xb") as output:
        digest, head = transfer(raw, output, expected.size)
    if digest != expected.sha256:
        raise Problem(422, "Snapshot entry failed its content hash check.")
    return head


def install(workspace, manifest, staged, native):
    """Install all staged entries under generated names in one DB transaction."""
    pid, timestamp = uuid4().hex, now()
    episode = manifest.episode.model_dump()
    mappings = {}
    with workspace.connection() as con:
        con.execute("BEGIN IMMEDIATE")
        written = []
        try:
            con.execute("INSERT INTO projects VALUES (?,?,1,0,?)", (pid, episode["title"], timestamp))
            con.execute("INSERT INTO versions VALUES (?,1,?,?)", (pid, timestamp, encode(episode)))
            if native:
                record, staged_file = native
                stored = record.sha256 + ".oreel"
                folder = content_dir(workspace.root, "projects", "native-packages")
                folder.mkdir(exist_ok=True, parents=True, mode=0o700)
                target = content_dir(folder, stored)
                if not target.exists():
                    staged_file.replace(target)
                    written.append(target)
                else:
                    verify_original(target, record)
                con.execute("INSERT INTO native_revisions VALUES (?,1,?)", (pid, stored))
            for media, ext, staged_file in staged:
                folder = content_dir(workspace.root, "library", "originals")
                folder.mkdir(exist_ok=True, parents=True, mode=0o700)
                row = con.execute("SELECT * FROM assets WHERE category=? AND sha256=?",
                                  (media.category, media.sha256)).fetchone()
                if row is None:
                    ident = uuid4().hex
                    stored = ident + ext
                    target = content_dir(folder, stored)
                    staged_file.replace(target)
                    written.append(target)
                    con.execute("INSERT INTO assets VALUES (?,?,?,?,?,?,?)",
                                (ident, media.name, media.category, stored, media.size, media.sha256, timestamp))
                else:
                    ident = row["id"]
                    verify_original(content_dir(folder, row["stored"]), media)
                mappings[media.id] = ident
            con.commit()
        except BaseException:
            for target in written:
                target.unlink(missing_ok=True)
            raise
    return {"project": workspace.project(pid), "assetMap": mappings,
            "sourceRevision": manifest.sourceRevision}


def verify_original(path, record):
    if not path.is_file() or path.stat().st_size != record.size:
        raise Problem(409, "An existing original is missing or changed; restore it before importing.")
    digest, remaining = sha256(), record.size
    with path.open("rb") as source:
        while remaining and (chunk := source.read(min(CHUNK, remaining))):
            remaining -= len(chunk)
            digest.update(chunk)
        if remaining or source.read(1) or digest.hexdigest() != record.sha256:
            raise Problem(409, "An existing original no longer matches its recorded hash.")
