"""Restricted primitive recipes, compiled to Sculta's Pipe DSL by trusted code."""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path

VERSION = "0.4.7"
KINDS = ("box", "token", "sphere", "cone", "ring")
MAX_GLB = 4 * 1024 * 1024
MAX_PREVIEW = 8 * 1024 * 1024
MAX_PREVIEW_DIMENSION = 2048


def _triplet(value, limit):
    if (not isinstance(value, list) or len(value) != 3 or
            any(type(item) is not int or not 1 <= item <= limit for item in value)):
        raise ValueError(f"Expected three integers between 1 and {limit}.")
    return value


def compile_recipe(recipe: dict) -> str:
    # Only fixed operations: no provider-supplied expression, file or flag.
    if type(recipe) is not dict or set(recipe) != {"kind", "dimensionsMm", "colorRgb"}:
        raise ValueError("Recipe needs kind, dimensionsMm and colorRgb.")
    dx, dy, dz = _triplet(recipe["dimensionsMm"], 1200)
    rgb = recipe["colorRgb"]
    if (not isinstance(rgb, list) or len(rgb) != 3 or
            any(type(c) is not int or not 0 <= c <= 255 for c in rgb)):
        raise ValueError("Expected three RGB integers from 0 to 255.")
    kind = recipe["kind"]
    if kind == "box":
        primitive = f"box({dx}, {dy}, {dz})"
    elif kind == "token" and dx == dy:
        primitive = f"cyl({dx / 2:.1f}, {dz})"
    elif kind == "sphere" and dx == dy == dz:
        primitive = f"sphere({dx / 2:.1f})"
    elif kind == "cone" and dx == dy:
        primitive = f"cone({dx / 2:.1f}, 0, {dz})"
    elif kind == "ring" and dx == dy and 2 * dz < dx:
        # Outside diameter X/Y = 2*(major radius + tube radius).
        primitive = f"torus({(dx - dz) / 2:.1f}, {dz / 2:.1f})"
    else:
        raise ValueError("Choose box, token, sphere, cone or ring. Token/cone/ring require equal X/Y; "
                         "sphere requires equal X/Y/Z; ring thickness must be less than half its diameter.")
    color = ", ".join(f"{v / 255:.6f}" for v in rgb)
    return f'units("mm")\n{primitive} | mat("studio_prop", color=({color}))\n'


def inspect_glb(path: Path) -> dict:
    size = path.stat().st_size
    if not 32 <= size <= MAX_GLB:
        raise ValueError("GLB size invalid.")
    with path.open("rb") as stream:
        magic, version, length = struct.unpack("<4sII", stream.read(12))
        chunk_len, typ = struct.unpack("<I4s", stream.read(8))
        if magic != b"glTF" or version != 2 or length != size or typ != b"JSON" or chunk_len > size - 28:
            raise ValueError("Invalid GLB header.")
        metadata = json.loads(stream.read(chunk_len))
        bin_len, bin_tag = struct.unpack("<I4s", stream.read(8))
        if bin_tag != b"BIN\0" or bin_len == 0 or stream.tell() + bin_len != size:
            raise ValueError("Invalid GLB buffer.")
    if not isinstance(metadata, dict) or metadata.get("asset", {}).get("version") != "2.0":
        raise ValueError("Invalid glTF asset version.")
    for item in (*metadata.get("buffers", []), *metadata.get("images", [])):
        if "uri" in item:
            raise ValueError("External references are disabled.")
    accessors = metadata.get("accessors", [])
    primitives = [primitive for mesh in metadata.get("meshes", []) for primitive in mesh.get("primitives", [])]
    if not 1 <= len(primitives) <= 8:
        raise ValueError("Empty or oversized mesh.")
    for primitive in primitives:
        pos = primitive.get("attributes", {}).get("POSITION")
        if type(pos) is not int or not 0 <= pos < len(accessors):
            raise ValueError("GLB has no vertex positions.")
        if not 3 <= accessors[pos].get("count", 0) <= 100_000 or accessors[pos].get("type") != "VEC3":
            raise ValueError("Invalid mesh vertex count.")
        for field in ("min", "max"):
            extents = accessors[pos].get(field, [])
            if len(extents) != 3 or any(not isinstance(v, (int, float)) or not -2 <= v <= 2 for v in extents):
                raise ValueError("GLB bounds exceed the approved size.")
    return {"primitiveCount": len(primitives), "byteLength": size}


def generate(recipe: dict, output_dir: Path, executable: Path | None = None) -> dict:
    """The absolute executable path is owner configuration, never recipe input."""
    script = compile_recipe(recipe)
    if executable:
        executable = executable.resolve(strict=True)
        if not executable.is_file() or executable.suffix not in ("", ".exe"):
            raise ValueError("Configure a trusted native Sculta executable (not a shell wrapper).")
        command = [str(executable)]
    else:
        node = shutil.which("node")
        cli = Path(__file__).resolve().parent / "node_modules/sculta-3d/bin/sculta.mjs"
        if not node or not cli.is_file():
            raise FileNotFoundError("Install the pinned Sculta project-local dependencies first.")
        command = [node, str(cli)]
    output_dir = output_dir.resolve()
    if output_dir.exists():
        raise FileExistsError("Prop output location already exists.")
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    version = subprocess.run([*command, "--version"], check=True, capture_output=True, timeout=10, text=True)
    if not re.fullmatch(r"sculta\s+(?:v)?" + re.escape(VERSION), version.stdout.strip(), flags=re.IGNORECASE):
        raise ValueError(f"Configure the tested/pinned Sculta version {VERSION}.")
    scratch = Path(tempfile.mkdtemp(prefix=".sculta-", dir=output_dir.parent))
    try:
        props, preview = scratch / "prop.glb", scratch / "preview.png"
        subprocess.run([*command, "eval", "--strict", "--out", str(props), "--render", str(preview)],
                       input=script.encode("ascii"), cwd=scratch, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, check=True, timeout=60)
        summary = inspect_glb(props)
        if not 45 <= preview.stat().st_size <= MAX_PREVIEW:
            raise ValueError("Invalid preview size.")
        with preview.open("rb") as stream:
            if stream.read(16) != b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR":
                raise ValueError("Invalid preview type.")
            width, height = struct.unpack(">II", stream.read(8))
            if not 1 <= width <= MAX_PREVIEW_DIMENSION or not 1 <= height <= MAX_PREVIEW_DIMENSION:
                raise ValueError("Invalid preview dimensions.")
        summary.update({"format": "glTF 2.0", "units": "metres", "recipeUnits": "millimetres",
                        "kind": recipe["kind"], "sculta": VERSION,
                        "dimensionsMm": recipe["dimensionsMm"], "colorRgb": recipe["colorRgb"],
                        "previewPixels": [width, height],
                        "sha256": hashlib.sha256(props.read_bytes()).hexdigest(),
                        "previewSha256": hashlib.sha256(preview.read_bytes()).hexdigest(),
                        "recipeSha256": hashlib.sha256(
                            json.dumps(recipe, sort_keys=True, separators=(",", ":")).encode("ascii")
                        ).hexdigest()})
        (scratch / "receipt.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        (scratch / "recipe.json").write_text(json.dumps(recipe, indent=2) + "\n", encoding="utf-8")
        (scratch / "recipe.sculta").write_text(script, encoding="ascii")
        scratch.rename(output_dir)
        return summary
    finally:
        if scratch.exists():
            shutil.rmtree(scratch)
