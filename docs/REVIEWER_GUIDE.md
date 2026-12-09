# Reviewer guide: implementation and review path

This guide explains how the AI Video Editor is implemented and where to inspect
its behavior. Updated 2026-11-27 for export optimizations and a full synthetic benchmark,
following the stable-node baseline `0980a90`. Setup instructions live in the [README](../README.md); detailed test
results and their limitations live in [VERIFICATION.md](VERIFICATION.md).

## 1. Scope and delivery status

The application is a local, single-user studio for narrated videos. A user imports
video, images, and audio, arranges a sequence, adds a script, narration, captions,
and music, and exports a 1080p MP4 in portrait or landscape format. OpenAI script
generation, ElevenLabs narration, and YouTube publishing have implemented
integration paths.

The local editing, rendering, persistence, and transcription workflows have
recorded verification. Live OpenAI/ElevenLabs calls and YouTube account connection
and publishing remain unverified. Their automated checks use simulated provider
responses. The project is not presented as a deployed, multi-user service.

The current scope is maintained in [REQUIREMENTS.md](REQUIREMENTS.md).
[MVP_SCOPE.md](MVP_SCOPE.md) describes an earlier, smaller milestone.

## 2. Suggested review order

1. Read the architecture diagram below to understand process boundaries.
2. Follow `Workspace.run` → `submit_job` → `Database.enqueue` →
   `process_one` → `render_video` to trace one export.
3. Inspect the clip example and `moveClip` to understand sequence editing.
4. Review version checks, job snapshots, cancellation, and migration in the
   database and worker modules.
5. Run the checks and short manual walkthrough in section 10. Compare results
   with the evidence record, especially the external integration limitations.

## 3. Runtime architecture

Three processes run independently: Next.js serves the interface on port 3000,
FastAPI handles HTTP requests on port 8000, and a Python worker polls SQLite for
jobs. Both servers bind to `127.0.0.1`. No Docker, n8n, Redis, or separate queue
service is required.

```mermaid
flowchart TD
    User[User] --> UI[React workspace served by Next.js]
    UI -->|Commands, uploads, polling| API[FastAPI on port 8000]
    API -->|Projects, assets, jobs| DB[(SQLite)]
    API -->|Import and serve media| Files[Local storage]
    Worker[Single Python worker] -->|Claim jobs and save results| DB
    Worker --> Render[FFmpeg and ffprobe]
    Worker --> Whisper[Local faster-whisper]
    Worker --> Providers[OpenAI and ElevenLabs APIs]
    Worker --> YouTube[YouTube upload API]
    API -->|OAuth connection| Google[Google OAuth]
    Worker --> Files
    Render --> Files
    Whisper --> Files
    UI -->|Preview and download through API| API
```

SQLite stores metadata and durable job state; media bytes stay in files. The API
performs validation, storage operations, and import inspection. Long renders,
transcription, generation, and uploads to YouTube run in the worker so the
request that submits them can return HTTP 202.

## 4. Source map

| Source | Responsibility and review focus |
| --- | --- |
| [workspace.tsx](../frontend/src/components/workspace.tsx) | Owns selected project, editable draft, dirty state, polling, save, and job submission. |
| [media-editor.tsx](../frontend/src/components/media-editor.tsx), [sequence.ts](../frontend/src/lib/sequence.ts) | Library, trims, stable clip IDs, drag/keyboard/position controls, and immutable rearrangement. |
| [scene-preview.tsx](../frontend/src/components/scene-preview.tsx), [timeline.ts](../frontend/src/lib/timeline.ts) | Source-based draft playback, independent/legacy planning, frame-based seeking, browser audio, and binary scene lookup. |
| [story-editor.tsx](../frontend/src/components/story-editor.tsx) | Script, narration, transcription, captions, and volume controls. |
| [export-editor.tsx](../frontend/src/components/export-editor.tsx) | Render history, preview, download, publishing metadata, and upload confirmation. |
| [api.ts](../frontend/src/lib/api.ts) | TypeScript contracts, HTTP wrapper, error conversion, and media URLs. |
| [main.py](../backend/app/main.py) | HTTP routes, local request guards, import handling, project validation, and job submission. |
| [schemas.py](../backend/app/schemas.py) | Pydantic request models, limits, caption ordering, and unique clip-ID validation. |
| [database.py](../backend/app/database.py) | SQL schema/migration, version checks, asset quota, queue transactions, and job state. |
| [worker.py](../backend/app/worker.py) | Worker lock, heartbeat, job dispatch, result application, cancellation, and recovery. |
| [render.py](../backend/app/render.py), [media.py](../backend/app/media.py) | Clip planning, media inspection, FFmpeg execution, output verification, and file hashing. |
| [render_cache.py](../backend/app/render_cache.py) | Content keys, compatible encoding profile, checksum receipts, validated reuse, atomic artifact publication, and soft LRU budget. |
| [providers.py](../backend/app/providers.py), [youtube.py](../backend/app/youtube.py) | AI/transcription adapters, OAuth, resumable upload, and upload receipts. |
| [config.py](../backend/app/config.py) | Shared paths, limits, environment loading, executable discovery, and storage containment. |
| [scripts](../scripts) | PowerShell installation, launch, sample generation, and backend test helpers. |

The UI uses React/TypeScript and Next.js, with Tailwind dependencies and styles
in [globals.css](../frontend/src/app/globals.css). The backend uses Python/FastAPI,
Pydantic, and explicit `sqlite3` queries. Exact installed dependency records are
in [requirements.txt](../backend/requirements.txt) and
[package-lock.json](../frontend/package-lock.json).

## 5. Data model and storage

| Table | Main data | Relationship / invariant |
| --- | --- | --- |
| `projects` | Name, topic, script, language, settings JSON, version, timestamps | Each successful edit increments `version`. |
| `assets` | Project ID, original display name, generated storage path, kind, size, SHA-256, metadata JSON | Belongs to a project; metadata includes inspected media properties. |
| `jobs` | Project ID, kind, status, progress, phase, payload/result JSON, error, request ID, cancellation flag | Unique request ID; at most one queued/running job per project. |
| `runtime` | Key/value JSON | Worker heartbeat and temporary OAuth state. |

Clips and captions are embedded in project settings. A clip references an asset
by ID; it is not a separate SQL row. Job payloads store a serialized snapshot of
the saved project, asset metadata, and command. The original media files are
referenced, not duplicated into SQLite or copied for every job.

Default storage layout:

```text
storage/
  editor.sqlite3                   # projects, assets, jobs, runtime
  projects/<project-id>/assets/     # imported and generated source media
  projects/<project-id>/exports/    # verified completed MP4 files
  work/<job-id>/                    # intermediate files, plans, subtitles, logs
  cache/render/                    # visual/caption/audio artifacts and receipts
  models/                          # downloaded transcription models
  private/                         # OAuth tokens and upload receipts
  worker.lock                      # exclusive worker ownership
```

The API and worker load the same backend environment configuration and storage
root. SQLite uses foreign keys, parameterized queries, short transactions, and
WAL mode. These choices support the current single-machine workload.

## 6. Clip nodes and sequence editing

Each occurrence has a stable `id`, independent of its source `asset_id`:

```json
[
  {"id": "opening", "asset_id": "video-a", "start": 0, "duration": 5},
  {"id": "detail", "asset_id": "video-a", "start": 7, "duration": 2}
]
```

This is an illustrative `settings.clips` fragment, not a complete API request.
Both nodes use the same file but have independent trims. The array determines
playback order. Moving `detail` to position 1 changes the order to
`[detail, opening]` while retaining both IDs and their settings.

The sequence can contain 0–200 nodes; rendering requires at least one. The UI
supports adding/removing nodes, dragging a grip to another row, entering a
position, adjacent arrows, and keyboard movement. React keys rows by clip ID,
so an occurrence retains its identity when its position changes. Removal affects
the sequence only and does not delete the source asset.

`moveClip` finds the ID, copies the reference array, removes the occurrence, and
inserts it at the requested final index. Invalid or unchanged moves return the
original array. A real move takes **O(C) time and O(C) extra references**, where
C is the clip count; no video bytes are copied. An asset-ID Map replaces repeated
library scans, making media-panel rendering expected O(A + C) under the usual
hash-map model. Full assumptions are in [COMPLEXITY.md](COMPLEXITY.md).

Schema version 2 assigns missing clip IDs to existing project settings in a
startup transaction and increments versions for changed projects. Historical
job snapshots remain unchanged. New input with duplicate occurrence IDs is
rejected; repeated asset IDs are allowed. Migration behavior is covered by
[test_database.py](../backend/tests/test_database.py).

Each clip additionally stores `effect` and `revision`. The server derives revision
changes from source/trim/duration/effect edits; a move preserves the revision.
These fields, `timing_mode`, and `music_offset` have backward-compatible defaults
without changing schema version 2. New projects use independent durations; older
projects keep Fit mode. Cache identity is based on content and effective parameters,
so a changed project version or a reordered scene does not force re-encoding.

## 7. A render request, end to end

```mermaid
sequenceDiagram
    participant UI as React workspace
    participant API as FastAPI
    participant DB as SQLite
    participant W as Worker
    participant F as FFmpeg / ffprobe
    UI->>API: PUT project with expected version (if draft is dirty)
    API->>DB: Validate and update matching version
    DB-->>API: Saved project with incremented version
    API-->>UI: Saved project
    UI->>API: POST job (kind=render, request_id)
    API->>DB: Store saved inputs as queued snapshot
    API-->>UI: 202 with job
    W->>DB: Claim oldest queued job transactionally
    W->>F: Plan, normalize, join, mix, and inspect
    W->>DB: Progress updates and terminal result
    UI->>API: Poll project detail and job history
    API->>DB: Read persisted state
    API-->>UI: Status and export metadata
    UI->>API: GET completed job video
    API-->>UI: Stream MP4
```

The diagram shows the successful path. Review these controls alongside it:

- **Draft protection:** polling updates saved state but keeps a dirty draft.
  Polling schedules the next refresh 2.5 seconds after the previous one finishes.
- **Optimistic concurrency:** project saves include the version originally read.
  The SQL update matches both ID and version; a stale save receives HTTP 409.
- **Snapshot isolation:** later edits do not change an already queued job's
  serialized inputs. A generated script/narration result is applied automatically
  only if the original project version still matches; otherwise it remains in
  history for explicit application to the draft.
- **Idempotent submission:** resubmitting the same request ID and command returns
  the existing job; reusing it for a different command produces a conflict.
  This does not guarantee exactly-once execution at an external provider.
- **Queue ownership:** a partial unique index prevents two active jobs for one
  project. One worker processes jobs sequentially and holds an OS file lock.
- **Failure and cancellation:** jobs end as `completed`, `failed`, or `cancelled`.
  Queued cancellation is immediate; running cancellation is cooperative. FFmpeg
  is terminated through its owned subprocess. Provider calls/model loading may
  finish before cancellation can be observed, and paid results may be retained.
- **Restart recovery:** after acquiring the lock, the worker marks previously
  running jobs failed with an interruption message. Queued work remains queued;
  uncertain paid/publishing operations are not automatically retried.

## 8. Rendering and provider boundaries

`render_video` operates on the job snapshot. In independent mode, `plan_scenes`
rounds each duration up to 30-fps frames and sums them in O(C); narration longer
than the timeline is rejected. Fit mode retains `plan_clips`, using narration's
audio duration when selected or the target otherwise. That planner distributes
frames across capacities and can extend photos. Picture/audio lengths remain
separate; insufficient video footage produces an error.

The renderer validates caption timing/source before encoding. It reuses verified
visual artifacts or encodes only misses, then caches captioned derivatives and the
audio mix independently. Source clip audio is muted; audio must be selected
separately. Compatible scene outputs and mixed AAC audio are joined with stream
copy. The final H.264/AAC MP4 is checked for video
dimensions, frame count, and stream durations before it is moved to exports.
The concat and audio mux now share one invocation, avoiding a joined visual
intermediate. Successful jobs remove normalized images,
retaining reusable artifacts, diagnostic plans, subtitles, and logs. A soft 8 GiB
LRU budget evicts cache artifacts unused by the current export. Failed work can
leave intermediates for diagnosis. Full dependency/retention rules and the
four-slide presentation are in [INCREMENTAL_RENDERING.md](INCREMENTAL_RENDERING.md).

Up to two scenes execute concurrently inside the single worker. Per-key locks
deduplicate concurrent identical requests, indexed results preserve scene order,
and failures cancel sibling work. Matching artifact checksums reuse saved probe
results; byte hashing still detects corruption. Ordered scene/audio keys can
reuse a checksum-verified completed MP4, with the new job pointing to the same
immutable file. Cancellation polling reads one SQL flag instead of decoding the
full project snapshot. See `scripts/Benchmark-Rendering.py` for an isolated real
worker benchmark and compressed-picture/full-decode validation.

Provider-specific work is behind explicit job kinds:

| Kind | Implementation |
| --- | --- |
| `script` | OpenAI returns structured title/narration data for validation and optional application to the project. |
| `narration` | ElevenLabs returns audio with timing data; the worker stores an asset and captions. Matching script/voice/model results can be reused from local cache. |
| `transcription` | FFmpeg decodes mono samples; local faster-whisper produces timed captions. The model is downloaded on first use. |
| `render` | Local deterministic montage pipeline described above. |
| `publish` | Uploads a selected completed export using YouTube OAuth credentials and resumable upload receipts. |

Publishing stores the selected channel and export in the job payload. Receipts
preserve the upload session, fingerprint, and eventual video ID. The video ID is
checkpointed before optional thumbnail work, so a thumbnail failure does not
silently discard evidence of an uploaded video. Changed inputs/account cannot
silently resume an existing upload. See [INTEGRATIONS.md](INTEGRATIONS.md) for
configuration; live provider verification is still outstanding.

## 9. HTTP interface

Routes are defined in [main.py](../backend/app/main.py). With the API running,
`http://127.0.0.1:8000/docs` exposes the generated schemas.

| Method and path | Purpose |
| --- | --- |
| `GET /health`, `GET /api/status` | API health, worker heartbeat, tool availability, and integration configuration flags. |
| `GET /api/projects`, `POST /api/projects` | List or create projects. |
| `GET /api/projects/{id}`, `PUT /api/projects/{id}` | Retrieve project/assets/jobs or save a versioned edit. |
| `POST /api/projects/{id}/assets` | Validate and store one multipart media upload. |
| `GET /api/assets/{id}/content` | Stream source media. |
| `POST /api/projects/{id}/jobs` | Queue a saved-input snapshot for the requested operation. |
| `GET /api/jobs/{id}`, `POST /api/jobs/{id}/cancel` | Inspect or request cancellation. |
| `GET /api/jobs/{id}/video` | Stream completed export; `?download=true` requests attachment disposition. |
| `POST /api/youtube/connect`, `GET /oauth/youtube/callback` | Start and complete OAuth. |
| `POST /api/youtube/disconnect` | Remove local token; does not revoke the wider Google grant. |

Mutation requests require `X-Editor-Request: 1` and a valid `Content-Length`;
browser origins and hostnames are restricted. The frontend wrapper supplies the
custom header. These controls are not user authentication. Pydantic validates
request shape, while endpoints and rendering perform contextual checks.

## 10. Verification and reviewer walkthrough

Install and start the app using the [README](../README.md). From the project root,
the automated checks are:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\Test-Backend.ps1
cd frontend
npm.cmd test
npm.cmd run typecheck
npm.cmd run build
cd ..
```

Stop the frontend development server before building into the same `.next`
directory. Tests use separate local storage and provider contract tests do not
spend credits or publish videos. Test files map to these review concerns:

| Tests | Main evidence |
| --- | --- |
| [test_api.py](../backend/tests/test_api.py) | Request guards, real image import, stale saves, asset ownership, job submission, saved node order, and 200-scene validation. |
| [test_database.py](../backend/tests/test_database.py) | Persistence, migration, immutable saved snapshots, duplicate commands, concurrent claim, cancellation, and recovery. |
| [test_render.py](../backend/tests/test_render.py) | Real FFmpeg exports in both formats, subtitles, stream-duration regressions, and running-process cancellation. |
| [test_incremental.py](../backend/tests/test_incremental.py) | Four-slide real renders, layer invalidation, unchanged reuse, reorder, cancelled/corrupt cache, compressed picture hashes, and 200-scene planning. |
| [test_worker.py](../backend/tests/test_worker.py) | Exclusive worker lock and release. |
| [test_providers.py](../backend/tests/test_providers.py) | Simulated AI contracts, missing-key errors, timing validation, and transcription decoder boundary. |
| [test_youtube.py](../backend/tests/test_youtube.py) | Simulated OAuth state/PKCE, resumable transfer, cancellation, and thumbnail-failure recovery. |
| [sequence.test.mjs](../frontend/tests/sequence.test.mjs) | Stable occurrence identity, preserved trims, immutable moves, invalid positions, and 40-node permutations. |
| [timeline.test.mjs](../frontend/tests/timeline.test.mjs) | 200 scenes / 1800 seconds, independent durations, binary lookup boundaries, legacy fitting, and invalid-input feedback. |

The 2026-11-26 run passed **41 backend tests and 8 frontend tests**. TypeScript and
the production build passed. The real HTTP/worker demo recorded 4 scenes encoded,
then 4 reused, then 1 encoded / 3 reused. Browser draft playback, seeking, source
replacement and MP4 playback were exercised. Earlier rearrangement/layout checks
remain historical evidence; see the dated entries in `VERIFICATION.md`.

A short manual review needs no paid AI credentials:

1. Start API, worker, and frontend; confirm the worker is ready. Create a project
   and import generated samples or local media using the README walkthrough.
2. Add the same video twice, assign different trims, and move one occurrence by
   drag, direct position entry, or keyboard. Verify the other occurrence keeps
   its settings. Save, reload, and reopen the project to check persistence.
3. Add imported narration; transcribe locally and review captions, or disable
   subtitles. Use sufficient footage/photos to cover the narration.
4. Render once in each format. Inspect progress, preview, duration, captions,
   audio, and downloaded output. Later edits should not alter an existing export.
5. Review automated negative cases for stale versions, insufficient footage,
   duplicate IDs, cancellation, and worker restart alongside the successful path.

Browser file-picker completion and the browser's saved download file were not
verified by the previous automation; real HTTP upload/download paths were checked.
Live AI, OAuth, and publishing need a separate configured-account review.

## 11. Constraints and extension points

Current limits include 200 scenes, 2,000 caption cues, 12,000 script characters,
200 MiB per source file, 2 GiB of source media per project, and exports up to
1800 seconds. Completed exports and logs consume additional, uncapped disk space.
Project deletion and a graphical timeline editor are not implemented.
Per-scene AI narration and cross-scene transitions are also follow-up work.

Secrets live in ignored backend configuration/private storage, not browser
variables. The application does not encrypt those files. File paths are resolved
under storage, FFmpeg uses argument arrays and restricted input protocols, and
imports are inspected rather than trusted by extension alone. Public deployment
would need authentication, ownership, stronger media isolation, and operational
controls beyond this local design.

For extension review, inspect the actual bottleneck first: project/history polling
returns full lists and snapshots, legacy Fit planning retains an O(C²) bound, and
rendering uses disk intermediates and checksum reads. Independent planning is O(C).
The planner checks are supplemented by a real-worker
[200-scene / 30-minute benchmark](BENCHMARK_200_SCENES.md). Pagination,
lightweight status responses and broader retention are natural next steps. A new job type spans
the schema, frontend command/control, worker dispatch, implementation adapter,
and tests. Backup/restore and migration guidance are in
[ARCHITECTURE.md](ARCHITECTURE.md).
