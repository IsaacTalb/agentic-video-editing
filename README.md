# Agentic Video Editing

A local, Windows-first workspace for turning a script into an offline draft, reviewing it and continuing production with OpenClaw. It runs on **127.0.0.1:18790** by default and leaves OpenClaw's port **18789** unchanged. No account, API key, hosting or GPU is needed for the offline sample.

## Get started

Install Python 3.11, Node 24, Git, and FFmpeg/ffprobe on PATH. Clone the repo, then in PowerShell:

```powershell
.\setup.cmd
.\doctor.cmd
.\start.cmd
.\studio.cmd demo --offline --quality draft --json
```

Open the printed URL. In **Projects**, choose **Open editable example** to load **A Little Space**, then **Render draft**. If you followed the CLI example above, it has already queued a render. Watch the job in **Renders** or use `.\studio.cmd jobs show --id JOB_ID --json`. Shut it down with `.\stop.cmd`. All media and render outputs stay on your computer. The first draft uses original offline artwork and four bundled synthetic speech takes, not a paid voice.

- [Windows, updates and backups](docs/WINDOWS.md)
- [OpenClaw instructions](docs/OPENCLAW.md)
- [Shorts producer skill](skills/shorts-producer/SKILL.md) and [social-video playbook](docs/SHORTS_PLAYBOOK.md)
- [OpenReel build and editing](docs/OPENREEL.md)
- [Offline 3D shorts with Burmese/English captions](docs/MOTION.md)
- [Sculta-first 3D props](docs/SCULTA_WORKFLOW.md), [Gemini voice takes](docs/GEMINI_WORKFLOW.md), and [short transition sounds](docs/SOUND_WORKFLOW.md)
- [Build status and actual verification](docs/BUILD_STATUS.md)
- [Product contract and remaining acceptance checks](docs/PRODUCT_SPEC.md)

The independent studio is not affiliated with OpenClaw or OpenReel. See [third-party notices](docs/THIRD_PARTY.md).
