# Stage 1: understand and run your foundation

The aim is to understand a browser-to-API request and recreate your development
environment. The full editor now includes later stages; this lesson deliberately
uses the small connection-check page at `/setup` so you can learn the foundation
first. See README.md for the complete app's three-service startup.

## 1. Open the correct folder

Open the `ai-video-editor` folder in VS Code, not its parent. Use **File > Open
Folder** or run `code .` from the project root. Open two integrated terminals
using **Terminal > New Terminal**.

The project is a separate Git checkout. `origin` is the nickname for the GitHub
repository at `https://github.com/zhanal/AIVE.git`, selected on 12 December 2026.
The earlier destination is retained locally as `previous-origin` for reference.
GitHub access and the first push succeeded after matching the remote's SHA-256
format. See [GIT_REPOSITORY.md](GIT_REPOSITORY.md) for the preserved history,
local recovery backup and mapping of earlier commit IDs.

```powershell
git status
git remote -v
```

Understand these distinctions:

| Term | Meaning |
| --- | --- |
| Working tree | The files you are editing now |
| Stage / `git add` | Choose which changes belong in a commit |
| Commit | A local snapshot with an explanation |
| Branch | A name pointing to a line of commits |
| Push | Copy local commits to a remote repository |
| `.gitignore` | Rules excluding generated, private, or large files from new tracking |

Never assume a saved file has been committed or pushed. `.gitignore` does not
remove secrets from past commits; avoid committing them in the first place.

## 2. Understand the environments

Python runs backend code; Node.js runs the frontend development server and
build tools. React describes the interface, Next.js supplies application
structure, TypeScript checks types, and Tailwind supplies styling utilities.

Python's `.venv` folder contains a separate interpreter environment and its
installed packages. Calling `.venv\Scripts\python.exe` explicitly selects it,
so you do not need to activate it. `pip` installs Python packages; `npm`
installs JavaScript packages into `frontend/node_modules`.

`backend/requirements.txt` records exact Python package versions.
`frontend/package.json` describes direct dependencies and commands, while
`package-lock.json` records their resolved dependency tree. `npm ci` uses that
lockfile to reproduce an installation. Commit these small files, not the
installed packages themselves.

SQLite is an embedded database: Python already includes access to it. MySQL,
Redis, and a separate database server are unnecessary at this stage.

FFmpeg processes media; ffprobe reads media information. The installer puts
them under `.tools` without changing system settings. They will be used in
Stage 2. A missing global command does not mean the local copy is missing.

## 3. Start and inspect the API

Run from the project root in terminal 1:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\Start-Backend.ps1
```

Uvicorn is the process listening for HTTP requests. FastAPI maps an HTTP method
and path to a Python function. Open http://127.0.0.1:8000/health and expect:

```json
{"status":"ok","service":"ai-video-editor-api"}
```

In `backend/app/main.py`, `@application.get('/health')` registers a GET endpoint. The
function returns a Python dictionary, which becomes a JSON response with HTTP
status 200. This only proves that the API responds; it does not inspect any
AI provider, worker, or renderer.

Open http://127.0.0.1:8000/docs, expand `GET /health`, choose **Try it out**, then
**Execute**. Read the status code and response body.

## 4. Start the frontend and trace a request

Run from the project root in terminal 2:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\Start-Frontend.ps1
```

Open http://127.0.0.1:3000/setup and press **Check connection**. Expect **Backend
connected**. The request travels like this:

```text
Browser button -> GET http://127.0.0.1:8000/health
               -> FastAPI health() -> JSON response -> React updates the page
```

`127.0.0.1` means your own machine. Ports 3000 and 8000 distinguish two
listening processes. Different ports are different browser origins. CORS is
the server's permission for a browser page at a different origin to read its
response; it is not authentication. Here only the two local frontend origins
are allowed.

In browser developer tools, open the **Network** tab and press the button
again. Find the `health` request and inspect its URL, status, and JSON response.

## 5. Read three small pieces of code

1. `backend/app/main.py`: the API application and health function.
2. `frontend/src/app/setup/page.tsx`: the setup page and its component structure.
3. `frontend/src/components/connection-check.tsx`: the button's event handler,
   HTTP request, and state changes.

`"use client"` makes the connection-check component interactive. React state
records whether it is idle, checking, connected, or unavailable. The response
is validated at runtime: TypeScript types alone cannot guarantee what a
network server returns.

The request has a five-second timeout so a connection problem does not leave
the button waiting forever. The page only reports success after a real,
expected response.

## 6. Configuration and secrets

`.env.example` is a safe, committed template. `.env` or `.env.local` is your
ignored local configuration. No paid service or API key is needed now.

`NEXT_PUBLIC_API_BASE_URL` is public because the browser needs the API address.
Never put credentials in a `NEXT_PUBLIC_` variable. The backend API-key
settings are now read by the API and worker, but this health check makes no paid
calls. Restart both backend processes after changing provider configuration.

## 7. Try three exercises

1. Change the heading in `src/app/setup/page.tsx`, save, and watch the browser update. Read
   `git diff` to see precisely what changed. Restore your wording manually if
   you do not want to keep it.
2. Stop only the backend with `Ctrl+C`, press **Check connection**, and explain
   why the page still loads but the check fails. Restart the backend and retry.
3. Use the API docs to make a health request and explain the difference between
   its HTTP status code and the JSON `status` field.

For a change you want to keep, practice a focused commit:

```powershell
git switch -c codex/practice-heading
git diff
git add frontend/src/app/setup/page.tsx
git commit -m "Update the workspace heading"
git status
```

## Ready for Stage 2 when you can explain

- Why there are two development servers.
- What happens after clicking **Check connection**.
- Why `.venv`, `node_modules`, keys, and videos stay out of Git.
- How dependency files let someone recreate the environment.
- Why a local commit and a GitHub push are different actions.

Start with the [Python tutorial](https://docs.python.org/3/tutorial/) if you
already know basic programming, the [FastAPI first steps](https://fastapi.tiangolo.com/tutorial/first-steps/)
for HTTP endpoints, and [React Foundations](https://nextjs.org/learn/react-foundations)
for interface basics. Read the topics you need for the exercise rather than
trying to complete every course before building.
