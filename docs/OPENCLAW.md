# OpenClaw operating handoff

This project does not change OpenClaw's gateway or call its undocumented chat API. Studio runs as a separate loopback service. Close OpenClaw if desired: an already queued render runs independently of chat, as long as Studio itself is running.

## Paste into your existing OpenClaw chat after setup

> Use the local Windows workspace for `IsaacTalb/agentic-video-editing`. Read README.md, docs/BUILD_STATUS.md and this file. Verify that you have Windows host access before claiming you can start the app. Leave the gateway at 127.0.0.1:18789 alone. Use Windows commands only within this checkout, and keep private data in Studio's data directory. Run doctor.cmd, then use start.cmd if Studio is stopped. Make the first test with studio.cmd demo --offline --quality draft --json, then poll that job ID, inspect the QA report, and return the local paths or Studio URL. Do not spend credits, publish, push changes, install large models, scrape chat, write arbitrary shell code based on a generated script, or echo credentials. If you lack host tools, return episode JSON validated against the local schema instead. Use edit dry runs and expected revisions; never overwrite manually arranged OpenReel clips.

## Scope and examples

Run these in the same PowerShell and data-root configuration as the studio. Prefer the fixed command surface. Hand written inputs to the executable as UTF-8 JSON files; never use web content or model text to construct shell commands.

```powershell
.\studio.cmd doctor --json
.\studio.cmd capabilities --json
.\studio.cmd projects list --json
.\studio.cmd demo --offline --quality draft --json
.\studio.cmd project create --file examples\space.json --json
.\studio.cmd project show --id PROJECT_ID --json
.\studio.cmd script apply --id PROJECT_ID --file examples\edits\space-box-line.json --revision 1 --dry-run --json
.\studio.cmd media list --type sfx --json
.\studio.cmd plan --id PROJECT_ID --json
.\studio.cmd produce --id PROJECT_ID --revision 1 --quality draft --offline --json
.\studio.cmd render --id PROJECT_ID --revision 1 --quality standard --json
.\studio.cmd jobs show --id JOB_ID --json
.\studio.cmd jobs cancel --id JOB_ID --json
.\studio.cmd jobs resume --id JOB_ID --json
.\studio.cmd qa --id JOB_ID --json
```

If a revision conflict occurs, reload it and review the changes before trying again. Failed or interrupted offline jobs can be resumed through the same ID; paid or unknown external operations must not be retried automatically. Use native OpenReel for manually placed edits and effects. A generated storyboard MP4 is not an export of an edited timeline. Network and paid providers are **off** for the sample job. See [provider status](PROVIDERS.md) before trying one separately.

For an agent-side media import, use `studio.cmd media import --type sfx --file PATH --json` only after the owner configured a local allowed folder in `config/import-roots.json`. See the [API guide](API.md); never request a broad drive root.

For optional local ideas, start LM Studio's OpenAI-compatible server on loopback,
set `STUDIO_LOCAL_LLM_ENABLED=1` in the environment used to start Studio, and
restart Studio. The Projects tab can discover and select a model, then show an
editable JSON proposal. Review it before creating a project. This is not
connected to OpenClaw's existing gateway, has no access to your files, and does
not submit render jobs or save changes automatically.

## Use the Shorts Producer skill for future topics

Updating the Studio Git repository does not automatically load a new skill
into an existing OpenClaw agent. Copy the **shorts-producer** directory from
`skills/` in this checkout into the **specific agent's** workspace
`skills/` directory. Confirm that you're using the actual configured
workspace, not the OpenClaw gateway directory. See the official
[OpenClaw workspace skill lookup](https://docs.openclaw.ai/tools/skills).
Open a fresh session if the active session does not see the new skill.

From the Studio checkout, run the offline editorial validator even if Studio
is stopped:

```powershell
.\studio.cmd editorial check --file examples\editorial\explainer.json --json
```

Ask OpenClaw:

> Use the shorts-producer skill in my Agentic Video Editing checkout. For this
> topic, choose the audience and format, propose two opening variants, and
> save a checked brief and timed shot list. Tell me what you can make with the
> media I have, what is missing, and what needs manual review. Render a draft
> only if the selected path is supported and I asked for one. Do not post it.

The skill cannot guarantee engagement or make new footage out of arbitrary
prompts. Log the results of posted variants locally so your next request can
give OpenClaw actual watch/hold, share and comment evidence rather than guesses.

## Production assets: props, dialogue and short sounds

Use only the following fixed commands and local owner-approved inputs. These
are separate from storyboard planning and do not publish, modify an existing
timeline, or call a provider during an offline render.

```powershell
.\studio.cmd props validate --preset ring --json
.\studio.cmd props generate --preset ring --out .build\assets\ring-v1 --json
.\studio.cmd voice plan examples\voice\two-speaker.json --json
.\studio.cmd sfx list --json
.\studio.cmd sfx pack --out-dir .build\assets\transition-pack --json
```

- **3D:** Reuse an existing prop when possible. Use [Sculta](SCULTA_WORKFLOW.md)
  for solid geometric props and editable, restricted recipes; import the GLB
  into Media and review it there. Do not launch Blender as a fallback. Rigs,
  deformations, and rendered camera/lighting animation remain separate work.
- **Dialogue:** The [Gemini workflow](GEMINI_WORKFLOW.md) plans requested lines,
  cache hits and budget without contacting Google. A live request requires
  the owner's enablement, daily budget, credential, and explicit per-run
  permission. Never retry an uncertain provider outcome or expose a key.
  Review the WAV takes in Sound → Dialogue before placing them.
- **Transitions:** Use [short WAV presets](SOUND_WORKFLOW.md) where a cut needs
  a cue. Align the manifest's anchor with the edit, listen under the dialogue,
  and skip a cue that distracts. Import as Effects to audition and reuse.
  No sound is added to a real edit just by importing it.

### Move a project or edit captions offline

Export a selected revision to a new ZIP in an approved folder with
`studio.cmd project export --id PROJECT_ID --revision REV --out PATH.zip --json`.
Use `--asset MEDIA_ID` for each shared original to include. Import the ZIP in a
separate Studio install with `studio.cmd project import --file PATH.zip --json`.
The archive preserves that revision and any saved native timeline, not all
project history. Keep it local if it contains private recordings.

`studio.cmd captions show --id PROJECT_ID --json` returns the stock timeline's
revision, current source hash, and frame-based cues. Write a UTF-8 JSON file
containing just `sourceHash` and the edited `cues`, using the returned values as
the starting point. Then run
`studio.cmd captions apply --id PROJECT_ID --revision REV --file track.json --json`.
An obsolete revision or timing fingerprint fails instead of replacing newer
work. Use OpenReel for captions on a native timeline.

For offline 2D, create a bounded [Stickman Director episode](CHARACTER_AND_STICKMAN.md) and queue an approved revision. Reuse only owner-approved GLBs and rendered footage; a character animation preview/export remains a browser operation.
