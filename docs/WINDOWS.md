# Install on Windows 11

Use Git for Windows, [Python 3.11 (recommended)](https://www.python.org/downloads/windows/), [Node 24 LTS](https://nodejs.org/), and a native [FFmpeg distribution](https://ffmpeg.org/download.html) with ffprobe and libx264. The offline demo does not need a GPU, Blender, Sculta, a model, or an API key. Setup downloads project dependencies; normal offline rendering does not.

In PowerShell, from a fresh checkout:

```powershell
git clone https://github.com/IsaacTalb/agentic-video-editing.git
cd agentic-video-editing
.\setup.cmd
.\doctor.cmd
.\start.cmd
.\studio.cmd demo --offline --quality draft --json
```

Open the printed local URL (normally [127.0.0.1:18790](http://127.0.0.1:18790)). Use the render dashboard to track the job, or `.\studio.cmd jobs show --id JOB_ID --json`. `.\stop.cmd` stops only the studio that owns the chosen data directory and port. A second start reuses the running studio. If the port is in use, in the same PowerShell set `$env:STUDIO_PORT = "18791"` before launching and before using the CLI. Never choose port 18789, which belongs to OpenClaw.

For the optional editor, follow [OpenReel](OPENREEL.md) and restart Studio after building it. An editor build is not required for the first offline demo. Use Studio's main URL instead of opening Vite directly.

## Data, updates and recovery

Data lives in `%LOCALAPPDATA%\AgenticVideoEditing`, outside the checkout. To change where it lives, stop Studio, choose a **new empty** directory on a drive you control, make a recursive copy (including SQLite and config), compare file counts and hashes before testing, and set `$env:STUDIO_DATA_ROOT = "D:\VideoStudioData"` in the same session you use to start/stop and run the CLI. Do not move originals selectively; retain the old copy offline until you have reopened both a project and an export. Restrict local access to your Windows account. Do not share the config or local client token.

`update.cmd` refuses a dirty checkout, stops the owned studio if running, takes a database/config recovery copy in `backups`, updates the configured branch with `git pull --ff-only`, reinstalls the locked packages, and runs diagnostics. On failure, keep the project data and recovery copy; do not run reset or remove the working directory. To roll back, create a **separate checkout** at the reported previous revision, make a **separate copy** of your saved data, restore the compatible database/config from the recovery snapshot into that copy, and test with a different port. Backups can contain tokens and project data; never commit or share them.

Browser tests and clean Windows CI are separate from hardware tests. See [build status](BUILD_STATUS.md) before enabling optional providers.
