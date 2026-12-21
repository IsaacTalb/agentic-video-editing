# Local API

The API is bound to the one configured loopback address. Use the launcher as the supported entry point. Never add public proxies, broad CORS, or arbitrary command execution.

- `GET /health` identifies the service without a credential.
- The browser starts with `GET /api/session`, receives an HttpOnly cookie and keeps the returned CSRF value in memory. Mutations additionally require the exact local Origin and `X-Studio-CSRF`. The CLI checks the health identity first and authenticates with a per-install local credential.
- Use `GET/POST /api/projects`, `GET/PATCH /api/projects/{id}`, or the archive, duplicate, versions, restore, and plan operations. An edit accepts `revision`, `episode`, and optional `dryRun`. Stale revisions are conflicts, not overwrites.
- Media imports are browser-selected multipart uploads at `POST /api/media`, not filesystem reads by path or remote URL downloads. `GET /api/media/{id}/file` serves the approved type with range support.
- `POST /api/jobs` takes project ID, revision, quality and a stable idempotency key. Poll `GET /api/jobs/{id}` or use the local CLI. Job files are fixed, allowlisted names. Resume or cancel through the job's action route.
- The native OpenReel package uses its own revision-aware path. Refer to OpenReel and runtime capability checks instead of assuming the headless storyboard renderer understands all effects.

[Episode JSON Schema](../packages/contracts/episode.schema.json) defines the creative input. The server additionally validates relationships such as known line speakers, global per-entity ID uniqueness and lock conflicts. Source files remain immutable.

### Scoped file import from the CLI

Browser file selection always imports the chosen local copy. CLI imports are off until the owner writes a UTF-8 JSON array of absolute, non-linked local directories to `config/import-roots.json` inside the Studio data folder. Example contents: `["D:\\Video Inbox"]`. Only authorize the media folders the agent needs, never an entire drive or the OpenClaw configuration directory. Then run `studio.cmd media import --type sfx --file "D:\Video Inbox\bell.wav" --json`. The CLI resolves and verifies the opened file before streaming it to the local service. Symbolic links, junction escapes, and files outside the permitted trees are rejected.

## Optional local planning

- `GET /api/local-models` reports `enabled`, `status`, and discovered `models` from the owner-configured local endpoint, if enabled.
- `POST /api/proposals` accepts `{idea,model}` and returns `{episode}`. It requires the ordinary same-origin write protection, and saves nothing.
- Configuration and the safe manual fallback are documented in [Optional LM Studio planning](PROVIDERS.md#optional-lm-studio-planning).

### Portable project snapshots

- `GET /api/projects/{id}/snapshot?revision=3&assets=ID1,ID2` downloads the
  exact revision as `application/zip`. The `assets` query is optional;
  a saved native timeline at that revision is always included if present.
- `POST /api/projects/import` with a bounded `application/zip` body creates
  a separate project. Browser writes require origin and CSRF headers as
  usual. The response is `{project, assetMap, sourceRevision}`; it does not
  change an existing project. Read the [snapshot scope](PROJECT_FORMAT.md)
  before using this endpoint as a backup.

## Stock caption tracks

`GET /api/projects/{id}/captions` returns timed script estimates, a saved manual track (if any), and a review flag. `PATCH` accepts `{revision, track: {sourceHash, cues: [{id, startFrame, endFrame, text}]}}`, or `track: null` to restore automatic estimates. Review against the current frame layout and use the sourceHash from GET. Order cues by time, use one or two nonempty lines per cue, and keep ranges inside the video with no overlap. `?format=srt` and `?format=vtt` download the current saved track as UTF-8. These endpoints do not edit native OpenReel timelines.
