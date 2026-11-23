# Project working notes

- This is a local, single-user AI Video Editor learning project.
- Read README.md and docs/REQUIREMENTS.md before expanding features. The active
  user goal is the full editor; the earlier small MVP is an incremental
  milestone. Explain the concepts behind the changes and keep evidence current.
- Backend: Python/FastAPI. Frontend: Next.js/React/TypeScript/Tailwind. Read
  frontend/AGENTS.md before editing frontend code.
- Use the project .venv for Python. Keep dependency records reproducible.
- Never commit actual environment files, API keys, media, downloaded tools,
  node_modules, .venv, or .next. Commit safe configuration examples instead.
- Keep services local to 127.0.0.1 unless public hosting is explicitly requested.
- Run checks appropriate to the changed layer and exercise the actual behavior.
  Do not make paid AI calls to verify the Stage 1 scaffold.
- Use a separate worker for future long-running renders. The HTTP request
  should create a job and return; it should not wait for FFmpeg to finish.
- No Docker or n8n is required for this project.
