# Studio scope and acceptance crosswalk

This clarifies the production stack and workspace plan. The original
[product contract](PRODUCT_SPEC.md) remains the phase checklist, and
[build status](BUILD_STATUS.md) and [progress.json](../progress.json)
distinguish delivered slices from full acceptance.

## Architecture choices

- **Local app:** Studio uses React, TypeScript, Vite, FastAPI and SQLite. It
  serves only loopback, normally `127.0.0.1:18790`. OpenClaw remains separate
  at `127.0.0.1:18789`. Use the scoped CLI with validated episode/revision
  data; don't use a gateway token or an undocumented chat API.
- **Planning:** OpenClaw is the production coordinator. LM Studio's
  OpenAI-compatible endpoint is optional. Qwen3.5 9B is a target local setup,
  not a required model or a live compatibility claim. Manual editing and
  rendering don't require an LLM.
- **Editing and motion graphics:** OpenReel is the only interactive timeline
  editor. Start with its native tools for graphics; incorporate Sculta props
  as reusable sources. Keep script intent separate from native edits. Desktop
  MCP, a project-file runner and native browser export are different
  capabilities; web support for one never proves support for all three.
- **3D:** Prefer Sculta-authored props, scenes and animation where a pinned
  workflow can actually demonstrate the required shot. Use Three.js for local
  preview. Existing evidence proves editable prop recipes, GLB export, inspection and a fixed turntable shot, not arbitrary skeletal animation, expressions or lip sync.
  Keep the earlier Blender gear example as an optional standalone fallback for
  unsupported advanced work; never launch it implicitly. Require a visual
  result and an editable source before calling a character workflow supported.
- **Speech and captions:** Gemini supplies separate takes per line across
  up to three configured slots, behind owner enablement and a budget. Cache
  unchanged takes; pick only the changed lines when regenerating. Existing
  local WAV and manual captions are valid offline alternatives.
  Faster-Whisper is the local transcription path to verify, not a mandatory
  dependency or a substitute for reviewed caption edits.
- **Sound:** Start from local originals. Use Clipwing-style cue spotting and
  transient alignment with existing recordings, not bundled commercial packs.
  Openverse is a future opt-in source of candidate metadata; verify terms
  before importing and keep author, license evidence, URL and credits.
  Earshot is a separately labeled local design workflow to validate. The
  included synthesized transition presets do not claim to use either service.
- **Output:** FFmpeg handles the supported offline storyboard path and QA;
  export through OpenReel for native edits. Wan/ComfyUI stays optional and
  deferred to Phase 15. No auto-download, paid call, or posting.

## Workspace coverage

| Requested workspace | Current path | Still to prove or implement |
| --- | --- | --- |
| Dashboard / Projects | Projects and Renders show recent work and job state | Resource dashboard, measured hardware readings |
| Scripts / Storyboard | Editable saved revisions, reviewed local planning, and a two-style offline Stickman Director | Richer scene actions and dependent-take retiming |
| Characters / Environments | Cast slots, set IDs and bundled originals | Versioned collections, reusable actions, poses and location anchors |
| Media / 3D Studio | Local imports and metadata; Sculta CLI plus browser GLB preview, fixed VP8 turntable and named embedded-animation clips | Browser authoring, reusable actor performances, source/version management |
| Voices | Cast slots, separate budgeted Gemini CLI takes and local WAV | Browser audition/selection and timeline binding, owner-authorized live verification |
| Sound | Scoped library, role filters, audition and local transition presets | Native cue placement, nondestructive full mix, license evidence, Openverse and Earshot |
| Editor | Pinned local OpenReel, revision-bound native package, and Linux Chromium portrait save/restart/export proof | Broader agent edits, native effect coverage and on-device Windows verification |
| Subtitles | Manual text/frame edits, UTF-8 SRT/VTT and stock soft track | Real Faster-Whisper model, reviewed alignment and styling/burn-in |
| Renders / Settings | Offline queue, export, decoder QA, local capabilities | Rich resource controls, full delivery bundle and physical Windows/GPU verification |

Release in this order: prove the native portrait timeline end to end;
test imported editable assets, voice, cue and caption placement against a
real cut; then widen reusable Sculta scenes and animation, local ASR, and
licensed sound choices. A selected tool is not an implemented feature.
