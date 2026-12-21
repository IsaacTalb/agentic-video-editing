# Agentic Video Editing
Read docs/PRODUCT_SPEC.md, docs/BUILD_STATUS.md, docs/STUDIO_SCOPE.md, docs/CHARACTER_AND_STICKMAN.md, progress.json and docs/DECISIONS.md. Continue the earliest unmet acceptance test. Use the real pinned OpenReel editor, not a replacement. Work on passing, reviewable changes and keep upstream licenses intact.

Bind to 127.0.0.1 only. Never touch OpenClaw at port 18789. Do not execute model output, use untrusted shell/Blender code, upload media, or make paid calls. Keep keys and creator data out of Git. Use synthetic fixtures for tests and report Windows, GPU, provider, and native-editor results separately.

Release verification: run the Python suite, launcher/CLI smoke, and real Chromium Studio checks. The separate pinned OpenReel round-trip is a different gate: build its test bundle, use disposable fixtures, and verify decoded cuts plus audio. A Studio storyboard render or FFmpeg fixture fallback is not evidence of a native export. Record evidence and remaining steps in docs/BUILD_STATUS.md and progress.json before handoff.
