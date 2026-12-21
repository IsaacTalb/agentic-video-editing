# Character clips and Stickman Director

## Stickman Director

In **Projects → Stickman Director**, open the editable example or choose **Create
from script**. Pick **Whiteboard** or **Neon**, give it a title, and enter one
spoken line per scene. The starter storyboard assigns simple gestures and short
cue accents. Review the scene order, script, and pacing before choosing
**Render draft**. Renders stay on the local machine.

```powershell
.\studio.cmd demo --example stickman --offline --quality draft --json
```

For custom agent-authored episodes, start from [examples/stickman.json](../examples/stickman.json).
The environment is `stickman-whiteboard` or `stickman-neon`; use a visible
`stickman` cast entry and the supported `idle`, `wave`, `point` or `jump`
actions with `wide` or `detail` framing. An optional `pop` cue can punctuate a
wave or point, and `land` can punctuate a jump. JSON is validated as data, not
executed as code. A completed render includes separate dialogue/SFX stems,
subtitle files, and a soft-captioned MP4.

The bundled example has original offline synthetic narration. Edited
English text can use the optional Flite filter in the locally installed
FFmpeg. If that filter is absent, a line is unsupported, or its audio will not
fit, the draft uses timing tones for that line. See `fliteAvailable`,
`localFliteLines`, and `timingToneLines` in render QA. Timing tones are not
narration; use the dialogue workflow to supply the real takes before publishing.

This is a bounded Studio implementation inspired by [Stickman Video Director](https://github.com/doorlessai/stickman-video-director),
not an installation of its agent skill, its twenty-style catalog, or its
cloud/model engine. No external installer, model-written script, account,
credit, or network request is needed to make an offline draft.

## Embedded GLB motion

In **Media**, import a self-contained GLB, select it, and choose an embedded
animation. **Play animation** previews the named clip; **Make animation clip**
exports the first three seconds (or the shorter clip length) as a silent
720×1280 VP8 WebM at 24 fps in compatible desktop Chromium browsers. Keep the
tab visible during capture. Import the flattened WebM into OpenReel and add
dialogue, effects, and captions there. Keep your GLB and source project editable
separately. Existing **Make turntable clip** remains a different, rotating prop
shot.

An original one-weight skinned character provides a portable regression fixture.
It is not a Humanoit model. To exercise real import/playback/export with an
installed Playwright Chromium and FFmpeg:

```powershell
$env:AVE_TEST_ONLY = "character"
python tests/studio_browser.py
Remove-Item Env:AVE_TEST_ONLY
```

## Humanoit pilot boundary

The public editor reached Petite, then reported “The studio could not open”
with the detail “s is not a function.” A retry did not yield an export. The local checkout requires the
author's prepared licensed asset directory. Do not fetch unapproved runtimes
or commit private source models, proprietary textures, or exported rigs.
Humanoit's code license and each character/runtime asset's license are
separate. The original regression fixture proves Studio's portable skin and
motion pipeline; it does not prove an actual Humanoit export.

Once an authorized setup is available, test one original character in a simple
outfit. In Humanoit use **Pose → Rigging**, the portable four-weight option,
and **GLB motion → Export animation rig** with a short clip. Use embedded
textures and the documented portable option; preview materials and shader
effects may not carry across. If a GLB requires an extension outside Studio's
local allowlist, stop at the validation error rather than widening it blindly.
Verify face, outfit, rig, clip, and resulting motion in the exported video.

Upstream: [character editor/export guide](https://github.com/azakhary/humanoit/blob/main/docs/editor.md)
· [prepared preview assets](https://github.com/azakhary/humanoit/blob/main/docs/packages.md)
· [licenses](https://github.com/azakhary/humanoit/blob/main/LICENSES.md).
