# Reviewable Gemini dialogue takes

Studio stays offline by default. The voice workflow is a separate CLI step:
**write the lines → plan locally → approve only the missing requests → listen and
import selected takes as Dialogue**. Preview, render, UI and OpenClaw briefs do
not trigger a Gemini call.

## 1. Prepare and plan

Copy [the sample voice script](../examples/voice/two-speaker.json) and edit
`cast` and `lines`. Use one to three numeric voice slots, and map every line
to one slot. Use the exact words you want read in `text`; put delivery,
pacing, pronunciation and tone instructions in that slot’s `direction`. Keep
lines short, especially the hook. A batch supports up to 40 lines. Example
preview (no key, network, filesystem writes or spend required):

```bat
studio.cmd voice plan examples\voice\two-speaker.json
```

Read the local script alongside the plan, which lists each line number, voice
slot, character count and cache state without printing the script or credentials.
`new_requests` counts unique cache misses; `shared-new` means a prior line
already covers that exact request. A previously reserved, ambiguous or rejected
request is blocked, not a cache miss. The displayed UTC request count is an
estimate for an edit, not a price quote. Use a generic prebuilt voice for a test;
review licensing, voice permissions and script privacy before production.
Burmese pronunciation and English code-switching should be checked by ear before
captioning or publication.

## 2. Generate deliberately, or export cache-only

The owner sets `STUDIO_GEMINI_TTS_ENABLED=1` and
`STUDIO_GEMINI_TTS_DAILY_LIMIT` (0–500 requests/day, choose a small cap) in a
private local terminal and provides `GEMINI_API_KEY` in that terminal’s process
environment using their own secret manager. Never paste credentials into chat,
the episode file, git, the command itself or OpenClaw prompts. Don’t put these
settings in a shared/unattended OpenClaw environment. Optionally set
`STUDIO_GEMINI_TTS_MODEL` to an available compatible model ID, such as
`gemini-3.8-flash-lite-tts`, after checking
[Google’s speech docs](https://ai.google.dev/gemini-api/docs/speech-generation).
The default is `gemini-3.8-flash-tts`.

After reviewing the exact file, approve only that run and pass its planned
request count as the limit. This example may incur provider usage for up to two
requests; change the cap to match the plan.

```bat
studio.cmd voice generate examples\voice\two-speaker.json --allow-network --max-new-requests 2
```

Each live call sends one line, its delivery directions, and the selected
model and voice to Google. It never uploads video, a project manifest or
previous dialogue. The adapter requests a unary WAV response with `store:
false`; that request option is not a promise about external data handling.
Keep confidential scripts local unless you explicitly approve sending them.
Without both the run flags and the owner’s configuration, a missing take is
not generated. Exact cached takes can be re-exported with no key or flags:

```bat
studio.cmd voice generate examples\voice\two-speaker.json
```

The ledger lives under the local Studio data root at `voice/gemini.sqlite3`.
One reservation counts before attempting transmission. A timeout, unexpected
response, rejection or interrupted run stops the batch. Never delete the
ledger or tweak wording/model to bypass a blocked attempt. Check the provider
first. A separate run with already-cached lines only can still export those
takes without calling Gemini.

## 3. Listen, import, edit

The CLI prints the path to a fresh `voice/exports/dialogue-.../manifest.json`
in the Studio data root. It records numbered WAVs and slots, duration, sample
rates, which takes came from cache and whether the batch completed. The
manifest contains no transcript, directions, key, or absolute file paths.
The WAVs **do** contain the spoken lines. The local ledger holds original audio;
the exported `line-NNN.wav` takes are 48 kHz mono editing copies. If a run stops
after creating a batch folder, its manifest remains `incomplete` and any
finished WAVs remain local. Keep the ledger/audio in private storage.

In Studio, open **Media**, set **Import category → Dialogue**, choose the
exported WAVs, and audition them. In OpenReel, place the chosen takes using
their actual durations. Make captions after final timing. Record your own
voice or import other local WAVs to keep everything offline. Imported takes do
not automatically replace the offline storyboard renderer’s demo narration,
change a project, create a timeline, upload or publish.

Offline test: CLI planning, explicit gate, duplicate/cache-only export,
ambiguous no-retry, and WAVs run against a synthetic provider response. This
does not verify a live call, account access, pronunciation, or billing.
