# Optional local provider adapters

These library adapters are **not wired into Studio's default worker or UI**. They can be imported by trusted code; project JSON cannot start a network request or supply an executable. No paid calls are run by tests or defaults.

| Adapter | Verification here | Still required |
| --- | --- | --- |
| Gemini speech | Offline transport, budget/cache and WAV fixtures | Owner-enabled one-line live check, casting and take-selection UI, generation worker integration |
| Faster-Whisper | Local-path and tokenizer gates, CPU/int8 model stub, word timings, SRT/VTT/JSON | Real multilingual model on Windows, caption editor and worker integration |
| Sculta | Restricted compiler and real pinned WASM token generated in a Unicode path | Live Windows check, asset import / placement / library revision integration |
| Sound search/designed sound | Not included in this slice | Openverse terms + opt-in metadata search; Earshot pinned provider |

## Gemini speech

The [official Gemini speech guide](https://ai.google.dev/gemini-api/docs/speech-generation) documents the single-speaker Interactions v1beta contract, default model `gemini-3.8-flash-tts`, and header-bearing unary WAV response. This adapter uses that REST surface directly, avoiding SDK-only response conveniences and extra dependencies. Choose an available voice/model in Google AI Studio before making a call. Override the model only with a confirmed compatible Interactions speech model.

Use `integrations.gemini.tts.Speech` against a ledger inside your user-owned data root, not inside the repository. Set `GEMINI_API_KEY` in the **local process environment** by private means. Owner-trusted code must explicitly set `enabled=True`, a positive UTC daily `daily_limit` and per-call `allow_network=True`. Do not expose this configuration to the planner, arbitrary JSON input, or automated direct code execution. Passing only one of these controls cannot enable a call. Cached exact matches are still accessible offline.

To test after explicit owner authorization, use a new synthetic sentence ("Hello, studio."), one supported voice, and a cap of one request. Listen to the normalized 48 kHz WAV and verify recorded source duration. The adapter retains the exact original WAV bytes in the local ledger and returns the editing WAV and 20 ms peak envelope. Work with one speaker per call and cap your cast at three validated slots. Only the line and style/direction go to Google; do not use confidential scripts without approval.

Attempts count against the cap before transmission. A timeout, server failure, malformed success or process interruption blocks reissuance of the same semantic request, including after restart. Do not edit the ledger or vary inputs to bypass this safety check; verify what happened with the provider before a deliberate new attempt. Unrecognized, unexpected or headerless formats fail rather than reinterpret audio. Provenance and the cache key reflect text, voice, language, direction, model and adapter format/version.

## Faster-Whisper

Install [Faster-Whisper](https://github.com/SYSTRAN/faster-whisper) into a separate optional Python environment. Install a local CTranslate2 multilingual model snapshot separately; small is a reasonable first CPU test. The adapter will not fetch any model. Include `model.bin`, `config.json`, `tokenizer.json` and `preprocessor_config.json`. Supplying a tokenizer locally avoids the upstream fallback to fetching a tokenizer. WAV from your dialogue stem makes for a better first test than backing tracks.

Use `local_transcribe(audio_path, snapshot_path)` from `integrations.whisper.captions` with a caller-owned path; it defaults to CPU/int8 and word timestamps. Cancellation is checked before model start and between decoded segments (not mid-segment). Validate timestamps and export `srt`, `vtt` or Unicode `json`. With no ASR model, `line_cues` uses timing from existing takes; mark resulting JSON `approximate=True`.

## Sculta

Use the pinned [Sculta v0.4.7](https://github.com/wrong-nebula/sculta/releases/tag/v0.4.7) with the project-local WASM package. Sculta is GPL-3.0-or-later; it runs as a separate optional process and no Sculta executable/WASM is vendored here. Faster-Whisper is MIT; model licenses must be checked independently. From the repository root:

```powershell
npm --prefix integrations/sculta ci --ignore-scripts --no-audit --no-fund
```

Alternatively, supply a trusted native v0.4.7 executable by absolute path from owner-controlled Python. The adapter runs a typed box/token recipe through the documented [strict CLI](https://github.com/wrong-nebula/sculta/blob/v0.4.7/docs/reference/cli.md), with no shell and no arbitrary DSL or import paths from the recipe. Input is millimetres, result GLB metres. A render succeeds only when a bounded GLB with vertex data and a PNG preview are present; the generated output directory also contains the source and a provenance receipt. No automatic package download occurs at job time. Geometry is static, not a character rig.

Run the optional real Sculta test after installing the local WASM package:

```powershell
$env:STUDIO_TEST_SCULTA = "1"
python -m unittest discover -s tests -p test_optional_providers.py
Remove-Item Env:STUDIO_TEST_SCULTA
```

## Optional LM Studio planning

The local planner returns editable episode JSON only; it never applies a proposal, edits files, calls Google or invokes a tool. It sends only the typed idea and the bundled demo asset names to an OpenAI-compatible server on `127.0.0.1`. Manual editing and offline rendering do not depend on it.

Start the LM Studio local server on IPv4 loopback and load one model that supports JSON-schema output. Confirm its port, then start Studio from the same PowerShell session as these variables:

```powershell
$env:STUDIO_LOCAL_LLM_ENABLED = "1"
$env:STUDIO_LOCAL_LLM_PORT = "1234"
.\start.cmd
```

Restart Studio if it was already running. If the local model server requires a bearer token, set `STUDIO_LOCAL_LLM_TOKEN` privately in that same process environment. Do not paste a token into a project, browser form or OpenClaw prompt. Turn off planning by removing the enable variable and restarting Studio. No arbitrary host, cloud URL, token from a request or OpenClaw gateway endpoint is accepted. Endpoint and response validation are tested with mock data; the physical laptop and specific models remain to be tested.
