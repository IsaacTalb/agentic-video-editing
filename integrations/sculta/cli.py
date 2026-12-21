"""Local, opt-in Sculta prop generation for Studio users and OpenClaw."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Sequence

from .props import KINDS, compile_recipe, generate

MAX_RECIPE_BYTES = 4096
RECIPES = Path(__file__).resolve().parents[2] / "examples" / "sculta"


def load_recipe(path: Path) -> dict:
    def unique_keys(pairs):
        fields = {}
        for key, value in pairs:
            if key in fields:
                raise ValueError(f"Duplicate JSON field: {key}")
            fields[key] = value
        return fields

    if not path.is_file():
        raise ValueError("Choose an existing local JSON recipe file.")
    with path.open("rb") as stream:
        content = stream.read(MAX_RECIPE_BYTES + 1)
    if len(content) > MAX_RECIPE_BYTES:
        raise ValueError("Recipe JSON must be 4 KiB or smaller.")
    return json.loads(content.decode("utf-8-sig"), object_pairs_hook=unique_keys)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="studio.cmd props",
        description="Validate a restricted prop recipe or generate a reusable GLB and preview with Sculta.",
    )
    actions = parser.add_subparsers(dest="action", required=True)
    for name, description in (
        ("validate", "Check a recipe without invoking Sculta"),
        ("generate", "Generate a prop in a new output directory"),
    ):
        action = actions.add_parser(name, help=description)
        action.add_argument("--json", action="store_true", help="print a compact JSON result")
        source = action.add_mutually_exclusive_group(required=True)
        source.add_argument("--recipe", type=Path, help="local JSON file")
        source.add_argument("--preset", choices=KINDS, help="bundled example recipe")
        if name == "generate":
            action.add_argument("--out", type=Path, required=True, help="new output directory (never overwritten)")
    args = parser.parse_args(argv)
    try:
        recipe = load_recipe(args.recipe if args.recipe is not None else RECIPES / f"{args.preset}.json")
        if args.action == "validate":
            compile_recipe(recipe)
            result = {"valid": True, "kind": recipe["kind"], "geometryOnly": True}
        else:
            result = generate(recipe, args.out)
        print(json.dumps(result, separators=(",", ":") if args.json else None))
        return 0
    except subprocess.TimeoutExpired:
        print("Sculta prop: the local Sculta process timed out.", file=sys.stderr)
    except subprocess.CalledProcessError as exc:
        print(f"Sculta prop: the local Sculta process failed (exit {exc.returncode}).", file=sys.stderr)
    except (ValueError, OSError, RecursionError) as exc:
        print(f"Sculta prop: {exc}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
