# Offline 3D shorts

This optional CLI uses Studio's installed Three.js and Playwright Chromium.
It is a shot template, not an OpenReel export, a general text-to-video model,
or a replacement for the timeline. It reads local files only. After Studio setup
use the QA Playwright environment from the offline CI workflow (Python Playwright
1.62.0 and its Chromium, or set AVE_TEST_CHROMIUM to a compatible local executable).
Have FFmpeg, ffprobe and Myanmar Text or Noto Sans Myanmar available.

## PowerShell, from the checkout

    .\.venv\Scripts\python -m integrations.motion.render examples/cube-shots.json .build/first-cut --angle d3d11
    .\studio.cmd sfx list --json
    .\studio.cmd voice plan examples/voice/cube-my-en.json --json

The first command makes a bilingual-captioned **SFX-only** draft. Choose a new
output folder for every render. Omit the ANGLE option for automatic selection.
Check the actual WebGL renderer in qa.json; D3D11 does not imply NVIDIA.

1. Sign off script, captions and shots together. Edit the two sample JSON files,
   not JavaScript, for changes within this cube template. Each shot needs a scene
   (solid, explode, orbit or assemble), short title, caption and fallback seconds
   (0.25–30). Up to 40 shots / 120 seconds. New subjects need reviewed scene code.
2. Pick an optional sfx by name from the [sound library](SOUND_WORKFLOW.md).
   Set hit from 0 to below 1 to place its accent across the shot's visible frames.
   Tails can overlap; pre-roll and tails outside the movie are cropped.
3. For narration, follow [the consent and cache workflow](GEMINI_WORKFLOW.md).
   The sample alternates my-MM and en-US. Planning is offline; confirm model,
   supported languages, cost, pronunciation and line order before using live takes.
   After auditioning, supply the complete export in script order, one take per shot:

       .\.venv\Scripts\python -m integrations.motion.render examples/cube-shots.json .build/vo-cut --dialogue "PATH\TO\manifest.json"

   Numbered mono PCM16 48 kHz WAVs override fallback lengths. No time stretch,
   inserted pauses, word alignment or auto-translation. Existing pauses remain.
   New Gemini exports include file checksums. These detect changed bytes, not
   a wrong script or mispronunciation. Captions are editorial, not transcriptions.
4. Inspect sheet.jpg, qa.json and short.mp4. QA compares reverse and forward seeks,
   checks decoded central movement, dark frames, audio presence for voiced shots,
   track lengths and format. Manually check glyphs, caption meaning, cuts, speech
   and loudness. Temporary JPEG frames need disk space; only final outputs persist.
   Never publish based on a passing automatic check alone.
