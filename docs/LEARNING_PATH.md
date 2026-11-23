# Build understanding alongside the editor

Use each stage as a small development exercise. Read the relevant code, predict
what a change will do, make the change on a branch, and verify the behavior. Ask
Codex to explain unfamiliar lines; practice making small changes yourself.

| Stage | What the app does | What to learn | Demonstrate without relying on generated explanations |
| --- | --- | --- | --- |
| 1. Environment | Runs Python API and Next.js locally | Shell paths, virtual environments, dependencies, Git, environment variables, HTTP ports | Explain why `.venv` and `node_modules` are ignored but dependency records are committed. Start/stop the app and inspect `/health`. |
| 2. Media engine | Normalizes and joins clips into MP4 | Processes, arguments versus shell commands, codecs, containers, frame rate, dimensions, audio/video streams | Run ffprobe on two inputs and explain why they must be normalized before concatenation. |
| 3. Storage/API | Saves projects and validated uploads | SQL keys, transactions, schema versions, Pydantic validation, HTTP status codes, safe paths | Create a project through the API; explain a 400, 409, 413, and 422 response. |
| 4. Job worker | Processes durable jobs outside HTTP requests | Queues, state transitions, snapshots, locking, cancellation, idempotency | Stop a worker during a disposable render, restart it, and explain recovery without claiming the render succeeded. |
| 5. Frontend | Edits drafts and shows live status | TypeScript types, React state/effects/refs, async requests, forms, accessible feedback | Trace a button click through the API and database. Explain why polling must not overwrite unsaved edits. |
| 6. AI adapters | Generates scripts/voice and local captions | API boundaries, credentials, structured output, timeouts, mocks, caching, timestamps | Explain which data leaves the computer, what costs money, and why passing mock tests does not prove live access. |
| 7. Publishing | Connects an account and uploads a reviewed export | OAuth state/PKCE, refresh tokens, resumable transfers, external side effects | Explain why retrying an upload differs from retrying a read request. Locate the saved upload receipt without exposing it. |
| 8. Delivery | Documents and verifies the app | Test selection, reproducible setup, debugging, release notes, limitations | Run the checks, demo a complete local workflow, and describe two bugs you diagnosed and fixed. |

## Recommended first exercises

1. Read `docs/STAGE_1.md`. Run each service in its own terminal and explain the
   request path: browser → API → SQLite, then worker → FFmpeg → exported file.
2. Create a project named `Practice`. Import generated clips from `storage/samples`.
   Add two clips to the sequence, choose ten seconds, turn captions off, and render.
3. Add a photo and imported narration. Explain how the narration duration changes
   the required visual duration. Transcribe, correct one word, and render again.
4. Inspect `backend/tests/test_database.py`. Explain the stale-version test before
   running it. Then inspect the real-render test and its ffprobe assertions.
5. Change one user-facing validation message, check the behavior, and make a small
   descriptive Git commit. Avoid adding tests that merely duplicate text.
6. Add a useful feature only after you can trace the existing data flow. Write a
   short issue stating the behavior, an example, and how you will verify it.

## Debugging example: a misleading video duration

An MP4 can contain picture and audio tracks of different lengths. A test fixture
in `backend/tests/test_render.py` contains one second of picture but 3.01 seconds
of audio. Reading only the container duration made the editor believe it had
3.01 seconds of usable footage.

Read `test_import_keeps_picture_and_audio_durations_separate` and
`test_stale_container_duration_cannot_hide_missing_video_frames`. Explain why
checking only the final file's existence or container duration would miss this
bug. Then trace `inspect_media` and `render_video` to see how stream durations
and encoded frame counts prevent an incorrect successful result. This is an
example of a regression test built around observed wrong behavior.

## Use this project in a junior developer interview

For algorithm analysis, use the [current complexity reference](COMPLEXITY.md).
Start with file hashing, frame planning, media-panel asset lookup, and job-history
queries. For each, name the input variable, identify repeated work, distinguish
additional RAM from output on disk, and explain what changes when input doubles.

Prepare a three-minute demo: create a project, show validated media, build a cut,
preview a saved export, and explain a failed job. Keep a short architecture diagram
and reproducible commands in the README. Be clear about which services you tested
with real accounts and which only have contract tests.

Be ready to answer: Why a separate worker? Why SQLite here? What happens after a
crash? How are conflicting edits detected? How are API keys protected? How would
you support several users? What would you change before public hosting?

This is a portfolio project, not a substitute for fundamentals. Alongside it,
practice Python/JavaScript control flow and data structures, SQL joins, Git conflict
resolution, reading stack traces, HTTP, and explaining a small function aloud.
Choose either Python backend or TypeScript frontend as your first interview focus;
you can still explain how the other side interacts with it.
