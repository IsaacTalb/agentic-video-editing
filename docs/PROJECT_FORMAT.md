# Project format

The input is a UTF-8 JSON **episode**, not a fictional editor project. Start with [space.json](../examples/space.json) and the [product contract](PRODUCT_SPEC.md). IDs are stable within their entity type. Supported layouts are 9:16, 16:9 and 1:1. This version uses 24 fps for master timing. One, two or three voice slots are supported in the contract; characters may share slots.

A stored project has its own generated ID, numbered immutable revisions and archive state. Edits, restores and render submissions identify the expected revision. A dry run computes a diff without writing. Render outputs attach to a job/revision, not to the mutable current title.

The **native** editor archive and media references, when present, are separate from the script. Previewing a script-to-draft must not flatten or replace an editor's timeline. Base edit decisions on the stored revision and the actual editor's features.
