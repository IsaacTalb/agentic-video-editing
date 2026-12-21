# OpenReel editor integration

OpenReel Video 2.0.2 is the only timeline editor. Upstream:
[Augani/openreel-video](https://github.com/Augani/openreel-video/tree/d2b96d6e331c154eb86ddc9bb6a5527d6205874c)
at the exact locked commit, under the MIT license, copyright Augustus Otu and
contributors. The built editor includes a copy of its LICENSE. Its web and
agent-runner packages are private workspaces, not installable public SDKs.

## Build once

Use Git, Python 3.11, Node 24 with Corepack, and network access for the first
install. The build invokes pnpm 11.7.0 with the upstream frozen lockfile and
dependency lifecycle scripts disabled. The source's FFT, WAV, and beat detection
WASM modules are compiled by AssemblyScript, not by Rust. No admin privileges,
desktop binary, models, or credentials are required for this web build.

```powershell
py -3.11 integrations\openreel\build.py
```

Studio serves `.build/openreel` at `/editor/` after restart. The build directory
is disposable and does not contain user projects. The patch sets the scoped base
path, does not register the upstream root service worker, links Back to Studio,
and points the browser FFmpeg fallback to its locked local JS/WASM. The server
must send COOP `same-origin` and COEP `require-corp` for cross-origin isolation;
HTML, JavaScript, WASM, and worker resources must have proper content types.

## Edit a project

Choose **Open in Editor** on the Studio project. Click **Open Studio timeline**.
On first open, you get a new native timeline using the script's frame rate and
aspect ratio. Import files directly with OpenReel's media picker; no automatic
conversion of script intent into timeline clips is implied. **Save to Studio**
packages the native editor document and its original linked media. It saves a
new Studio revision and keeps earlier versions unchanged. Reopen the same
project address to restore the package, including its media bytes. Packages
above 256 MiB should be saved locally via OpenReel's project backup dialog. If
a second editor tab or script edit changes the head revision, the save fails
with a conflict and the open tab retains its edits.

For fully edited material use OpenReel's own export controls in desktop Chrome
or Edge, with supported codecs. OpenReel's Electron/native-plugin and native
codec paths are not the web editor. Studio's automated offline render must not
replace or flatten a saved OpenReel timeline. No general FFmpeg translation,
automatic cue placement into OpenReel, or headless native export is claimed.

### Bridge protocol

- `GET /api/projects/{id}` reads project metadata; `GET /api/projects/{id}/openreel`
  returns the native file and `X-Studio-Revision` when it exists.
- `PUT /api/projects/{id}/openreel` accepts the native `application/octet-stream`
  package and requires the expected revision and session CSRF token. The
  server does not execute embedded commands or inspect arbitrary local files.
- The package uses the upstream `OREELPACK01\n` format. It preserves the complete
  document and media, rather than serializing selected effects into a custom
  timeline model. Media usage within that document is not currently linked to
  the separate Studio Media library.
- Native project package endpoints are for the browser workflow. No desktop MCP
  methods or generic command execution are exposed. Use the Studio CLI for
  script/queue operations.

## Repeatable test

Build the deliberately separate test bundle with `python
integrations/openreel/build.py --e2e`. Then run `node
tests/openreel-roundtrip.mjs` from an installed checkout with FFmpeg, ffprobe and
Chromium available (`CHROMIUM_EXECUTABLE` selects a browser binary). The smoke
test owns a fresh temporary data directory and a disposable Studio server on
port 18792; it refuses to use an existing server on that port. It generates two
original clips and one WAV, imports them through the native media picker, edits
through real OpenReel project actions, saves through the browser UI, verifies a
stale tab cannot overwrite the revision, restarts the server and reopens in a fresh
browser profile, compares timeline offsets and linked media, and attempts native
export. Run with `--portrait` to exercise 9:16. The test checks decoded
frames on both sides of the cut and audio in the cue window, not just the
presence of streams. Host browser and codec availability vary. A limited three-second FFmpeg
fallback checks only the fixture cuts and audio and does not pass the native
export gate. The normal build excludes the upstream test hooks.

To check only the portrait fixture and its FFmpeg assertions without
installing OpenReel, run `node tests/openreel-roundtrip.mjs --portrait --verify-fixture`.
It reports `nativeExport: not tested`. The separate Native OpenReel acceptance
workflow builds the pinned test bundle and runs the real browser check on Linux.
A core Studio CI pass does not substitute for that workflow.

### First checkpoint evidence

The exact source, locked install, and all three AssemblyScript WASM outputs were
verified in the cloud test environment. The complete web build and browser
import/trim/save/restart/native export did not finish in that environment.
The native package API and optimistic revision guard were tested independently;
do not infer editor compatibility from those API tests alone.

A separate three-second synthetic FFmpeg proof passed full decoding: two
trimmed color clips and one WAV, H.264/AAC, 24 fps, 72 pictures, 48 kHz.
This only proves that small declared offline subset, not a translator for
OpenReel effects, nor export of a manually edited timeline.

### Hosted portrait acceptance

The pinned editor type-check and complete Vite/WASM bundle passed from a
clean Ubuntu checkout in [the first hosted run](https://github.com/IsaacTalb/agentic-video-editing/actions/runs/50728916095).
That run stopped before import: the test waited for a rendered “Program
frame” on an empty timeline. The pinned editor labels that canvas “Program
preview” until it presents a frame. The readiness assertion now accepts the
real empty monitor and verifies media controls before proceeding. A new
browser run must pass import, saving, reopening and decoded export before
these are marked verified.

The next hosted run opened the initial editor and stopped in the second,
fresh browser context before import. A direct editor link did not establish a
Studio session before reading the project. The bridge now refreshes its
same-origin local session before opening, including after a service restart.
API regression tests confirm that an expired session is renewed, a foreign
origin is still rejected, and writes still require the new CSRF token. The
full native browser acceptance is rerun separately.

The fresh-session fix then passed the full portrait import, trim/move, stale
tab, save, service restart and reopen checks with three linked originals
([hosted run](https://github.com/IsaacTalb/agentic-video-editing/actions/runs/50730093816)).
Export exposed a separate test harness mismatch: the pinned encoder writes
to a file and returns status and render statistics, not a Blob. The automated
test now gives it a real origin-private browser file and reads the closed file
back for FFmpeg decode and picture/audio assertions. It does not change the
interactive save picker or the FFmpeg fallback's non-passing status.

### Verified native portrait fixture

[Run 50731088433](https://github.com/IsaacTalb/agentic-video-editing/actions/runs/50731088433)
passed on hosted Linux Chromium. It reopened the edited portrait timeline
with all three originals after restart, wrote a native 3.020-second WebM,
and passed full decode, 9:16 resolution, 24 fps, sampled cut colors, and
the audio cue window. This proves the native browser fixture, not all
formats/effects, the laptop GPU, or the interactive file picker itself.
[Core Windows and Ubuntu checks](https://github.com/IsaacTalb/agentic-video-editing/actions/runs/50731088591)
passed on the same source commit.
