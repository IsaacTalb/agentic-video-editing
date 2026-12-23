# Build status

### Optional 3D motion CLI — Windows, 2026-12-23

Four-shot [cube fixture](MOTION.md): 341 decoded frames, 1080×1920 H.264
30 fps, AAC, 11.40 s container, −13.9 LUFS, Intel D3D11. Local synthetic English
voice and Burmese/English captions. Checked decoded sheet and motion per shot.
54 Python tests passed, 3 skipped (Sculta and Flite); 3 launcher smokes and
Chromium Studio acceptance passed. No live Gemini, RTX benchmark or native
OpenReel round-trip in this check. This is not full release acceptance.

The offline Studio works. Full v1 acceptance is still in progress. The production brief and every acceptance target are in [PRODUCT_SPEC.md](PRODUCT_SPEC.md). No app has been hosted and no changes were made to OpenClaw. See the [expanded scope crosswalk](STUDIO_SCOPE.md) for the requested tools, tabs and remaining acceptance checks.

| Phase | Delivered in this milestone | What remains |
| --- | --- | --- |
| 00 | Pinned real OpenReel source, WASM and revision-bound bridge | Verified native portrait round-trip and WebM export on Linux Chromium; laptop and other codecs are separate |
| 01 | Loopback launcher, Windows entry points, dependency pins, read-only doctor, safe update | Physical Windows laptop and GPU acceptance |
| 02 | SQLite projects, immutable revisions, optimistic edits, archive/duplicate/restore, persistent jobs and scoped portable snapshots | Browser snapshot picker, whole-install history and full managed data migration |
| 03 | Studio workspace with project/task state, script, storyboard, cast, Media/Sound, editor entry, caption and render review | See browser evidence below |
| 04 | Local file picker/import, protected streaming, SHA-256 deduplication, audition, GLB preview | Full collection versioning, relinking, waveforms and transcoded proxies |
| 05 | Editable script and shots with change review, slot mapping, lock conflicts, opt-in LM Studio idea proposals with explicit review/create | Live model, take-cache/retime integration, richer split/merge and timeline locks |
| 06 | Optional standalone Gemini speech adapter with mocked budget, cache and voice tests | UI/worker opt-in integration and owner-authorized call |
| 07 | Original offline illustration assets, reusable Sculta mesh experiment and trusted Blender gear template | Full character rigs, rigged animation/export of complete episodes |
| 08 | Provider-free draft/standard/full-HD profiles, per-shot checkpoints and cancellation | Blender render queue, per-frame recovery, device benchmarks |
| 09 | Local WAV audition and deterministic offline mix/stems; synthetic demo cues clearly marked | Openverse, Earshot production integration and editorial controls |
| 10 | SRT/VTT/soft captions, revision-checked manual editor and CLI, optional local Whisper adapter | Real local ASR model, advanced word timing and font verification |
| 11 | Native package persistence, optimistic revision guard and real editor build bridge | Full project-to-editor relinking, native effect/export parity, agent cut automation |
| 12 | Render queue, review/download, QA metadata, FFmpeg probe and full decode | Clean/burned master variants, final rights and visual QA |
| 13 | Narrow CLI, episode schema, offline handoff and revision-aware writes | Take selection, range/frame operations and native-timeline CLI |
| 14 | Three original sample episodes, dependency locks and test harness | Full release acceptance on Isaac's laptop |
| 15 | Intentionally deferred | No ComfyUI/Wan/LTX install or testing |

## Evidence and next steps

See [Render checks](RENDER.md), [API](API.md), [OpenReel](OPENREEL.md), [Windows](WINDOWS.md), and [OpenClaw operation](OPENCLAW.md).

The draft uses original procedural art and synthetic timing audio, not a speech provider or a full rigged 3D performance. The FFmpeg draft renderer does not silently reproduce native timeline effects. If the requested output depends on native edits, use the native editor export and verify it independently.

Run the offline demo before enabling an adapter. The pinned editor's native portrait fixture now passes on hosted Linux Chromium. Next: bring up the pinned checkout on the physical Windows laptop and run the independent smoke tests. Do not enter any live API key into chat.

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


### Rechecked local launcher and preview

- The isolated Studio served `127.0.0.1:18790`. Its standard offline demo produced a 7.916667-second, 190-frame 720×1280 H.264/AAC MP4 with 48 kHz audio and four subtitle cues, and passed full decode. The launcher stopped just that test instance.
- An actual Sculta ring was imported in Chromium, orbited, exported to a VP8 WebM, and fully decoded at 720×1280 with 48 frames and visible motion. Cancellation was exercised. This is browser-local prop footage, not a rigged character pass or a native timeline import test.

### Portable revision transfer

- The scoped CLI snapshot test exported to a spaced Unicode path, refused overwrite, imported into a fresh data store and reopened the exact episode after restart. API tests also checked the saved OpenReel package and explicitly selected originals byte-for-byte. [Windows and Ubuntu passed](https://github.com/IsaacTalb/agentic-video-editing/actions/runs/50727705438).
- A snapshot is one revision, not a whole-install backup. It does not include prior revisions, renders/jobs, login configuration or unselected files.

### Production asset workflows

- Sculta is the primary prop modeler; reviewed presets produce validated, reusable GLBs and static previews. Media previews current assets and can export a fixed portrait prop turntable clip. The stock storyboard renderer does not animate arbitrary GLBs.
- Gemini CLI planning is offline and the provider is disabled by default. Live generation is opt-in, budgeted, and supplies local WAV takes for editorial review. No real Gemini call was made in this verification.
- Transition SFX are original local 48 kHz WAV presets with explicit cut anchors. The Sound workspace can filter, audition, measure, and download originals. Importing a cue does not automatically change a timeline.
- Launcher waits for its owned log and installation lock to close before reporting shutdown. Hosted Windows workflow remains separate from on-device validation.

### Editable stock captions

- Change text and frame ranges without rewriting the script. A saved override survives restart, is included in a portable revision, and exports as UTF-8 SRT/VTT and a soft track in subsequent stock renders. A conflicting revision or changed dialogue timing is flagged. Captions for a native timeline remain in OpenReel.
- Chromium verified bilingual text and timing save/reload, SRT download, and 390/1366 px layouts. The offline CLI saved an override and reopened it after restart. An independently rendered portrait MP4 decoded the same bilingual cue. No live Whisper model or word-level alignment was tested.

The [hosted native portrait fixture](https://github.com/IsaacTalb/agentic-video-editing/actions/runs/50731088433) exported a playable 3.020-second WebM after restart. Full decode, cut colors, and the audio cue window passed. [Core Windows and Ubuntu](https://github.com/IsaacTalb/agentic-video-editing/actions/runs/50731088591) passed separately.

### Stickman and character motion

- [Stickman Director](CHARACTER_AND_STICKMAN.md) now creates Whiteboard and Neon storyboards with the same saved episode and local render queue. Verified a real browser-created Neon draft, both styles' motion and cue tests, and a 6.000-second Whiteboard draft with 72 encoded frames, subtitle cues, separate stems, and local Flite speech for an edited English line.
- Studio Media played and rendered an original skinned GLB with its embedded Wave animation. Chromium exported 72 portrait frames at 24 fps, with full decode and visible movement. The source is synthetic and not Humanoit; the upstream app did not complete a character export. No external services were used in the local rendering pipeline.
