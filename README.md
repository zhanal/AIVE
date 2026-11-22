# AI Video Editor

A learning project for creating short, narrated vertical videos with Python and
Next.js. Repository: https://github.com/bustler-asia/video_editor

**Current implementation: Stage 1, local project foundation.** The frontend has
a real backend connection check. The API provides `GET /health` and interactive
documentation. Uploads, rendering, AI calls, and database tables are future work.

## Start here

Read [the Stage 1 learning guide](docs/STAGE_1.md) while running the app. The
[MVP scope](docs/MVP_SCOPE.md) defines what we will build and its limits.

Tested setup: Windows x64, Python 3.14, Node.js 24, npm 11. Use a recent Git and
VS Code. Dependencies are pinned by `backend/requirements.txt` and
`frontend/package-lock.json`; `.venv` and `node_modules` are regenerated locally.

## Install on a fresh checkout

Run these commands in PowerShell. Skip the clone step when already in this
repository. Do not recreate an existing environment just to start the app.

```powershell
git clone https://github.com/bustler-asia/video_editor.git ai-video-editor
cd ai-video-editor
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
Copy-Item backend\.env.example backend\.env
Copy-Item frontend\.env.example frontend\.env.local
cd frontend
npm.cmd ci
cd ..
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\Install-FFmpeg.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\Check-Setup.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\Create-SampleClips.ps1
```

The FFmpeg helper downloads the Windows essentials release linked from the
[official download page](https://ffmpeg.org/download.html), checks its published
SHA-256, and extracts it under `.tools/ffmpeg`. It changes no system PATH setting.
The helper pins release 9.1 from the Gyan build's GitHub mirror and its published
asset digest. See the setup record in `docs/SETUP_STATUS.md` for verification.

No AI API keys are required for Stage 1. Backend `.env` is a template for later
integrations and is not loaded by the current API. Never put secret keys in
variables prefixed `NEXT_PUBLIC_`: those values are sent to the browser.

## Run locally

Open two PowerShell terminals in the project root.

Terminal 1, backend:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\Start-Backend.ps1
```

Terminal 2, frontend:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\Start-Frontend.ps1
```

- App: http://127.0.0.1:3000
- Health response: http://127.0.0.1:8000/health
- Interactive API documentation: http://127.0.0.1:8000/docs

Click **Check connection** in the app. The expected result is **Backend
connected**. Press `Ctrl+C` in each terminal to stop its server. Both bind to
loopback, so this setup is intended for your own machine, not public hosting.
`ExecutionPolicy Bypass` applies only to the launched PowerShell process and
does not change the machine's execution policy.

## Structure

```text
backend/
  app/main.py                 FastAPI application and health endpoint
  requirements.txt            Exact Python dependencies
  .env.example                Safe configuration template
frontend/
  src/app/page.tsx            Home page
  src/app/layout.tsx          Shared page layout
  src/components/             Interactive connection check
  package.json                Scripts and frontend dependencies
  package-lock.json           Resolved dependency versions
scripts/                      Windows setup and start helpers
docs/                         Scope and learning notes
storage/                      Local media and later database files (ignored)
.venv/                        Local Python environment (ignored)
.tools/                       Downloaded media tools (ignored)
```

## Verify the foundation

From the project root:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\Check-Setup.ps1
.\.venv\Scripts\python.exe -m pip check
cd frontend
npm.cmd run typecheck
npm.cmd run build
cd ..
```

The setup check reports installed dependencies. The type check catches invalid
TypeScript; the build checks that Next.js can compile the page. The browser's
connection check verifies the actual frontend-to-backend request. These do not
claim that future rendering or AI features are implemented.

## Troubleshooting

- **Backend unavailable:** start the backend and open `/health` directly. Check
  that `frontend/.env.local` points to port 8000; restart Next.js after editing it.
- **Port in use:** stop the existing instance you started. Do not kill an
  unrelated process. Changing the frontend port also requires updating the
  backend's permitted CORS origins in `backend/app/main.py`.
- **`npm.ps1` blocked:** use `npm.cmd`, as the instructions do.
- **No `ffmpeg` command in a normal terminal:** the project-local install is
  intentional. Find it with `Get-ChildItem .tools\ffmpeg -Recurse -Filter ffmpeg.exe`.
  Stage 2 will use that executable from the renderer.
- **Legacy npm configuration warnings:** this machine has existing `polyfill`,
  `vue`, and `webpack` npm settings. They did not prevent installation. This
  project does not change your global npm configuration.

## Next milestone

Stage 2 will use the three synthetic clips under `storage/samples`, inspect them
with ffprobe, and join them into one vertical MP4 from a Python command. Learn that
flow before adding uploads, queues, AI providers, or YouTube publishing.
