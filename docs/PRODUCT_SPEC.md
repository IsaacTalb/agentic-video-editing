# Product contract and acceptance tests

This is the requested scope, not a list of features already shipped. See [Build status](BUILD_STATUS.md) for verified behavior and open work.

B   PRODUCT CONTRACT AND FOLDER STRUCTURE
============================================================

USER AND HARDWARE

Target: a single creator on Windows 11, with OpenClaw already running, a laptop-class GPU and 16 GB system RAM. Treat GPU, local LLM and external providers as optional. Support spaces, Unicode, drive letters and non-English locales. Store project titles independently of directory names.

What success looks like

I open the studio in a browser, type an idea or paste a script, choose one to three voices and reuse my cast and locations. I can import a WAV, video or 3D prop, audition effects, change one line, see which shots changed, drag a clip on the timeline, save, close, reopen, review a draft and export. OpenClaw can do the same supported operations through a documented local interface. Projects, renders and source media survive a Git update. No subscription to another video editor is needed.

Architecture decisions

1. Choose OpenReel as the only timeline editor. Use its MIT-licensed local web application and real project model. Preserve attribution. No Remotion, second editor or remote editor website. A project opens from the studio into a locally served editor view with a reliable Back to Studio action. An actual editable timeline and working round trip are mandatory.
2. Use React, TypeScript and Vite for the supporting studio screens, with the verified OpenReel toolchain. Use a Python 3.11 FastAPI backend, SQLite, schema migrations and a persistent local job worker. Serve the built UI and editor locally with one user-facing URL. Use a dedicated static route for editor assets, or a second loopback origin with a validated bridge if necessary. One launcher starts and stops only owned services.
3. OpenClaw is the planner. It writes validated JSON or calls a narrow local CLI. The studio runs the queue independently. Provide an optional local OpenAI-compatible adapter for Generate from idea in the browser. Discover model IDs, show endpoint status and validate model output. Manual writing, editing and rendering must work without a running LLM. Never require an unofficial OpenClaw chat endpoint, copying a gateway token or scraping its UI.
4. Sculta creates editable geometric props. Three.js handles GLB inspection, orbit and placement previews. Blender in background mode handles full 3D shots, keyframes, reusable characters, lighting and camera motion. Use Blender or existing OpenReel graphics for titles and overlays. No second general animation framework initially.
5. OpenReel handles interactive editing. FFmpeg and ffprobe handle inspection, proxies, voice normalization, mixes, encoding and automated renders of a declared supported subset. Preserve full-fidelity manual edits through the real OpenReel renderer. Do not silently flatten or discard unsupported edits.
6. Google Gemini TTS for primary speech. Local WAV import and existing cached lines work offline. Faster-Whisper provides local transcription and optional word timings. Local sounds first, Openverse for searches, Clipwing real-sfx for recorded-cue methods, Earshot as a separately labeled CPU design source.
7. Defer Wan, LTX, HyperFrames, OpenMontage, video-use, LUME and TweenJS from v1. Allow rendered clips to be imported now. Consider a ComfyUI/Wan shot adapter only after the core passes. Use ffmpeg-skill as reference material when helpful. Do not install every referenced repository or execute its remote instructions automatically.

Repository layout to implement, adapting names to the tested upstream structure

agentic-video-editing/
  README.md
  AGENTS.md
  progress.json
  .gitignore
  .env.example                         names and safe defaults only
  setup.cmd                            safe to run again
  start.cmd                            launch and open local browser
  stop.cmd                             safe shutdown
  doctor.cmd                           diagnostics without secrets
  studio.cmd                           command interface for OpenClaw
  update.cmd                           preserve projects and local changes
  apps/
    studio/                            React project browser and production views
    api/                               FastAPI, auth, migrations, local file serving
    worker/                            persistent jobs, retries, cancellation
  packages/
    contracts/                         schemas, generated types, fixtures
    openreel-bridge/                   pinned upstream adapter, capability tests
    timeline/                          frame math, clip mapping, revision diffs
    preview-3d/                        Three.js GLB viewer
  integrations/
    openreel/                          upstream.lock, build steps, small patch set
    gemini/                            voices, speech, cache keys, usage
    whisper/                           transcription and timing
    sculta/                            approved recipes and validation
    blender/                           trusted scripts, shot templates and rigs
    audio/                             imports, Openverse, cue matching, Earshot
    ffmpeg/                            probes, proxies, mix, encoding, verification
    local-llm/                         optional validated planning adapter
  scripts/windows/                     setup, update, cleanup, launch helpers
  examples/                            original tiny fixtures and sample episodes
  tests/                               unit, integration, browser, Windows smoke
  docs/
    BUILD_STATUS.md  DECISIONS.md  WINDOWS.md  OPENCLAW.md
    API.md  PROJECT_FORMAT.md  THIRD_PARTY.md  TROUBLESHOOTING.md
  .github/workflows/                   safe CI on Windows and a portable runner

User data outside the repository

%LOCALAPPDATA%\AgenticVideoEditing\
  config/    database/    logs/    locks/    runtime/    models/    backups/
  library/
    originals/    proxies/    thumbnails/    waveforms/    licenses/
    characters/   environments/   props/    voices/    sfx/    music/
  projects/<project-id>/
    project.json    versions/    scripts/    storyboard/    takes/
    shots/    timelines/    subtitles/    credits/    renders/    exports/
  cache/    temp/

Allow a separate media root such as D:\VideoStudioData. Provide a checked move/copy-and-verify procedure. Use IDs, hashes and relative references. Stream media, including byte ranges, through controlled routes. Never load an entire video into JSON. Raw imports are immutable. Keep originals, project revisions and exports separate from rebuildable caches. Never use a browser's local storage as the only saved copy.

Data model

Use a versioned project envelope with stable project, scene, line, character, take, asset, cue, clip and revision IDs. SQLite tracks jobs, asset usage and current revision pointers. Save immutable snapshots with atomic replace and crash recovery. Preserve the native OpenReel document, a media ID map and a derived list of clips supported by automated rendering. Once edited, the native timeline is authoritative for manual placement and effects. Keep script intent separately. Never rebuild a hand-edited project without a diff and conflict handling.

Define JSON Schemas and example files. Use integer frames for pictures, sample counts for master audio, measured durations and explicit rounding. Timeline intervals include the start and exclude the end. Frame rate is a rational number. Default to 24 fps and 48 kHz output audio. Declare scene order, pauses, cue anchors and transitions explicitly. No untracked randomization. Save generation parameters, model IDs, input hashes, provenance and fixed seeds when available.

Starter episode input, to be accepted by the CLI after setup. This is creative intent, not a native OpenReel project.

{
  "schemaVersion": 1,
  "title": "A Little Space",
  "format": "9:16",
  "fps": 24,
  "cast": [
    {"id":"a","name":"Pip","voiceSlot":1,"character":"demo-teal"},
    {"id":"b","name":"Rue","voiceSlot":2,"character":"demo-orange"}
  ],
  "environment": "demo-rooftop",
  "shots": [
    {"id":"s1","camera":"wide","action":"idle","lines":[
      {"id":"l1","speaker":"a","text":"You said you needed space."},
      {"id":"l2","speaker":"b","text":"A little."}]},
    {"id":"s2","camera":"detail","action":"drop","prop":"demo-star","lines":[
      {"id":"l3","speaker":"a","text":"So I brought you this."}],
      "cues":[{"id":"c1","event":"impact","offsetFrames":0,"query":"tiny bell"}]},
    {"id":"s3","camera":"wide","action":"grow","prop":"demo-star","lines":[
      {"id":"l4","speaker":"b","text":"Did you keep the receipt?","pauseAfterMs":650}]}
  ]
}

============================================================
C   IMPLEMENTATION PROMPTS IN BUILD ORDER
============================================================

Each numbered phase is a runnable instruction to Dot or a continuation agent. Read the product contract and saved status first. The pass criteria are required evidence. Do not make every phase depend on live paid services.

PHASE 00 / Verify the repository and the editor

Read the latest main branch, README, local instructions, existing workflows, git status and remotes. At planning time the target had one README in the inspected commit a51095752781f73bcafce52f1e318854aa812cca. Preserve anything added since. Record upstream commits and licensing. Start the OpenReel evaluation at Augani/openreel-video d2b96d6e331c154eb86ddc9bb6a5527d6205874c, inspected as 2.0.2. Verify it still resolves. Inspect package.json, lockfile, workspaces, Rust/WASM build needs, docs/AGENT-GUIDE.md, docs/AGENT-CAPABILITIES.md and actual import, save and export implementations. Its web and agent-runner workspace packages are private in this snapshot. Do not assume a public npm SDK.

Make a minimal working experiment before designing the rest. Pin a tested upstream checkout under ignored build storage, apply small reviewed local patches or a thin wrapper and retain the license. Automate this from a clean clone with no manual editing of dependencies. Verify precise Node/pnpm compatibility against both the project and package manager. Test base paths, workers, WASM, isolation headers, codecs, desktop Chrome or Edge and asset persistence. Keep upstream builds outside the normal launch loop.

Pass when a local user can import two tiny original clips and one WAV, trim a clip, move it, save, restart, reopen with media linked and export a playable three-second result. Prove at least one edit through programmatic project data. Document exactly which capabilities require a live browser or desktop runtime. If save/reopen fails, repair the adapter. If a native export path is unavailable, demonstrate a limited FFmpeg proof and mark native export pending. Do not replace the selected editor with a mock.

PHASE 01 / Windows bootstrap and diagnostics

Implement root launchers and version locks. Use cmd entry points, quoted paths and Windows-compatible subprocess argument lists. No global execution-policy change, disabled security checks or unrestricted remote script execution. Detect Git, supported Node and pnpm, Python 3.11 virtual environment, native FFmpeg/ffprobe builds with the required filters, Blender, Sculta and available disk. Print actionable errors with exact install sources. Pin dependencies and separate optional downloads. Keep the core demo independent of large models, API keys and GPU hardware.

Bind the free loopback address 127.0.0.1:18790. Detect collisions and show a configurable alternate. Leave 18789 untouched. Wait for health before opening a browser. A second start should reuse the same studio. Log owned PIDs and verify identity at stop. Prevent stale PID termination. Add a doctor report with versions, free disk, optional NVIDIA memory via nvidia-smi when available and a provider status matrix.

Pass on a clean checkout in a Windows path containing a space. Run setup twice, start twice, stop and restart. Test a missing optional tool, occupied port and stale PID. Provide a CI smoke test and a laptop-only check if hardware is unavailable.

PHASE 02 / Projects, persistence and jobs

Implement create, duplicate, rename, archive, restore, version, backup and portable export/import. Give each queued operation a revision, immutable inputs, dependency list, stable deduplication key, timestamps, limits, cancellation and retry rules. Use queued, running, waiting, failed, canceled, interrupted and succeeded states. Recover running jobs after restart, with no duplicate billing. Make scratch files job-specific. Cap expensive jobs at one by default. Persist accessible status updates via SSE or polling. Do not invent percentages.

Use a local process boundary. Bind loopback only. Check Host, Origin and state-changing requests. Use authenticated session and CSRF protection for browser mutations and a per-install secret protected for the local CLI. Keep tokens out of URLs, Git, logs and browser bundles. Disallow arbitrary command execution, arbitrary filesystem reads, path traversal and symlink or junction escapes. Use explicit user-selected import roots. Document the threat model and test invalid origins, bad tokens and malformed projects.

Pass when a saved project survives restart, interrupted jobs recover, duplicate submissions do not create duplicate work, and a stale revision gets a useful conflict response.

PHASE 03 / Browser workspace

Build a desktop production application. Use a compact dark or neutral editing surface, legible labels, accessible contrast, keyboard focus, clear selection, sensible empty states and minimal decorative effects. Include Projects, Script, Storyboard, Cast & Voices, Media, Sound, Editor, Captions, Renders and Settings. Give the current project a persistent name, save state, version history, job indicator, preview and Render Draft button. On smaller screens prioritize script editing, media review and render status. Clearly identify desktop-only editor functions.

A focused screen should have a searchable asset or scene rail, a central preview, a collapsible inspector and an expandable timeline or cue list. Use real data for each control. Hide unfinished actions or show what is missing with a working setup link. No fabricated progress or nonfunctional buttons.

Pass browser tests at 1366 × 768 and 1920 × 1080, plus a narrow-width review. Create, save, reopen and restore a project entirely through the browser. Save screenshots of representative screens using only demo data.

PHASE 04 / Media library and reusable collections

Implement drag-and-drop, file picker, batch import, folder import, local copy, tags, favorites, search, filters, collections, duplicates by content hash, rename, relink, replace as new revision, trash and restore. Keep original names in metadata. Show usage and block permanent deletion of referenced files. Support local MP4, MOV, WebM, WAV, MP3, FLAC, OGG, images, GLB, self-contained glTF or validated resource bundles, SRT and VTT. For unsupported native codecs create FFmpeg proxies and keep originals. Include raw voice takes, ambience, Foley, music and SFX as distinct audio categories.

Show duration, dimensions, codec, file size, source, rights, waveform, thumbnails and click-to-audition controls. Include a Three.js viewer with fit, orbit, reset, turntable and transparent preview. Allow a thumbnail or contact sheet for sets and character poses. Resolve textures locally and reject remote references by default. Importing a .blend file must not enable embedded Python or automatic execution. Provide separate trusted-template registration.

Character records carry model version, palette, proportions, rig type, available actions, face controls, voice preset and preferred camera angles. Environment records carry set version, lighting, prop anchors and camera presets. Pin each episode to the versions it uses. Updating a collection should offer a previewable migration.

Pass by reusing one character, location, prop and WAV in two projects. Updating one must leave the other visually unchanged. Test a missing texture, duplicate import, missing original and a Unicode filename.

PHASE 05 / Editable scripts and storyboard

Implement an idea box, free text and structured shot editor. Support paste, import and export TXT/JSON, speaker selection, inline text edits, scene reorder, split/merge, camera, expression, action, props, voice direction, pauses, sound cues, undo/redo, autosave, restore and comparison. Show estimated duration before speech and measured duration afterward. Users can lock shots, takes, captions, sound placements or timeline ranges. Never silently overwrite a manual edit.

OpenClaw should be able to submit the same episode JSON as the UI. Add optional Generate Outline, Rewrite Selection and Generate Shot List using a validated local model adapter. Limit reads to selected script and allowed library metadata. Validate against known assets and action names. Show missing items as a production list with create, reuse, replace or skip decisions. Produce editable proposals before replacing existing content. No model-generated Python, shell or JavaScript execution.

Pass when editing one line after rendering marks only that take and its actual dependencies stale. Keep unrelated takes and visual sources cached. Recalculate affected timing, ripple only unlocked clips, preserve anchors and show conflicts. Test an offline manual project and a malformed model response.

PHASE 06 / Google Gemini character voices

Offer one narrator by default and a selector for one, two or three distinct voice slots total, including narration. Map each speaker to a slot and allow multiple characters to share one. Each slot has a saved provider voice ID, language, emotional direction and audition phrase. Support preview, save as take, regenerate selected line, compare, choose, lock, silence or local WAV upload. Display which lines will be sent, the selected model and request count. A fourth slot must fail validation in the UI and API.

Use the currently supported Google Gemini TTS API and SDK. Check the project’s available models and voices during setup, allow a model override and report a missing model clearly. At planning time Google's guide shows gemini-3.8-flash-tts through v1beta and a two-speaker dialogue example. Confirm the current API before implementation. For all casts, use one speaker per request by default and assemble takes by measured durations. Never depend on a single three-speaker request. Keep the same casting between scenes. Native paired dialogue is optional only with explicit paired regeneration rules.

Store the key server-side via a local credential store or process environment GEMINI_API_KEY. Do not request it in chat. Disable live calls until the owner enables the provider and sets a request budget. Preview is also a real call. Cache by text, model, voice, direction, language, settings and adapter version. Tolerate rate limits, bound retries and distinguish an unknown paid response from a failed request. Never repeat uncertain charges automatically. Parse the actual returned audio format, including its headers and rate. Keep originals, then convert to 48 kHz editing audio. Derive waveform, activity envelope and timing. The whole local demo works with recorded fixtures.

Pass automated tests for 1, 2 and 3 voices, invalid slot 4, missing credentials, out-of-order responses, cache hits, changed text, changed direction, quota exhaustion and offline reuse. List one explicitly authorized live test for the owner.

PHASE 07 / Script-driven objects, characters and environments

Build an inventory resolver that matches the shot list to the library before creating anything. For an unmet prop, generate an editable, restricted Sculta recipe from approved primitives, dimensions, colors and operations. Show the planned object and let the user preview, revise, regenerate or reuse it. Invoke a pinned verified Sculta binary or npm/WASM distribution without running npx latest per job. Inspect actual syntax and test the selected build. Use strict mode, bound complexity, disable arbitrary file loading, use job-specific paths and enforce timeouts. Save source recipe, version, parameters, preview PNG, GLB, units, material metadata and hash. Reject malformed or empty meshes and warn on implausible dimensions.

Provide two original blocky robot characters with repeatable poses, blink, look, talk, wave, surprise and idle. Build a rooftop and a simple indoor set with stable prop and light anchors. Create at least three reusable props including a star, a token and a table object. Include a 12-tooth/24-tooth gear demonstration using a Blender geometry template where appropriate. The gear rotations are opposite at a two-to-one ratio. Avoid representing a stylized animation as a physical simulation.

Use Three.js for inspection. Use Blender for set assembly, trusted rigid actions, meshes, rigging, keyframes, camera framing, lighting and shot rendering. Preserve transforms and orientation across GLB import. Explain the difference between a static prop and a rigged actor. New actions outside the library require an explicit template or hand animation. Save editable .blend outputs. Use audio-energy mouth animation as the minimum, labeled approximate. Optional visemes can come later.

Pass when a scripted token can be generated in Sculta, viewed in Media, placed on a named anchor, rendered and reused without regeneration in another project. Test the two characters on both sets and compare framing. Missing Sculta may use an identified bundled prop for the demo. It cannot count as a successful live Sculta test.

PHASE 08 / Shot rendering and hardware limits

Build a render worker with a fresh process per job or a bounded reusable process. Support preview still, shot only, changed shots, selected range and whole episode. Produce frame sequences or frame-accurate intermediates, poster frames, review proxies and logs. Save per-shot input hashes and per-frame completion markers. Detect partial or corrupt files, resume valid frames and cleanly stop owned children, including Windows process trees. Preserve enough evidence to retry just the failed shot.

Provide 360×640 at 12 fps for draft preview, 720×1280 at 24 fps for standard and 1080×1920 at 24 fps for final. Also support 16:9 and 1:1 project layouts. Retain master timing in project frames. Map draft samples by absolute time so changing preview fps never halves the duration. Compose for safe areas, choose cameras by subject and avoid stretched media. Query Blender devices and test OptiX before selecting it. Support CPU mode and recover from GPU memory failures with a visible reduced-quality proposal. Never silently reduce a requested final.

Default to one expensive job, CPU transcription, low proxy concurrency and configurable cache limits. Estimate temporary disk use. Notify if LM Studio is occupying the GPU. Save the production plan first. Do not terminate unrelated processes. Optional local LLM unloading requires explicit configuration and a reload plan.

Pass a draft, interruption, resume, retry of one shot and unchanged-shot cache hit. Verify 12 and 24 fps have the same story duration within one output frame. Test no NVIDIA GPU.

PHASE 09 / Sound effects and music

Deliver a Media > Audio collection and a Sound workspace with separate dialogue, ambience, Foley, effect and music tracks. Provide drag to timeline, audition, search, trim, offsets, fades, gain, pan, loop, solo, mute, lock, variant selection and waveform scrubbing. Preserve raw sources and nondestructive settings. Export an editable cue list, isolated stems, optional music-free mix and a final master.

Recorded mode searches owned folders first. Use Clipwing real-sfx as a reference for spotting, matching, transient alignment and critique. Inspect its current license and dependencies before copying or running any part. It expects actual source files. Do not ship a third party's commercial sound pack. Allow real-only mode with empty slots explicitly marked missing. Silence is a valid editorial choice.

Offer an opt-in Openverse search client for audio. Check current endpoint, supported license filters, attribution fields, quotas and authentication. Search metadata by cue description. Show provider, author, title, source landing page, license version, attribution, duration and audition if permitted. Start with CC0 filters. Make CC BY opt-in with credit generation. Require review of unverified or restricted material before final use. Keep the original license evidence and changes with each imported item. Never infer usable rights from a search result alone. Respect rate limits, cache results, handle dead links and provider failures. Validate remote media type, redirect destinations, size, safe public addresses and decoded duration. Keep local-only mode fully functional.

Designed mode offers Earshot in its own pinned CPU environment. Probe earshot doctor and current CLI syntax. Create a few variations from cue text, save the chosen WAV and parameters in Media and label the origin. Do not mix designed sounds into a recorded-only project without permission. Avoid heavyweight listening extras by default.

Automatic spotting outputs scene ID, event ID, anchor type, frame offset, query, desired mood, gain, duration, confidence, source ID and lock flag. Use visible events such as impacts, footsteps and doors. Align the audible transient with the frame, not the start of silence in a sample. Avoid a whoosh on every cut. Highlight masking under speech, repeated samples and clipping. Offer voice-aware ducking, separate mix preview and measured loudness, initially around -16 LUFS integrated and -1.5 dBTP maximum for spoken shorts, adjustable.

Pass offline WAV import, real-only mode without recordings, timed impact, a manual offset surviving retiming, locked replacement, Earshot disabled, network failure, rejected license, credits generation and separate stems. Add optional live checks for one Openverse result and one Earshot variation.

PHASE 10 / Faster-Whisper and caption editing

Use faster-whisper small multilingual on CPU with int8 and word timestamps as the initial configuration. Support configurable model cache, download size notice, cancel, offline reuse and an optional smaller model. Transcribe imported media or clean dialogue stems. Do not transcribe the backing track by default. Keep known script wording for generated speech. Align word timings where possible and flag differences with names or unusual terms. If no ASR model is available, build line cues from take boundaries and mark approximate subdivisions.

Enable inline text correction, split/merge, drag timing, search/replace, speaker colors, two-line limits, safe-area presets, font preview, adjustable size, outline and karaoke highlighting. Include a mobile-oriented word group preset of 3–5 words. Support Unicode, multilingual fonts and correct shaping where installed. Keep user overrides during regeneration and flag timing conflicts. Export UTF-8 SRT, VTT, word timing JSON, optional styled ASS, clean video and burned-caption video.

Pass nonempty cues, valid timestamps, no accidental overlap, punctuation and mixed Unicode round trip, subtitles within duration, import of a recorded clip, manual correction surviving refresh and no duplicate captions.

PHASE 11 / OpenReel browser editor and agent bridge

Expand the phase 00 experiment into the live Editor tab. Provide a project-specific Open in Editor button, native tracks, media relinking by ID, preview proxies, audio waveforms, zoom, playhead, splitting, trim, ordering, undo, redo, captions, volume automation and save. The user should see rendered shots, dialogue, SFX, ambience, music and title or caption layers separately. Where the pinned editor lacks a particular feature, implement a tested extension or disclose the limitation with a nondestructive studio control.

Expose a narrow adapter, with contracts you own, for opening a revision, adding assets, editing clips, reading the timeline, saving revisions, checking capabilities and requesting a supported export. Map the contracts to real, tested upstream APIs. Do not assume that desktop MCP methods exist in the web build. The documented headless runner edits project files. Frame inspection and native rendering need the appropriate live renderer. Do not require a second paid AI provider to make deterministic edits.

Use a schema-validated local bridge with a revision check and acknowledgments. If using postMessage enforce exact source, origin and session. If a browser must stay open, show that requirement and prevent an unannounced job failure. Prefer a supported data or CLI route for OpenClaw. Browser automation is a fallback through accessible controls and stable test IDs. Never rely on screen coordinates or a third-party hosted app.

Translate supported timeline elements into an FFmpeg render plan. Detect unsupported effects before export. Offer native rendering or explicit bake-to-clip with retained originals. Provide a capability matrix for native, automated and unsupported operations. Never silently replace the edited timeline with the initial storyboard.

Pass an agent edit and a manual edit in the same project. Change a cut, move one SFX 6 frames, add an overlay, lock the last shot, edit the first voice line, review the diff and reopen after shutdown. Verify the manual work and heard audio in an exported file. Include a test for a native-only effect and a real stale-tab conflict.

PHASE 12 / Render dashboard and export checks

Show queued jobs, running stage, actual frame or clip counts, measured throughput, ETA where reliable, resource readings where available, last update, errors and recent versions. Allow cancel, retry, resume from checkpoints, compare drafts, download, open output folder locally and export project with media. Never delete originals through cache cleanup. Give a disk estimate and a preview of cleanup targets.

Use original media for final renders. Output H.264 MP4, yuv420p, AAC 48 kHz and faststart by default. Test selected encoder capability. Offer software fallback when NVENC is missing. Export project-name/revision folders with final.mp4, a clean master, captions.srt, captions.vtt, credits.txt, mix.wav, requested stems, editable project, media manifest and a QA report. Make final writes atomic. Never overwrite a past export.

Use ffprobe and a full decode check. Inspect dimensions, duration, fps, audio stream, drift, subtitle bounds, intended silence, missing assets, voice gaps, licensing flags and corrupted frames. Account for encoder padding. Flag unexpected black frames, freezes and peaks for review. Compare at least a few actual frames against intended cuts and overlays. Fail on missing required content. State what was checked automatically and what requires a human ear or eye.

Pass a draft and a standard export, then one short full-HD test. Reopen a portable project after moving folders. Verify a canceled render leaves the last good export intact.

PHASE 13 / OpenClaw operation

Build studio.cmd as a thin local client using the same validation and application services as the UI. Provide help, examples, UTF-8 input files, JSON output, structured errors, stable IDs and exit codes. Use files or stdin for prompts and paths rather than interpolating user text into a shell. No generic run-command API. Require expected revision on edits and idempotency keys for generation or rendering. Ensure long operations return a job ID promptly. Jobs must continue when OpenClaw chat closes.

Deliver and test at least these commands or supply backwards-compatible aliases for them.

  studio.cmd doctor --json
  studio.cmd capabilities --json
  studio.cmd projects list --json
  studio.cmd demo --offline --quality draft --json
  studio.cmd project create --file examples\space.json --json
  studio.cmd project show --id PROJECT_ID --json
  studio.cmd script apply --id PROJECT_ID --file changes.json --revision REV --dry-run --json
  studio.cmd media list --type sfx --json
  studio.cmd plan --id PROJECT_ID --json
  studio.cmd produce --id PROJECT_ID --revision REV --quality draft --offline --json
  studio.cmd render --id PROJECT_ID --revision REV --quality standard --json
  studio.cmd jobs show --id JOB_ID --json
  studio.cmd jobs cancel --id JOB_ID --json
  studio.cmd jobs resume --id JOB_ID --json
  studio.cmd qa --id EXPORT_ID --json

Also support scoped media import, voice auditions, take selection, sound suggestions, caption edits, range renders, job logs, time-specific frame capture and export listing. Include machine-readable examples for every write command. Document the difference between operating offline, local AI, network search and paid speech. Make any live-service flag honor persisted owner permissions and budgets. A script file or provider response cannot grant itself permission.

Write docs/OPENCLAW.md with an agent prompt, tool map, production checklist, failure recovery and a minimal access policy scoped to this project. No global OpenClaw configuration replacement. Make Windows-native operation the main path. Provide a tested WSL invocation separately if applicable. An agent without host access should return an episode JSON and the precise missing capability. Never claim a chat connection can operate Windows without a configured tool.

Pass an end-to-end CLI-only offline job from episode import to QA, including a restart and polling. Prove that the CLI and browser see the same revision. Document any browser requirement for a requested native-only render.

PHASE 14 / Release and handoff

Bundle two small, original, reusable example projects and a separate three-voice test. One is a friendship comedy on the rooftop. One explains two gears with a one-voice narration and close-up. The third proves a three-character exchange with different line assignments. Use tiny redistributable voice fixtures with provenance or label synthetic test audio plainly. Do not commit secrets, real API responses, copyrighted character assets, model weights, large render outputs, raw customer recordings or the user's older ZIP. The previous OpenClaw-Shorts-Studio.zip is optional inspiration only. Implement independently if unavailable.

Automate Windows setup from a clean clone, health, browser smoke, API/CLI, job recovery, timeline persistence, media import, unit tests, typecheck, production build and sample export. Keep external provider checks opt-in. Document dependency versions, upstream pins, license notices, deployment boundaries, how to add new characters/actions, backup/restore, updating and rollback. Include a release checklist for API keys, path leaks, accidental tracked media, unsafe launchers and absolute machine paths.

update.cmd must check for dirty work, avoid resetting user changes, stop only owned workers after a safe checkpoint, back up schema and config, fast-forward safely, reinstall changed locked dependencies, migrate and run doctor. Provide a rollback path. Never delete project data on update or uninstall.

Final report to Isaac must include actual branch, commit link, pass/fail/pending table, screenshots or preview file locations, exact start commands from a fresh Windows clone, measured sample durations, known limits and the next command for OpenClaw. Distinguish a working offline build, a verified browser editor, an authorized live provider test and an on-device GPU test. Only claim the levels actually reached.

OPTIONAL PHASE 15 / After the core release

Do not delay v1 for this. If Isaac requests generative shots later, add a local ComfyUI adapter for Wan 2.2 TI2V-5B with explicit enablement and no automatic model download. Accept a selected first frame or text, save the graph, prompt and seed, use a short low-memory test and run only one GPU-heavy job. Bring results into Media as alternatives. Never overwrite the existing shot, its timing or original Blender source. Pin and inspect each workflow. Treat model-specific generation and extra licenses as optional.

============================================================
