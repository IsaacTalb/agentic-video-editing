# Implementation decisions

- Use only OpenReel as the interactive timeline editor. Use its real project model; never call the storyboard renderer an editor or an exporter for unknown OpenReel effects.
- Studio is React/Vite plus FastAPI/SQLite. Offline rendering is an independent render-job queue tied to a specific script revision. One owning launcher per project data directory prevents concurrent startup recovery.
- Launch locally and keep the OpenClaw port untouched. Validate Host and browser Origin, keep the browser mutation token session-bound, and never include the local client token in HTML, a URL, or model input.
- Raw media is immutable by content identity. A change to a line describes affected script/shot records; finishing a render or attaching an editor session does not silently overwrite the record.
- Draft image and audio fixtures are generated locally from original bundled recipes. Synthetic audio/approximate captions are labeled. The offline renderer is a scope-limited first path, not a substitute for rigged 3D animation or a live voice.
- Expensive optional sources are out of the default install. Live access is a separate check, not an implicit prerequisite.
- Prefer the Sculta workflow for new 3D work. Keep the standalone Blender sample optional, with no automatic fallback. The [scope crosswalk](STUDIO_SCOPE.md) maps the expanded production plan to the current app and its remaining tests.
