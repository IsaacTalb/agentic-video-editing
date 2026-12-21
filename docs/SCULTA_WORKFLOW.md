# Sculta-first 3D props

Use **Sculta before Blender** for original, solid geometric props: tokens, badges, planets, marker cones, rings, plinths, and clean product placeholders. Reuse a matching Studio Media asset first; generate a new Sculta prop only when the storyboard needs one. Sculta makes the mesh; Studio can orbit the GLB in Media, but the current offline video renderer does **not** place or animate imported GLBs. For an isolated rotating insert, use the offline turntable below. For rigs, deforming characters or keyed camera/lighting use a separately approved 3D production path. This workflow never launches Blender automatically.

## Install once (optional)

From the repo root, after normal Studio setup, run:

```bat
npm --prefix integrations/sculta ci --ignore-scripts --no-audit --no-fund
```

This installs only the lockfile-pinned [Sculta 0.4.7](https://github.com/wrong-nebula/sculta/releases/tag/v0.4.7) WASM CLI. Generation uses this local installation; no cloud service, GPU, API key, or downloading during a job.

## Make, review, then reuse a prop

```bat
studio.cmd props validate --preset ring
studio.cmd props generate --preset ring --out ".build\sculta\ring-v1"
studio.cmd props validate --recipe "examples\sculta\sphere.json"
```

Without the Windows launcher, use `python -m integrations.sculta.cli` with the same arguments. Use a fresh output folder for each revision. Open `preview.png` first. Then drag `prop.glb` into **Studio → Media** with **3D prop** or **Auto-detect**, select the library item and orbit it in the viewer. One file can be reused across projects without a new generation. To avoid ambiguous library labels you can copy `prop.glb` to a descriptive filename before importing. Keep the source bundle and receipt alongside your working assets.

For agent-assisted import, an owner must explicitly set a dedicated local directory in Studio's `config/import-roots.json`; do not allowlist a whole drive, share, or home folder. After reviewing the preview, use the existing import command with an absolute file path inside that approved directory: `studio.cmd media import --type prop --file "C:\Studio Assets\Props\ring-v1.glb"`. The resulting Media entry is an asset, not a rendered shot. For animated edits, import a deliberately rendered clip into OpenReel instead of assuming the GLB is on the timeline.

Each output folder contains:

- `prop.glb`: validated self-contained glTF 2.0 mesh in metres.
- `preview.png`: stock static Sculta preview, not an animation.
- `recipe.json` and `recipe.sculta`: editable JSON and generated DSL for provenance. Regenerate from JSON, not edited DSL.
- `receipt.json`: Sculta version, dimensions/color, units, primitive count, size, preview resolution, and SHA-256 for GLB, preview and canonical JSON recipe (sorted keys, compact separators).

## Make a rotating insert without Blender

1. In **Media**, select an imported, validated GLB such as your Sculta prop.
2. Click **Make turntable clip** and keep the Studio tab visible. Export uses a fixed 3D camera; your orbit and zoom do not affect it.
3. Play the result, then **Download turntable**. In OpenReel, import that video with its native media picker. You can also import it back into the Studio media library for reuse.

The result is a silent 720×1280 two-second VP8 WebM with 48 frames. Slower hardware may take longer to export; frame timing does not change. Keep the editable GLB and recipe: the downloaded video is a flattened shot. Nothing is uploaded, inserted into a timeline automatically, or generated with Blender. If the browser cannot encode, or reports a timeout/WebGL error, retry in a current desktop Chrome or Edge with the tab visible and other 3D apps idle.

To exercise browser recording against a generated ring, follow the Playwright setup in `tests/studio_browser.py`, set `AVE_TEST_SCULTA_GLB` to the absolute `prop.glb` path, and run that script. It checks cancel, download, portrait dimensions, full decode, and visible frame changes.

## Recipe contract for OpenClaw

Give the model only this schema; its reply should be a JSON object with these three fields:

```json
{"kind":"ring","dimensionsMm":[120,120,22],"colorRgb":[196,153,255]}
```

| Kind | Dimension constraints |
| --- | --- |
| `box` | X, Y, Z independently |
| `token`, `cone` | X equals Y (diameter); Z is height |
| `sphere` | X equals Y equals Z (diameter) |
| `ring` | X equals Y (outside diameter); Z is tube diameter, below half X |

Dimensions are integers from 1 to 1200 mm; RGB channels are integers from 0 to 255. The typed recipe cannot contain script, URLs, imports, paths, transforms, process arguments or extra fields. Validate, then generate; a failure means revise the recipe or report the missing pinned dependency. Do not run model-written DSL, install packages from the agent, or switch to Blender silently.

The adapter uses the [pinned CLI's strict evaluation mode](https://github.com/wrong-nebula/sculta/blob/v0.4.7/docs/reference/cli.md). To exercise real WASM export and Media import after one-time installation, run `STUDIO_TEST_SCULTA=1 python -m unittest discover -s tests -p 'test_sculta_workflow.py'` (PowerShell: set `$env:STUDIO_TEST_SCULTA = "1"` before the Python command).
