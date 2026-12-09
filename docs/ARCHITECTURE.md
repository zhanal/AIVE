# Architecture and recovery

```mermaid
flowchart LR
    UI[Next.js browser workspace] -->|HTTP commands and reads| API[FastAPI]
    API --> DB[(SQLite projects / assets / jobs)]
    API --> Files[Local media storage]
    Worker[Single Python worker] -->|Claims queued jobs| DB
    Worker --> FFmpeg[FFmpeg and ffprobe]
    Worker --> Whisper[Local faster-whisper model]
    Worker --> AI[OpenAI / ElevenLabs]
    Worker --> YouTube[YouTube resumable upload]
    FFmpeg --> Files
    UI -->|Preview / download| API
```

## Boundaries

The API validates commands, persists project edits, checks uploads, and queues
jobs. It does not run a long render inside an HTTP request. SQLite stores metadata
and job state; large binary files stay on disk. Parameterized SQL, foreign keys,
short transactions, and WAL are used for this single-machine deployment.

The frontend maintains a draft separately from the latest saved project. Each
project has an increasing version. An update must include the version it read;
a stale update receives HTTP 409. Polling does not overwrite a dirty draft. AI
results use the same version check and remain available in job history if their
automatic application would overwrite an intervening edit.

Each command includes a request ID. Repeating the same command ID returns its
existing job; changing its meaning is rejected. Jobs contain a snapshot of project
settings and asset metadata. The database enforces one queued/running job per
project, and one locked worker processes the queue sequentially.
Within one render job, up to two scene tasks run concurrently; completed scenes
are placed back in timeline order. Per-key locks prevent duplicate cache builds,
and a scene failure cancels queued tasks and terminates sibling FFmpeg processes.
Set `VIDEO_EDITOR_RENDER_SCENES=1` for sequential rendering on constrained machines.

## Clip identity and order

`settings.clips` is an ordered, variable-length array capped at 200 occurrences.
Each clip stores `{id, asset_id, start, duration, effect, revision}`. `id` identifies this occurrence;
`asset_id` identifies the source file, which may be reused. React uses the clip ID
as its row key, and edits/moves/removals select by ID. A move copies the array of
references and changes order; it preserves clip objects and never copies media.
Array movement costs O(C) time and O(C) extra references for C clips.

An asset-ID Map avoids scanning the library for each sequence row. Its build is
O(A), and lookups use the conventional expected O(1) hash-map model. The complete
media panel now performs expected O(A + C) work per render, excluding decoding,
layout, and painting. See `COMPLEXITY.md` for the full cost model.

SQLite schema version 2 assigns missing clip IDs to existing project settings
inside a startup transaction. The API and worker serialize this migration with
`BEGIN IMMEDIATE`. Changed projects increment their version so stale drafts
cannot overwrite the migration. Historical job snapshots remain unchanged.
Validation assigns IDs for legacy API inputs that omit them and rejects duplicate
occurrence IDs. Back up storage before upgrading; rollback requires the matching
source revision and pre-upgrade database.

The incremental-render fields are additive JSON defaults; schema version stays 2.
Existing settings read as `timing_mode="fit"`, motion `none`, revision 1, and music
offset 0. New projects explicitly select `"scenes"`. Saves derive scene revisions
from changed visual fields within the version-checked transaction. Client revision
numbers are not trusted. Historical job snapshots remain untouched.

Independent scene planning sums frame-aligned durations in O(C). The worker builds
content-addressed visual scenes, optional captioned derivatives, and a separate
audio mix; the final join/mux uses stream copy. Cache keys include actual source
hashes and effective encoding dependencies. Draft preview reads originals, and
unchanged polling responses do not replace the draft object or pause playback.
Source and artifact bytes are still hashed on reuse. A receipt now records the
successful media-validation contract, avoiding a new probe for identical bytes.
The final concat and audio mux run in one stream-copy process. A project-local
receipt can reuse a checksum-verified completed MP4 with the same ordered scene
keys and audio key. Several completed jobs may therefore refer to the same file;
future retention must account for those references before deleting exports.
Dependency rules, cache retention, and measured evidence are in
[INCREMENTAL_RENDERING.md](INCREMENTAL_RENDERING.md).

## Job state machine

```mermaid
stateDiagram-v2
    [*] --> queued
    queued --> running: worker claims transactionally
    queued --> cancelled: cancel request
    running --> completed: output verified
    running --> failed: operation fails
    running --> cancelled: cancellation observed
    running --> failed: worker restarts after interruption
```

The OS file lock prevents a second worker from resetting jobs owned by a live
worker. A heartbeat tells the UI whether it is online. FFmpeg runs without a shell,
with argument arrays, a timeout, and cooperative cancellation. Only the subprocess
created by this operation is terminated. Rendering reuses valid cached scenes or
encodes missing ones, prepares captions/audio independently, joins compatible
streams, probes the final file, then moves it into exports. The joined visual
intermediate and normalized source images are removed on success; cached scenes,
diagnostic logs and plans remain, subject to the cache's soft LRU budget.
Failed work directories may contain intermediate files for diagnosis.

## External side effects

AI calls have no automatic paid retry. Narration artifacts are cached by script,
voice, and model. A crash between a provider charging the account and the application
saving its result remains an uncertainty; the app does not claim exactly-once
external execution. Review the account/job before issuing a new request.

YouTube upload receipts persist the session URI, content/metadata/account
fingerprint, and final video ID in private local storage. Retrying queries the
server's accepted-byte offset. Completed IDs are checkpointed before optional
thumbnail work. Changed metadata/account cannot silently resume the old session.
Expired or uncertain sessions require channel inspection before a replacement.

## Local security and limits

This is one user's loopback application. It has no account system or authorization
for several users. A custom mutation header and origin checks block ordinary
cross-origin browser writes; they are not user authentication. Trusted-host checks
and loopback binding reduce accidental exposure. Uploaded media is validated for
size, extension, actual content, duration, and dimensions. Files use generated
storage names and resolved paths must remain under storage. Media inputs are
restricted to local file/pipe protocols; FFmpeg is not a network-fetch service.

Secrets stay in backend environment files or `storage/private`. These are ignored
by Git but are not encrypted by the application. OAuth callback query strings are
excluded from normal access logs. Do not publish logs, storage, or environment
files without reviewing their contents.

Public hosting would require a separate design for authentication, ownership,
rate limits, hostile-media isolation, quotas including exports, backups, TLS,
observability, and concurrent workers. This local implementation does not claim
those deployment properties.

## Backup and restore

Stop all three services. Copy the entire `storage` directory to a protected backup,
including SQLite and its auxiliary files if present. Keep the matching source
revision and environment configuration securely. Restore into the intended storage
directory while the app is stopped, then start the API and worker. Interrupted jobs
are recovered explicitly. Never copy only a live database file and assume WAL
transactions were included. Test restoration on a separate directory before relying
on a backup.
