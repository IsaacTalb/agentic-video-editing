"""A user-maintained allowlist for the Windows-native media import CLI."""
from contextlib import contextmanager
import ctypes
import json
import os
from pathlib import Path
import stat

from . import settings
from .store import Problem, content_dir


class ImportScopeError(ValueError):
    pass


def _canonical_local(path: Path) -> Path:
    if not path.is_absolute():
        raise ValueError("An absolute path is required.")
    if os.name == "nt":
        if str(path).startswith(("\\\\", "//")) or not path.drive:
            raise ValueError("Remote or device namespaces are not allowed.")
        # Folder short names can expand on Windows even with no redirection.
        # Check reparse attributes on every component before canonicalizing it.
        for entry in (path, *path.parents):
            if entry.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise ValueError("Reparse points and junctions are not allowed.")
        resolved = path.resolve(strict=True)
        if not resolved.drive or resolved.drive.casefold() != path.drive.casefold():
            raise ValueError("Cross-drive redirection is not allowed.")
        return resolved
    resolved = path.resolve(strict=True)
    if resolved != path:
        raise ValueError("Symbolic links and noncanonical paths are not allowed.")
    return resolved


def import_roots() -> list[Path]:
    try:
        path = content_dir(settings.data_root(), "config", "import-roots.json")
        with path.open("r", encoding="utf-8-sig") as file:
            content = file.read(8193)
        if len(content) > 8192:
            raise ValueError()
        roots = json.loads(content)
        if not isinstance(roots, list) or not 1 <= len(roots) <= 16:
            raise ValueError()
        result = []
        for root in roots:
            if not isinstance(root, str):
                raise ValueError()
            directory = _canonical_local(Path(root))
            if directory.anchor == str(directory) or not directory.is_dir():
                raise ValueError()
            result.append(directory)
        return result
    except (OSError, RuntimeError, ValueError, Problem) as exc:
        raise ImportScopeError("Set the owner-approved import folders in local config/import-roots.json first.") from exc


def _windows_file_path(file) -> Path:
    import msvcrt
    # Compare the actual opened handle, not merely the input string, before any data is read.
    function = ctypes.windll.kernel32.GetFinalPathNameByHandleW
    from ctypes import wintypes
    function.argtypes = [wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD]
    function.restype = wintypes.DWORD
    dest = ctypes.create_unicode_buffer(32768)
    length = function(msvcrt.get_osfhandle(file.fileno()), dest, len(dest), 0)
    if not 0 < length < len(dest) or dest.value.startswith("\\\\?\\UNC\\"):
        raise ImportScopeError("Import requires a normal local file, not a redirected or network path.")
    normalized = dest.value.removeprefix("\\\\?\\")
    return Path(normalized)


@contextmanager
def open_approved_file(value):
    try:
        source = _canonical_local(Path(value).expanduser().absolute())
        root = next((directory for directory in import_roots() if source.is_relative_to(directory)), None)
        valid = bool(root and source != root and source.is_file())
    except (OSError, RuntimeError, ValueError):
        valid = False
    if not valid:
        raise ImportScopeError("Choose a regular file inside an approved folder. Links and junctions are not allowed.")
    try:
        if os.name == "nt":
            with source.open("rb") as file:
                if _windows_file_path(file) != source or not stat.S_ISREG(os.fstat(file.fileno()).st_mode):
                    raise ImportScopeError("Import path was redirected.")
                yield source.name, file
        else:
            # Refuse symbolic links even if directories change between validation and opening.
            with _open_nofollow(source) as file:
                yield source.name, file
    except OSError as exc:
        raise ImportScopeError("Could not open the approved import file.") from exc


@contextmanager
def _open_nofollow(source: Path):
    stack = []
    try:
        stem = os.open(source.anchor, os.O_RDONLY | os.O_DIRECTORY)
        stack.append(stem)
        for segment in source.parts[1:-1]:
            stem = os.open(segment, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=stem)
            stack.append(stem)
        fd = os.open(source.name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=stem)
        with os.fdopen(fd, "rb") as file:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise ImportScopeError("Import requires a regular file.")
            yield file
    finally:
        for fd in reversed(stack):
            os.close(fd)
