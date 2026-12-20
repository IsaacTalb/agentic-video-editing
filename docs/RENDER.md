# Offline recipe renderer

The draft button and CLI use the studio's persistent worker. The offline renderer
uses Pillow, FFmpeg and ffprobe. No network requests, GPU, voices, Windows
administrator rights, OpenClaw gateway token or model downloads are required.
FFmpeg must provide H.264 (libx264) and AAC. A failed capability is reported;
there is no silent codec or quality fallback.

The three bundled episode files exercise original stock artwork: a cinematic rooftop
with two expressive robots and a faceted star, a geometrically illustrated 12:24 gear pair, and an
indoor conversation with an off-screen third character. These are deliberately
illustrated previews, **not** Blender scenes, recorded dialogue, Sculta-generated
geometry or real ASR. *A Little Space* uses four bundled offline synthetic takes for two robot
voices, exactly matched by line text and voice slot. Changed lines fall back
to visibly disclosed timing tones; this demo does not contact a speech service.
The rooftop soundscape is synthetic: city hum, incoming whirr, an impact chime
locked to the landing, a flare and a paper rustle on the payoff. The gear angular velocity ratio is 2:1, in
opposite directions; it is a stylized illustration, not a physical model.

## Outputs

- `final.mp4`: H.264, yuv420p, AAC @ 48 kHz, fast-start and optional embedded
  **soft** subtitles. The image track is free of burned captions.
- `captions.srt` and `captions.vtt`: UTF-8 estimated line-based timings on the
  absolute 24 fps master timeline. The short caption groups aren't ASR/word alignment.
- `mix.wav`, `dialogue.wav`, and `sfx.wav`: 48 kHz PCM mix and isolated source stems.
- `poster.jpg`, `credits.txt`, and `qa.json`: cover, attribution, and QA report
  (dimensions, frame count, stream formats, duration, full audio/video decode,
  measured sample peak and file hashes). No claim about perceptual loudness.

Draft/standard/final 9:16 sizes are 360×640 @ 12 fps, 720×1280 @ 24 fps,
and 1080×1920 @ 24 fps. Landscape swaps dimensions; square uses the shorter
edge. The preview samples exact master-frame positions, so downsampling
does not shorten the episode. The offline recipe cap is five minutes.

A canceled job can resume the same immutable revision and quality using
validated shot checkpoints. Verified files become authoritative only when the
final QA file has been written. A completed export is not overwritten with a
different revision or quality. The studio queue owns all job output paths.

## Unsupported

Custom rig/voice/imported media automation, arbitrary effects, real
transcription, true loudness normalization, frame-level checkpoints, and burned
captions are not implemented by this recipe renderer. It rejects unknown
sets/props/actions and rejects native editor revisions rather than treating them
as the original storyboard. The interactive OpenReel editor workflow has its
own verification and editing limitations; this path isn't its substitute.

To exercise the renderer directly from the checked-out project:

```cmd
.venv\Scripts\python.exe -m unittest discover -s tests -p test_offline_render.py
```

## Optional editable Blender gear experiment

This is separate from the worker. It does not open downloaded `.blend` files,
run project-supplied code, or enable script autorun. It uses the bundled,
reviewable source template and the installed Blender 4.3.x executable on PATH:

```cmd
.venv\Scripts\python.exe -m integrations.blender.run_gear_demo --output "%TEMP%\AVE gear proof"
```

Use a new/empty directory. Expected output: `gear-study.blend` with editable
meshes, lighting, cameras and keyframes, `gear-preview.png` from one CPU frame,
and `gear-study.json` with measured signed turns. Counts and turns are 12 teeth
→ +2 turns, 24 teeth → −1 turn over the same 48 master frame intervals. The
gear study is a visual explainer, not a collision test or physical simulation.
General Blender shot assembly, robots, GPU, and queue integration are unverified.

## Verified on the development runner

- Rooftop draft: 103 output frames / 8.583333 s.
- Gear standard: 152 output frames / 6.333333 s.
- Three-slot synthetic dialogue draft: 61 output frames / 5.083333 s.
- One full-HD drop shot: 56 output frames / 2.333333 s.
- Blender 4.3.2 CPU preview: frame 20 at 360×640; editable project and keyframe measurements verified.

These checks ran on Linux. Neither Windows playback nor GPU rendering is
implied. Browser-editor timeline round trips are independent of all these checks.
