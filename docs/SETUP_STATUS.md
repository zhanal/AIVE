# Initial setup verification

Checked on 2026-11-22, on Windows x64.

## Existing tools

| Tool | Observed version |
| --- | --- |
| Python | 3.14.0 |
| Node.js | 24.11.0 |
| npm | 11.6.1 |
| Git | 2.37.2.windows.2 |
| GitHub CLI | 2.93.0 |
| VS Code CLI | 1.147.0 |
| SQLite, bundled with Python | 3.50.4 |

No upgrades to these system tools were required. The initial GitHub repository
was empty and was cloned into a separate local `ai-video-editor` directory.

## Added to this project

- Python virtual environment with FastAPI 0.165.0 and Uvicorn 0.54.0.
- Next.js 16.4.6, React 19.3.0, TypeScript, and Tailwind CSS 4.3.3.
- FFmpeg and ffprobe 9.1, Windows essentials build, under `.tools/ffmpeg`.
- Local configuration examples, startup helpers, and setup documentation.
- Three generated ten-second H.264 clips, at 30 fps, in `storage/samples`.

The FFmpeg archive matched the published SHA-256 digest:

```text
b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd
```

Sources: [FFmpeg download links](https://ffmpeg.org/download.html),
[Gyan build release 9.1](https://github.com/GyanD/codexffmpeg/releases/tag/9.1).

## Checks completed

- `scripts/Check-Setup.ps1`: passed using Windows PowerShell.
- Python `pip check`: no broken requirements.
- Frontend `npm run typecheck`: passed.
- Frontend `npm run build`: passed after isolating the frontend build root.
- Live frontend HTTP response: 200.
- Live `GET /health`: 200 with the expected service name and `status: ok`.
- CORS response permits the local frontend origin.
- Browser check: **Backend connected** after pressing **Check connection**.
- Browser failure/recovery check: **Backend unavailable** while the API was
  stopped, then **Backend connected** after restarting it.
- ffprobe confirmed each sample's H.264 codec, dimensions, 30 fps, and duration.
- Re-running the FFmpeg installer recognized the existing project-local copy.
- Git ignore rules exclude environments, dependencies, secrets, logs, and media.

## Boundaries of verification

This verifies a local foundation, not a completed video editor. The three
sample clips are fixtures, not outputs of an implemented editing pipeline.
There are no upload routes, render jobs, application database tables, AI
requests, user accounts, or public deployment yet.

Legacy npm user-configuration warnings were present but did not block the
checks. Global npm settings were not changed. Development servers were used
for verification; start your own sessions using the README instructions.
