# AI Video Editor

A local studio for narrated videos: import footage, photos, and audio; arrange a
sequence; write or generate a script; add narration, captions, and music; export
1080p MP4 in **9:16 or 16:9**; and publish a reviewed export to your own YouTube
channel. Built with Next.js, FastAPI, SQLite, FFmpeg, and a separate Python worker.
No Docker or n8n is required.

Repository: [zhanal/AIVE](https://github.com/zhanal/AIVE).
The source is on the default `codex/full-editor` branch. See the
[repository notes](docs/GIT_REPOSITORY.md) for the hash-format migration and earlier
commit references.
This checkout is still being verified. See the [requirements/evidence map](docs/REQUIREMENTS.md)
for completion status; live AI and YouTube access require your own credentials.

## Start here

- [Narration-first workflow and the Polish Copernicus demo](docs/NARRATED_STORIES.md)
- [Reviewed editing prompts and preview playback improvements](docs/REVIEWED_PROMPT_EDITING.md)
- [Reliable photo selection for long stories](docs/PHOTO_SELECTION.md)
- [Current browser acceptance checks](docs/BROWSER_ACCEPTANCE.md)
- [End-user acceptance checks and the recorded desktop walkthrough](docs/END_USER_ACCEPTANCE.md)
- [Reviewer guide: implementation and code walkthrough](docs/REVIEWER_GUIDE.md)
- [Four-slide demo and incremental rendering](docs/INCREMENTAL_RENDERING.md)
- [Measured 200-slide / 30-minute benchmark](docs/BENCHMARK_200_SCENES.md)
- [Stage 1: understand the setup](docs/STAGE_1.md)
- [Use the editor](docs/USER_GUIDE.md)
- [Configure AI and YouTube](docs/INTEGRATIONS.md)
- [Live provider checks and remaining account requirements](docs/LIVE_INTEGRATIONS.md)
- [Learning path for a junior developer](docs/LEARNING_PATH.md)
- [Function-by-function time and space complexity](docs/COMPLEXITY.md)
- [Architecture and recovery](docs/ARCHITECTURE.md)
- [Requirements and verification](docs/REQUIREMENTS.md)

Tested environment: Windows x64, Python 3.14, Node.js 24, npm 11. `backend/requirements.txt`
records exact Python dependencies; `frontend/package-lock.json` records frontend
dependencies. Media, databases, API keys, and OAuth tokens are never committed.

## Install on a fresh checkout

Run in PowerShell. If the project is already installed, skip this section and use
the start commands. Do not overwrite existing environment files containing keys.

```powershell
git clone https://github.com/zhanal/AIVE.git ai-video-editor
cd ai-video-editor
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
if (-not (Test-Path backend\.env)) { Copy-Item backend\.env.example backend\.env }
if (-not (Test-Path frontend\.env.local)) { Copy-Item frontend\.env.example frontend\.env.local }
cd frontend
npm.cmd ci
cd ..
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\Install-FFmpeg.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\Check-Setup.ps1
```

FFmpeg is installed under `.tools/ffmpeg` from the vendor linked by the official
FFmpeg download page. The helper pins version 9.1 and checks its SHA-256. It does
not alter system PATH. `ExecutionPolicy Bypass` applies only to the launched
PowerShell process, not the machine's persistent policy. Use `npm.cmd` if Windows
blocks execution of `npm.ps1`.

## Run locally

Open **three terminals** in the project root and run one command in each:

```powershell
# Terminal 1 — HTTP API
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\Start-Backend.ps1
```

```powershell
# Terminal 2 — media/AI job worker
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\Start-Worker.ps1
```

```powershell
# Terminal 3 — browser interface
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\Start-Frontend.ps1
```

Open [the editor](http://127.0.0.1:3000). The header should say **Worker ready**.
The API's [health endpoint](http://127.0.0.1:8000/health) and
[API reference](http://127.0.0.1:8000/docs) are separate pages. Press `Ctrl+C` in
each terminal to stop. All servers bind to loopback; this is a single-user local
application, not a public multi-user deployment.

Backend `.env` is loaded by both the API and worker. Restart both when it changes.
`NEXT_PUBLIC_API_BASE_URL` in `frontend/.env.local` is a public browser setting;
never put secret keys in `NEXT_PUBLIC_*` variables.

## First film without paid API calls

For the current four-slide demonstration, start the services above, then run:

```powershell
.\.venv\Scripts\python.exe scripts\Create-SceneDemo.py --verify
```

Open **Four-slide incremental demo** in the sidebar. It contains three completed
exports showing the initial render, complete reuse, and a change to only slide 3.
The [demo guide](docs/INCREMENTAL_RENDERING.md) explains how to present it and the
separate 200-scene planning checks. For the earlier narrated mixed-media example:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\Create-SampleClips.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\Create-DemoNarration.ps1
```

The second command uses an installed English Windows speech voice. Alternatively,
import your own recording. Create a project, import the sample clips and narration,
add clips to the sequence, and select the narration. Choose English for the synthetic
sample and click **Transcribe narration**. The first transcription downloads a
local speech model. Review captions, then **Render video** in **Export & publish**.
The full walkthrough and limits are in [the user guide](docs/USER_GUIDE.md).

## Verify changes

From the project root:

```powershell
.\.venv\Scripts\python.exe -m pip check
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\Test-Backend.ps1
cd frontend
npm.cmd test
npm.cmd run typecheck
npm.cmd run build
cd ..
```

The backend suite uses temporary local storage. It includes actual FFmpeg renders
in both aspect ratios, API validation and persistence, job races/recovery, AI
adapter contracts, OAuth state/PKCE, and resumable uploads with simulated network
failure. Provider contract tests use mocks and do not spend credits or upload to
YouTube. Actual model transcription and browser checks are recorded separately.
Frontend tests check sequence ordering, stable clip identity, immutable updates,
invalid moves, and independent timeline planning for 200 scenes / 30 minutes.
Stop the frontend dev server before a production build if it is using the same
`.next` directory.

## Project structure

```text
backend/app/          API, schemas, SQLite, rendering, AI adapters, worker, YouTube
backend/tests/        API, persistence, media, and provider contract tests
frontend/src/         Typed API client, workspace, media/story/export components
scripts/              Windows setup, startup, sample generation, test helpers
docs/                 Requirements, setup, learning, usage, integration notes
storage/              Local database, imported media, exports, models, private tokens
.tools/               Project-local FFmpeg (ignored)
.venv/                Python environment (ignored)
```

## Important operational limits

- One local user and one worker. One active job per project; jobs run sequentially.
- Source file limit 200 MB; source-media quota 2 GB per project. Exports and logs
  consume additional disk space. Export duration 2–1800 seconds, up to 200 scenes.
- New projects keep independent scene durations. Unchanged visuals and audio are
  cached; final assembly copies compatible streams. The cache has an 8 GiB soft
  budget, excluding exports/logs and peak working space. A separate synthetic
  200-slide / 30-minute run with zoom and captions took 25:58.6 initially, 39.0 s
  after one slide changed, and 12.7 s unchanged. See the benchmark report for
  hardware, checks and limits; these are one-run observations, not a guarantee.
- CPU rendering/transcription may take longer than the video. Model download and
  provider availability depend on the network; no completion-time guarantee.
- API and UI are intended for loopback. Public hosting requires authentication,
  authorization, resource isolation, upload hardening, and an operations design.
- Generated content and transcription need review. Verify live provider/account
  behavior before treating those integrations as ready for your workflow.

Back up `storage` while all services are stopped. Treat its `private` directory as
credentials. Recovery and safe retry behavior are documented in the architecture
guide. Never copy a live SQLite database file alone while WAL writes are active.
