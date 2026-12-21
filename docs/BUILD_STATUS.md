# Build status

This is the first offline milestone, not all of v1. The production brief and every acceptance target are in [PRODUCT_SPEC.md](PRODUCT_SPEC.md). No app has been hosted and no changes were made to OpenClaw.

| Phase | Delivered in this milestone | What remains |
| --- | --- | --- |
| 00 | Pinned real OpenReel source and local build/bridge | See OpenReel evidence below; Windows and codec coverage are separate |
| 01 | Loopback launcher, Windows entry points, dependency pins, read-only doctor, safe update | Physical Windows laptop and GPU acceptance |
| 02 | SQLite projects, immutable revisions, optimistic edits, archive/duplicate/restore, persistent jobs | Portable project packaging and full managed data migration |
| 03 | Studio workspace with project/task state, script, storyboard, cast, Media/Sound, editor entry, caption and render review | See browser evidence below |
| 04 | Local file picker/import, protected streaming, SHA-256 deduplication, audition, GLB preview | Full collection versioning, relinking, waveforms and transcoded proxies |
| 05 | Editable script and shots with change review, slot mapping, lock conflicts, opt-in LM Studio idea proposals with explicit review/create | Live model, take-cache/retime integration, richer split/merge and timeline locks |
| 06 | Optional standalone Gemini speech adapter with mocked budget, cache and voice tests | UI/worker opt-in integration and owner-authorized call |
| 07 | Original offline illustration assets, reusable Sculta mesh experiment and trusted Blender gear template | Full character rigs, rigged animation/export of complete episodes |
| 08 | Provider-free draft/standard/full-HD profiles, per-shot checkpoints and cancellation | Blender render queue, per-frame recovery, device benchmarks |
| 09 | Local WAV audition and deterministic offline mix/stems; synthetic demo cues clearly marked | Openverse, Earshot production integration and editorial controls |
| 10 | SRT/VTT/soft captions and approximate offline timing, optional local Whisper adapter | Real local model run and interactive caption timing/text edits |
| 11 | Native package persistence, optimistic revision guard and real editor build bridge | Full project-to-editor relinking, native effect/export parity, agent cut automation |
| 12 | Render queue, review/download, QA metadata, FFmpeg probe and full decode | Master/captioned variants, rights checks, portable export and final visual QA |
| 13 | Narrow CLI, episode schema, offline handoff and revision-aware writes | Remaining voice/caption/native-timeline CLI commands |
| 14 | Three original sample episodes, dependency locks and test harness | Full release acceptance on Isaac's laptop |
| 15 | Intentionally deferred | No ComfyUI/Wan/LTX install or testing |

## Evidence and next steps

See [Render checks](RENDER.md), [API](API.md), [OpenReel](OPENREEL.md), [Windows](WINDOWS.md), and [OpenClaw operation](OPENCLAW.md).

The draft uses original procedural art and synthetic timing audio, not a speech provider or a full rigged 3D performance. The FFmpeg draft renderer does not silently reproduce native timeline effects. If the requested output depends on native edits, use the native editor export and verify it independently.

Run the offline demo before enabling an adapter. Next: finish the pinned editor web build and verify the native round trip; then bring up the pinned checkout on Windows and run the same independent smoke tests. Do not enter any live API key into chat.

### Offline milestone checks

- Isolated Python environment with exact dependency pins and `pip check`; headless Chromium with the real FastAPI service demonstrated creation, revision conflict checks, save/reload, restore, WAV import and a playable draft. Layouts checked at 1366×768, 1920×1080 and 390×844.
- `python -m scripts.smoke`: occupied-port refusal, stale owner marker refusal, double start, CLI draft and QA, shutdown, restart, and preserved project/job state in a directory containing spaces and Unicode.
- `python -m unittest discover -s tests`: unit/integration suite passes, optional Sculta test skipped by default; separate Sculta opt-in check passed on the same host.
- Playable fixture checks: short rooftop draft 360×640 at 12 fps; standards gear 720×1280 at 24 fps (6.333 s); full-HD drop 1080×1920 at 24 fps (2.333 s); 48 kHz AAC and full decode. Attached early rooftop studio preview: 7.917 s, 95 frames. These are demo renders with test audio; not intended as final shorts.
- Blender 4.3.2 CPU proof: editable 12/24-tooth gear file and a rendered still; verified opposite 2:1 rotations. It is a geometry/animation demo, not a full character-render pipeline.
- No physical Windows/Edge, GPU, real Gemini, real Whisper model, or live local-model endpoint test was performed. Check CI separately from the tests listed here.

An early CI run revealed two portability issues: legitimate Windows short-name paths were rejected by CLI import, and an FFmpeg version used a different container time base. The correction preserves reparse-point rejection and asserts exact frames plus a small duration tolerance. See the latest workflow for OS-specific results.

The improved A Little Space example is available from Projects as an editable copy. Its illustrated story uses distinct camera framing, a rotating faceted star, action-specific effects and four bundled synthetic speech takes. Native OpenReel and on-device GPU verification are still separate.

### Editorial planning layer

The repository includes a workspace-scoped OpenClaw skill, independent social-video briefs, examples and a no-server CLI preflight. It checks hook variants, frame timing, a planned payoff, missing media, claim/source evidence and rights/attribution declarations. The checker does not validate the truth or license of a declaration, analyze a finished video, or predict engagement. Actual OpenClaw skill loading on the laptop, native OpenReel export and new subject generation remain separate.


### Production asset workflows

- Sculta is the primary prop modeler; reviewed presets produce validated, reusable GLBs and static previews. Media previews current assets; the stock video renderer does not animate arbitrary GLBs.
- Gemini CLI planning is offline and the provider is disabled by default. Live generation is opt-in, budgeted, and supplies local WAV takes for editorial review. No real Gemini call was made in this verification.
- Transition SFX are original local 48 kHz WAV presets with explicit cut anchors. The Sound workspace can filter, audition, measure, and download originals. Importing a cue does not automatically change a timeline.
- Launcher waits for its owned log and installation lock to close before reporting shutdown. Hosted Windows workflow remains separate from on-device validation.
