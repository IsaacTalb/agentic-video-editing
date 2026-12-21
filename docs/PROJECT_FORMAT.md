# Project format

The input is a UTF-8 JSON **episode**, not a fictional editor project. Start with [space.json](../examples/space.json) and the [product contract](PRODUCT_SPEC.md). IDs are stable within their entity type. Supported layouts are 9:16, 16:9 and 1:1. This version uses 24 fps for master timing. One, two or three voice slots are supported in the contract; characters may share slots.

A stored project has its own generated ID, numbered immutable revisions and archive state. Edits, restores and render submissions identify the expected revision. A dry run computes a diff without writing. Render outputs attach to a job/revision, not to the mutable current title.

The **native** editor archive and media references, when present, are separate from the script. Previewing a script-to-draft must not flatten or replace an editor's timeline. Base edit decisions on the stored revision and the actual editor's features.

## Portable snapshots (version 1)

A Studio snapshot ZIP transfers **one project revision** into a new Studio
data folder. It includes that revision's editable episode, its saved native
OpenReel package (including its embedded media) if present, and only the
separate Media library originals you explicitly include. An imported project
gets a new ID and starts at revision 1. The import receipt maps old Media IDs
to the corresponding IDs in the destination. Never assume a Studio Media
ID is a native timeline clip ID.

```powershell
.\studio.cmd project export --id PROJECT_ID --revision 3 --asset MEDIA_ID --out "D:\StudioTransfer\space.zip" --json
.\studio.cmd project import --file "D:\StudioTransfer\space.zip" --json
```

Both CLI paths must be within an owner-approved folder in the active data
folder's `config/import-roots.json` (see [OpenClaw operation](OPENCLAW.md)).
Repeat `--asset` to include multiple files. Export refuses to overwrite an
existing path. On another installation, choose an approved destination
folder before import. Use the authenticated snapshot API for a client with
its own local file picker.

The archive is capped at 512 MiB, with up to 32 explicit media files (at most
256 MiB each), one bounded manifest and one optional native package. Import
verifies sizes, hashes and supported file formats before creating anything
in the project database. ZIP members are never extracted to their declared
paths. SHA-256 checks are for corruption detection, not a claim of authorship
or safety of user-provided footage. Keep the ZIP private if it contains
private footage or unpublished dialogue.

Snapshots are **not** whole-install backups. They omit earlier revisions,
job outputs, settings, keys, model weights, and unselected shared media.
Import never erases existing project history or triggers rendering.

`captionTrack` is an optional manual subtitle override on a saved stock episode. It stores ordered 24 fps frame intervals and a fingerprint of the script timing. A script edit preserves the old track but may flag it for review. To proceed, recheck or retime the existing cues and save again, or explicitly restore estimates. Changes affect subsequent stock renders only; old exports and native timelines are unchanged.
