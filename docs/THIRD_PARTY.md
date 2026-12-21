# Third-party software notices

- [OpenReel Video](https://github.com/Augani/openreel-video) is the separately built, MIT-licensed interactive editor. The exact allowed revision is in `integrations/openreel/upstream.lock`; its license is retained by the local builder. No editor distribution is committed.
- [FFmpeg](https://ffmpeg.org/legal.html) and [Blender](https://www.blender.org/about/license/) are separate executables. Install from sources you trust; this project does not redistribute them.
- [Sculta](https://github.com/wrong-nebula/sculta) is a separately installed optional GPL-3.0-or-later process. See its upstream license and the pinned local adapter. No binary is vendored.
- [Faster-Whisper](https://github.com/SYSTRAN/faster-whisper) is optional; check the license of separately downloaded model weights. No model weights are included.
- [Google Gemini speech](https://ai.google.dev/gemini-api/docs/speech-generation) is a separate hosted service. The offline build makes no calls. [LM Studio](https://lmstudio.ai/docs/developer/openai-compat) is a separate optional local application and is not modified by setup.
- [webm-muxer 5.1.4](https://www.npmjs.com/package/webm-muxer/v/5.1.4) (MIT) packages Studio’s local VP8 turntable frames. It is a pinned muxer, not an encoder or network service.
- React, Vite, Three.js, FastAPI, SQLite, Pillow and their dependencies retain their upstream licenses. Package manifests and lockfiles list the runtime dependencies.
- The committed example episodes and generated preview artwork are original fixtures. Synthetic dialogue in an offline test is not a real recording. Do not assume rights to any files added later.

### Stock robot dialogue

The four short **A Little Space** lines are original Studio fixture text
synthesized offline with the [FFmpeg Flite filter](https://ffmpeg.org/ffmpeg-filters.html#flite)
using the bundled synthetic `slt` and `rms` voices. The source recipe and
encoded audio are committed; no voice library, model weights, recorded
person's voice, or paid-provider response is included. The sample uses G.711
mu-law at 12 kHz, decoded/resampled by Studio for a 48 kHz mix. Normal use of
these four takes does not require a Flite-enabled FFmpeg build. Exact text and
casting are matched; modified lines are not replaced with old speech.
