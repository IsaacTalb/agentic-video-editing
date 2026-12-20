# Troubleshooting

- **Port already in use:** choose a different port such as 18791 and use it consistently for Studio and CLI. Do not stop another program.
- **UI missing:** run setup, check the Vite build, then restart Studio.
- **FFmpeg/ffprobe missing:** install a native build and reopen your terminal with both on PATH. For this release, the build must support libx264 and AAC.
- **Editor missing:** it is a separate pinned build. Read [OpenReel](OPENREEL.md) instead of going to a hosted editor.
- **Stale revisions:** reopen the latest episode, compare or duplicate rather than overwriting a newer save.
- **A render stopped:** inspect the job; use the job ID to resume supported offline work. Do not delete earlier exports or change the source revision.
- **No live voice or transcription:** an offline demo uses local fixture audio/approximate captions. Optional adapters are not a claim that paid voice synthesis or an ASR model has run on the laptop.
