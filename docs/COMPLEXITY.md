# Time and space complexity of the current editor

Baseline reviewed on 2026-11-23 against source commit `00ce1a9`, then updated for
stable nodes and schema-v2 migration. Updated 2026-11-26 for incremental rendering
in the section below, which supersedes affected baseline rows. This is static
analysis, not a performance benchmark. The original inventory covered
**88 named Python application functions/methods**, **35 named frontend functions/callbacks**,
inline callbacks by behavior, and eight PowerShell scripts. Those counts describe
the baseline; the new cache/preview functions are listed separately below.
Third-party implementation internals and test fixtures are outside this inventory.
Their work is included as a separate term where the application calls them.

## How to read the bounds

“Upper bound” is the usual term. `O(n)` says growth is at most linear in the
chosen input size, up to constants, for sufficiently large inputs. “Worst case”
means choosing the most expensive input of a given size. Big O and worst case
are different concepts; this report gives worst-case upper bounds under the
explicit computational model below. A loose bound is not necessarily the tightest
bound: linear work is also O(n²), but O(n) is more informative.

- RAM means peak additional working memory, including newly materialized results,
  not the input objects that already exist. Disk output is reported separately.
- Counts, IDs, ordinary paths, scalar arithmetic, and fixed-size record keys use
  the usual unit-cost model. For variable path/URL/string length `u`, constructing
  or parsing it adds O(u) time and potentially O(u) space.
- Hash maps/sets use expected O(1) lookup and amortized O(1) insertion. This is
  the conventional engineering model, **not** a collision-proof worst-case
  guarantee. Pathological Python dict/set collisions can make one lookup O(n)
  and building a map O(n²). JavaScript Map performance also depends on the engine.
  Array scans and the quadratic planner finding do not rely on this assumption.
- SQLite formulas describe logical row/index operations plus explicit JSON work.
  Fixed page caches, transaction locking, journal/WAL checkpoint/recovery, filesystem
  behavior, and byte-level rewriting of large rows can add costs. An UPDATE with
  O(log N) index work does not promise O(log N) total disk I/O for a huge row.
  Temporary sorts may use RAM or spill to disk.
- React bounds cover code execution and element construction, plus the active
  child component where stated. Browser layout, painting, media decoding and
  framework scheduling are separate; a state setter can cause a later render.
- Network waiting, model inference, codecs, dependency loading, and subprocesses
  do not become O(1) merely because there is one function call. Opaque costs are
  named below. Timeouts are operational controls, not asymptotic proofs or a
  guaranteed total completion time for a multi-step job.

| Symbol | Meaning |
| --- | --- |
| `P`, `N_A`, `N_J`, `R` | Total project, asset, job, and runtime-table row counts |
| `A`, `J` | Assets and jobs belonging to the selected project |
| `C`, `K` | Sequence clips and caption cues |
| `S` | Bytes/characters of a serialized object or response relevant to that row |
| `S_P`, `S_A`, `S_J` | Total serialized content of returned project, asset, and job lists |
| `H` | Serialized payload/result size of one job; snapshots can be large |
| `L`, `N` | Total text characters and alignment/word entries; for one-character alignment N ≈ L |
| `B`, `B_out` | Source or transferred file bytes and generated output bytes |
| `Q`, `F` | Pixels in an image/frame and processed video-frame count |
| `U`, `W` | Decoded audio samples and resident speech-model size |
| `D`, `m` | Filesystem entries searched and matching tool paths collected |
| `p`, `q` | Cancellation checks and progress callbacks during one operation |
| `V`, `X` | Render intermediates' total bytes and log bytes |
| `T_net`, `T_ff`, `T_probe`, `T_model` | Actual external network, FFmpeg, ffprobe, and inference work/wait |
| `M_ff`, `M_probe`, `M_model` | Corresponding external-process/library peak working memory |

Use `log(n+1)` in the formulas when a collection might be empty. Several tables
omit the `+1` for readability. Text/JSON size is explicit because ten jobs with
large snapshots cost more than ten small status records.

## Results that matter most

| Operation | Current bound | Why it matters |
| --- | --- | --- |
| Plan a sequence | Independent: O(C); legacy Fit: O(C²) time; both O(C) RAM | New projects sum independent frame counts. Limit is 200 scenes. |
| Render the media panel | Expected O(A + C) time, O(A + C) storage | Asset-ID Map replaces per-clip library scans; memoized until the assets array changes. |
| Rearrange one clip node | O(C) time, O(C) extra references | Finds the occurrence by ID, copies the array, then removes/inserts references. No media copying. |
| Load project history | O(N_J + J log J + S_J) time, O(J + S_J) materialized/sort storage | There is no general project/history index or pagination. |
| Poll the editor | Fetches all projects and selected project's complete history | Each job contains a saved project/assets snapshot; response size grows with history. |
| Hash a file | O(B) time, O(1) RAM | Uses a fixed buffer, not a whole-file read. |
| Generate ElevenLabs audio | O(B + L²) conservative local bound, plus provider time; O(B + L) RAM | Full base64 response and decoded audio are retained; alignment whitespace can trigger repeated string scans. |
| Transcribe locally | O(U) sample storage, plus model/captions | The entire float32 waveform is loaded into RAM. |
| Upload to YouTube | Normally O(B) local byte work; fixed 8 MiB chunks | No whole-video RAM load, but every invocation hashes the entire video first. |
| Render a film | Encode affected layers; read/hash reused files; assemble all output bytes | Cached scenes, joined video, and final output can coexist on disk. See the update below. |

For fixed codec settings, frame size and stream count, video processing commonly
scales roughly with the number of decoded/encoded frames. `F × Q` is a useful
pixel-work estimate, **not** a proven upper bound for every codec, seek, subtitle
renderer or input supported by FFmpeg. Report the delegated `T_ff`/`M_ff` costs
instead of presenting that approximation as a guarantee.

## Backend: configuration

Source: [config.py](../backend/app/config.py).

| Function | Time upper bound | Extra RAM / notes |
| --- | --- | --- |
| `Settings.database` | O(1) | O(1) under the bounded-path model |
| `Settings.prepare` | O(1) directory operations | O(1); creates four fixed subdirectories and missing ancestors |
| `settings_from_env` | dotenv parsing/interpolation cost + O(1) | Environment-loader memory; small fixed configuration in this app. Does not depend on media duration or history. |
| `binary` | O(D + m log m) | O(D + m) conservative traversal/sort storage; explicit configured path fast path is O(1). Search is repeated, not cached. |
| `storage_path` | O(u) path processing, for path length u | O(u); includes filesystem resolution/checks |

## Backend: database

Source: [database.py](../backend/app/database.py). `s` denotes one row's serialized
fields; `S` denotes supplied JSON data. Read/return operations include decoding.
`assets_project` is not covering for `SELECT *`, so the conservative asset-list
bound includes an indexed row lookup for each matching asset.

| Method | Time upper bound in the stated SQL model | Extra RAM / notes |
| --- | --- | --- |
| `Database.__init__` | O(1) for a new empty database or current-schema check; v1→v2 migration O(P log(P+1) + S_P) | Migration materializes all project settings: O(P + S_P) RAM; otherwise O(1) application state. Existing-file recovery/WAL and transaction waiting are additional. |
| `Database.connect` | O(1) wrapper + enclosed transaction | O(1) wrapper; SQLite connection/cache/commit work additional |
| `Database.decode` | O(s) | O(s); parses up to four JSON columns |
| `Database.project` | O(log P + s) | O(s) |
| `Database.projects` | O(P log P + S_P) | O(P + S_P); scan, sort and return every project |
| `Database.create_project` | O(log P + S) | O(S); default settings and returned project |
| `Database.update_project` | Expected O(log P + S) | O(S); settings validation (including unique clip IDs), serialization, and reading the updated project |
| `Database.assets` | O((A + 1) log N_A + A log A + S_A) | O(A + S_A); index selects project, separate sort orders creation time |
| `Database.asset` | O(log N_A + s) | O(s) |
| `Database.add_asset` | O((A + 1) log N_A + log P + S) | O(S) application data; SUM visits all selected project's assets before insert |
| `Database.update_asset_metadata` | O(log N_A + S) | O(S); serializes metadata |
| `Database.job` | O(log N_J + H) | O(H); decodes full payload/result |
| `Database.jobs` | O(N_J + J log J + S_J) | O(J + S_J); scans whole jobs table, sorts selected project |
| `Database.job_by_request` | O(log N_J + H) | O(H); unique request-ID index |
| `Database.enqueue` | O(log N_J + log P + H) | O(H); validates duplicate payload or serializes immutable snapshot; indexes enforce uniqueness |
| `Database.claim` | O(log N_J + H) | O(H); queue index avoids scanning all queued jobs |
| `Database.progress` | O(log N_J + length of phase) index/parameter work | O(length of phase) application parameters; full SQLite row-write cost additional |
| `Database.finish` | O(log N_J + S + length of error) | O(S + length of error); serializes result and updates indexes |
| `Database.cancel` | O(log N_J + H) | O(H); returns a decoded job after update |
| `Database.recover_interrupted` | O((r + 1) log N_J), r = interrupted rows | Up to O(r) engine working IDs; fixed wrapper; row-update/journal bytes additional |
| `Database.runtime_set` | O(log R + S) | O(S) |
| `Database.runtime_get` | O(log R + S) | O(S) |
| `Database.runtime_pop` | O(log R + S) | O(S); read and delete in one transaction |
| `Database.checkpoint` | O(log N_J + S) | O(S); stores a serialized result |

The following `EXPLAIN QUERY PLAN` results were obtained using the current schema
in a disposable in-memory SQLite database. No user database was changed. These
are schema-level evidence, not a timing benchmark or a promise that every future
planner/statistics combination chooses exactly the same plan:

```text
projects: SCAN projects; USE TEMP B-TREE FOR ORDER BY
assets:   SEARCH assets USING INDEX assets_project (project_id=?);
          USE TEMP B-TREE FOR ORDER BY
jobs:     SCAN jobs; USE TEMP B-TREE FOR ORDER BY
claim:    SEARCH jobs USING INDEX jobs_queue (status=?)
```

The partial unique active-job index only covers queued/running jobs; it cannot
serve the complete history query. SQLite documents indexed searches, scans and
temporary sorting in its [query planner guide](https://www.sqlite.org/queryplanner.html)
and [EXPLAIN reference](https://www.sqlite.org/eqp.html).

## Backend: media and rendering

Sources: [media.py](../backend/app/media.py), [render.py](../backend/app/render.py).
Every tool invocation also pays the `binary` lookup cost unless an explicit
executable path is configured. For image decode/encode, `T_image` and `M_image`
denote Pillow/codec work; O(B + Q) is a useful conservative fixed-format working
data estimate, not a bound on arbitrary third-party codec implementation details.

| Function | Time upper bound / delegated work | Extra RAM; disk |
| --- | --- | --- |
| `sha256` | O(B) | O(1); installed Python uses a reusable 256 KiB buffer |
| `probe` | `binary` + T_probe + O(S), S = ffprobe JSON/stderr | O(S) wrapper + M_probe; captured metadata is not necessarily constant-size |
| `stream_duration` | O(1) for bounded numeric metadata | O(1) |
| `inspect_media` | Image verification or `probe` + O(number of streams + S) | Image parser memory or O(S); no whole-video Python read. Pixel/format checks are fixed scalar checks after metadata is available. |
| `normalized_image` | T_image | M_image, including decoded/converted pixels O(Q); normalized PNG on disk |
| `run_ffmpeg` | `binary` + T_ff + O(p) wrapper iterations + p × cancellation callback | O(1) normal wrapper + M_ff; log O(X) disk. **Failure reads the entire log before slicing its last 1,200 characters: O(X) extra time and RAM.** |
| `input_options` | O(u) for a path of length u | O(u); fixed number of arguments |
| `plan_clips` | O(C²) | O(C) |
| `write_subtitles` | O(K log K + L) | O(K + L); output subtitle text also O(K + L) disk under bounded numeric fields |
| `write_subtitles.timestamp` | O(1) for bounded timestamps | O(1) |
| `render_video` | O(S + A + C² + K log K + L) own orchestration + all image/probe/FFmpeg work + callback costs | O(S + A + C + K + L) Python data, plus maximum delegated process/image memory and failure log; disk O(V + B_out + X + K + L) |

`render_video` calls the media tools sequentially. It does not retain all decoded
video frames in Python memory. It does retain intermediate MP4s on disk until a
successful final export, then removes those generated media intermediates.

Why `plan_clips` is quadratic: initial allocation and final construction are O(C).
The correction loop calls `sum(frame_counts)` and `max(...)`, both O(C), each
iteration. Applying a minimum of one frame can create O(C) excess frames; the
loop removes one at a time. Thus O(C) × O(C) = O(C²), not O(number of output frames
× C). A direct current-code example with 40 photos, one capacity of 600 seconds,
39 capacities of 0.25 seconds, and a two-second target allocates 98 frames first
and performs 38 corrections to reach 60 frames. The returned total was checked.

The subtitle sorting key lambda is O(1); the sorted/list comprehensions' costs
are included in the enclosing function.

## Backend: AI and transcription

Source: [providers.py](../backend/app/providers.py).

| Function | Time upper bound / delegated work | Extra RAM; disk |
| --- | --- | --- |
| `generate_script` | O(L + S) local request/response handling + T_net/provider | O(L + S); a single API call is not an O(1) end-to-end computation |
| `captions_from_alignment` | O(N + L²) conservative worst case; ordinary short groups near O(N + L) | O(N + L) conservative output/working bound |
| `synthesize` | O(script length + B + N + L²) + provider/network work | O(script length + B + N + L); whole JSON/base64 response and decoded MP3 coexist; MP3 O(B) disk |
| `whisper_model` | Cache hit O(1) for bounded arguments; miss = download/load cost | Model O(W) persists in a one-entry cache; downloaded weights also on disk |
| `transcribe` | T_ff + model load/inference + O(U + N + L²) conservative text/sample overhead + callbacks | O(U + N + L + W) + model workspace; temporary raw audio O(U) disk, removed after loading; captions retained |

In `captions_from_alignment`, a long run of whitespace can leave the growing
string unflushed while `strip()` scans it repeatedly. This supplies a quadratic
worst-case example independent of whether Python optimizes a particular `+=`.
Transcription similarly builds text and repeatedly strips it; its text bound is
conservative, with normal short caption groups much cheaper. These are local
text-processing bounds, not estimates of provider/model compute.

`transcribe` uses `numpy.fromfile`, loading the complete mono 16 kHz float32
waveform. That waveform alone costs 16,000 × 4 = **64,000 bytes/second**:
approximately **36.6 MiB for ten minutes**, before model weights, inference
workspace and captions. The decoder's current 1,800-second ceiling permits up to
about **109.9 MiB** of raw samples. The export limit is now also 1800 seconds.

The `max_bytes` check in `synthesize` occurs after receiving/parsing/decoding the
provider response. It does not establish a constant-RAM streaming bound on that
response.

## Backend: worker

Source: [worker.py](../backend/app/worker.py). For the job's actual callbacks:

- `progress` lambda: `Database.progress`, roughly O(log N_J) logical index work
  for bounded phase text.
- `cancelled` lambda: **O(log N_J + H) time and O(H) RAM** because it calls
  `Database.job`, decoding the whole snapshot to inspect one flag.
- Hence `p` cancellation checks add O(p(log N_J + H)) work, not O(p) with a
  cost-free flag. `run_ffmpeg` normally checks every 0.15 seconds while running.

| Function | Time upper bound / composition | Extra RAM |
| --- | --- | --- |
| `worker_lock` | O(1) acquire/release operations + enclosed work | O(1); tiny persistent lock file |
| `maybe_apply` | O(S + log P), S = old/new project settings and script | O(S); JSON round-trip performs a deep copy |
| `execute_job` | Branch-dependent; see below | Branch-dependent, plus resident job snapshot O(H) |
| `process_one` | `claim` + `execute_job` + `finish`; failure may also read the job | O(H) + branch peak working memory; traceback/log text additional on error |
| `main` | Intentionally runs indefinitely; over t seconds sum all processed job costs and idle/heartbeat iterations | Peak active-job memory + retained model + fixed worker state; database/media disk grows with retained results |
| `main.heartbeat` | O(log R) per heartbeat with bounded value; total proportional to heartbeat count | O(1) application state |

`execute_job` branch composition:

| Kind | Work beyond the common job/callback overhead |
| --- | --- |
| render | `render_video` |
| script | `generate_script` + `maybe_apply` |
| narration, cache hit | O(script length) fingerprint + `Database.assets` + O(A) search + `maybe_apply` |
| narration, cache miss | Cache search above + `synthesize` + `inspect_media` + O(B) hashing + `add_asset` + `maybe_apply` |
| transcription | O(A) source search + `transcribe` + metadata serialization/update + `maybe_apply` |
| publish | `publish` |

`next(generator)` can stop early, but its worst case scans all candidate assets.
In the narration branch the preceding `Database.assets` already materializes
the complete asset list even if the first asset is the cache hit.

## Backend: YouTube

Source: [youtube.py](../backend/app/youtube.py). OAuth JSON documents, URLs,
metadata and provider responses are represented by `S` in the relevant rows.

| Function | Time upper bound / delegated work | Extra RAM; disk |
| --- | --- | --- |
| `atomic_json` | O(S) serialization/write | O(S) conservative encoding bound; O(S) temporary and final file space |
| `client_file` | O(u) path processing | O(u) |
| `token_file` | O(u) path construction | O(u) |
| `connection_status` | O(S) token-file read/parse | O(S) |
| `make_flow` | O(S) client JSON parse/validation + OAuth-library setup | O(S) |
| `begin_authorization` | `make_flow` + O(log R + S) state storage and URL creation | O(S) |
| `complete_authorization` | O(log R + S) + token exchange/channel query + `atomic_json` | O(S); stores token/channel file |
| `authorized_token` | O(S) read/parse; refresh adds network + O(S) rewrite | O(S) |
| `validate_upload_url` | O(u), u = URL length | O(u) |
| `upload_resumable` | O(B + S + r b) local byte work + r request costs + callbacks; b = 8 MiB, r = actual chunk requests | O(b + S); receipt O(S) disk; existing source file is not copied wholesale into RAM |
| `upload_resumable.accept` | O(S) response parsing/receipt write | O(S); range-only normal response small |
| `publish` | `authorized_token` + `upload_resumable` + checkpoint + optional O(A) asset search and thumbnail decode/resize/upload | Upload peak or M_image + thumbnail bytes, plus O(H + S) job data; temporary thumbnail deleted |

For normal full-chunk acknowledgements, `r = ceil(remaining bytes / b)`, so upload
byte work is O(B + S) and peak buffer size is independent of video length. The
full-file fingerprint is recomputed even for an already-completed receipt.

A strict protocol-progress caveat: the code accepts a partial positive advance;
it only rejects zero/backward progress. If every response advances one byte,
there can be O(B) requests and O(Bb) resent byte work. With fixed b this is still
O(B) in B, but the constants and request count are radically worse than one
request per chunk. Infinite stalls are not accepted as successful progress;
transport failure, cancellation, or no-progress raises an error. No finite
network latency bound follows from the code's Big O analysis.

## Backend: API endpoints and validation

Source: [main.py](../backend/app/main.py). Functions below are nested inside
`create_app`. Referenced database/media/provider function costs are defined above;
this notation includes delegated work instead of incorrectly labeling a thin
endpoint O(1). HTTP JSON serialization adds O(response bytes) time and memory.

| Function | Time upper bound / composition | Extra RAM / output |
| --- | --- | --- |
| `create_app` | Configuration + fixed route/middleware registration | Fixed application structure plus configuration |
| `lifespan` | `Settings.prepare` + `Database.__init__` | Corresponding initialization space |
| `local_write_guard` | O(header bytes examined) + `call_next` | Small own state + downstream request memory; does not read file content itself |
| `conflict_handler`, `validation_handler` | O(error text length) | O(error text length) JSON response |
| `database` | O(1) | O(1); returns a reference |
| `get_project` | `Database.project` | Returned project size |
| `get_job` | `Database.job` | O(H) |
| `health` | O(1) | O(1) |
| `status` | `runtime_get` + two `binary` searches + `connection_status` | Corresponding metadata/search space |
| `list_projects` | `Database.projects` + response serialization | O(P + S_P) |
| `create_project` | `Database.create_project` | Returned project size |
| `project_detail` | `project` + `assets` + `jobs` + JSON serialization | O(S + A + S_A + J + S_J) |
| `save_project` | Project lookup + `assets` + O(A + C + S) validation/copy + `update_project` | O(A + S_A + C + S); referenced-asset set lookups use the stated hash assumption |
| `upload_asset` | Project lookup + O(B) copy/hash + `inspect_media` + `add_asset` | Copy loop uses a fixed 1 MiB chunk; inspection, parsed metadata and framework multipart buffers additional; source O(B) disk |
| `asset_content` | `Database.asset` + O(1) response setup; file transfer O(B_served) | Metadata + streaming buffers; source already on disk |
| `submit_job` | Request lookup + project/asset reads + O(A + H) snapshot work + `enqueue`; publishing also calls `jobs` and scans it | O(A + S_A + H), plus O(J + S_J) on publishing path |
| `job_detail` | `get_job` + response serialization | O(H) |
| `cancel_job` | `get_job` + `Database.cancel` | O(H) |
| `exported_video` | `get_job` + file-response setup + O(B_served) transfer | O(H) + streaming buffers |
| `youtube_connect` | `begin_authorization` | Its corresponding bounds |
| `youtube_callback` | `complete_authorization` + small redirect | Its corresponding bounds |
| `youtube_disconnect` | O(1) bounded-path unlink and response | O(1); does not contact Google |

Installed Starlette uses 64 KiB for the ordinary `FileResponse` streaming path;
an ASGI server can provide another file-send path. Multipart files spool after
1 MiB per part in the installed parser. This is **not** a proof that a whole
arbitrary multipart request or media inspection always uses O(1) RAM: there can
be multiple parts, metadata, framework buffers and image decoding. The fixed
buffer claim applies to our per-file copy loop and ordinary streaming path.

Source: [schemas.py](../backend/app/schemas.py).

| Function/model operation | Time | Extra RAM |
| --- | --- | --- |
| `Caption.ordered` | O(1) | O(1); compares two numbers |
| `EditSettings.unique_clip_ids` | Expected O(C) using the stated hash model | O(C) ID set; rejects repeated occurrence IDs, not repeated asset IDs |
| Pydantic validation/dump of `Clip`, `Caption`, `PublishingSettings`, `ProjectCreate`, `JobRequest`, `GeneratedScript` | O(S) conventional input traversal/text-validation bound for these schemas | O(S) materialized validated/dumped data |
| Validation/dump of `EditSettings`, `ProjectUpdate` | O(C + K + S) | O(C + K + S); lists and strings are traversed, not constant-size merely because a method call is short |
| `StrictModel` | No custom function | Configuration inherited by the models above |

## Frontend: API helpers and pages

| File/function | Time | Extra RAM / notes |
| --- | --- | --- |
| `api.ts`: `api` | O(request/response/header/error-detail bytes) local work + backend/network | O(response/header/error-detail bytes); FormData file transfer is browser-managed, not explicitly loaded into a JS byte array |
| `assetUrl`, `videoUrl` | O(ID length), O(1) for bounded IDs | Same-sized output string |
| `formatTime` | O(1) for bounded finite numbers | O(1) formatted text |
| `activeJob` | O(1) | O(1) |
| `layout.tsx`: `RootLayout` | O(1) own element wrapper | O(1); children rendering additional |
| `page.tsx`: `Home` | O(1) own wrapper + `Workspace` | Child cost additional |
| `setup/page.tsx`: `SetupPage` | O(1) fixed JSX + `ConnectionCheck` | O(1) own elements |
| `connection-check.tsx`: `ConnectionCheck` | O(1) per own render | O(1) |
| `checkConnection` | O(S) response parse + network/backend; expected health payload fixed | O(S) |

The error-formatting `map`, `slice`, `join` and JSON-fallback callback in `api`
are included above; mapping each validation error costs its location/message
length, not just the number of errors.

## Frontend: workspace

Source: [workspace.tsx](../frontend/src/components/workspace.tsx). Let `Refresh`
mean the three endpoint costs plus response parsing, local bookkeeping and
downstream renders described in the `refresh` row. Setter costs below describe
the synchronous handler; scheduled rerenders are separate.

| Function/callback | Time | Extra RAM / notes |
| --- | --- | --- |
| `normalize` | O(1) | O(1); shallow fixed-field copies, no traversal of clip/caption arrays |
| `Workspace` | O(P + J + displayed text) own render + active editor component | O(P) own elements + child elements; persistent fetched data O(S_P + S_A + S_J + S) |
| `acceptDraft` | O(1) | O(1) shallow copies/references; schedules state updates |
| `refresh` | `list_projects` + `status` + optional `project_detail`; O(S_P + S_A + S_J + S + J) local parse/map/scan | O(S_P + S_A + S_J + S + J); old/new responses can coexist temporarily |
| `poll` | One `refresh` per iteration + O(error length) | Per-refresh peak; repeats 2.5 seconds after previous completion, not a finite overall function |
| `beforeUnload` | O(1) excluding human interaction | O(1) |
| `update`, `updateSettings` | O(1) synchronous fixed-field shallow copies | O(1); rerenders additional |
| `action` | O(1) wrapper + supplied `work` + error-message handling | Supplied work's space; wrapper fixed |
| `selectProject` | `refresh` + O(1) own changes | Refresh space; waiting for user confirmation is not algorithmic CPU work |
| `createProject` | O(name length) + create endpoint + `refresh` | Response/refresh space |
| `save` | Clean draft O(1); dirty draft O(S) serialization + save endpoint/response | O(S) |
| `run` | `save` + command serialization + submit endpoint + `refresh` | Returned job O(H) and refresh space |
| `upload` | Sum of f upload requests + O(f + error-text bytes) + one `refresh` | O(f + accumulated error text) JS bookkeeping + refresh and browser transport buffers; files sent sequentially |
| `cancel` | Cancel endpoint + `refresh` | O(H) response + refresh space |
| `applyResult` | O(A) for generated-narration asset search; other branches O(1) reference assignment | O(1) new handler objects; existing caption arrays are referenced, not deep-copied |

Anonymous workspace callbacks: project/notification/form setters and beforeunload
cleanup are O(1) under bounded text. Sidebar `map` is O(P); job-state `find`/`map`/
`some` are O(J). Poll timer setup/cleanup is O(1). Save click is `save + refresh`;
connect is `save + youtube_connect + navigation`; disconnect is
`youtube_disconnect + refresh`. The supplied `action` closures carry the same
costs as their named operation. Confirm/reload assigns a shallow normalized draft.

## Frontend: editor components and inline events

| File/function or event | Time | Extra RAM / notes |
| --- | --- | --- |
| `MediaEditor` | Expected O(A + C) per render | O(A + C) elements and cached asset-ID Map; rebuilding the Map costs O(A) when the assets reference changes |
| `MediaEditor.add` | O(C) | O(C); spreads the whole clips array |
| `MediaEditor.change` | O(C) | O(C); maps the clips array |
| `MediaEditor.move` | O(C) | O(C); delegates to `moveClip` and announces the new position |
| `sequence.ts`: `moveClip` | O(C) | O(C) for a real move: ID scan, shallow array copy, removal/insertion shifts. Invalid/same-position moves retain the original array with O(1) extra space. |
| `MediaEditor.finishDrag` | O(1) own work | O(1); clears drag reference/highlights, schedules rendering |
| Media drag start/over/leave/end callbacks | O(1) own work under fixed DOM depth | O(1); browser drag-image work and scheduled render costs are separate |
| Media drop/keyboard/position-entry callbacks | O(C) when invoking `move`; otherwise O(1) | Move space above; fixed input parsing uses bounded UI values |
| Media remove-clip callback | O(C) | O(C); filter creates another array |
| Media file-input callback | O(f) + delegated `upload`, f = selected files | O(f) File references from `Array.from` |
| Media narration/format/fit/duration callbacks | O(1) own work | O(1) shallow objects, then workspace/component rerender |
| `StoryEditor` | O(A + K + L) own render | O(A + K + L) conservative elements/word-count splitting; L includes script/displayed text |
| Story narration-select callback | O(A) search | O(1) new object; reuses selected asset's captions |
| Story add/edit/remove-caption callbacks | O(K) | O(K); array spread/map/filter. Changed text creation may add its length. |
| Story script/topic/voice/language/volume/subtitle callbacks | O(1) reference/scalar update, plus text handling if copied by the control | Rerender cost additional; generation/transcription buttons delegate to `run` |
| `ExportEditor` | O(A + J + displayed result/error text) | O(A + J) elements/filter results, plus generated strings; separate list scans add, they do not multiply |
| `changePublishing` | O(1) fixed-field shallow copy | O(1); description string shared, not copied by object spread |
| Export selection/confirmation/toggle/input callbacks | O(1) own work | O(1), plus delegated state update/rerender |
| Export render/upload/retry/cancel/connect/disconnect/apply-result callbacks | Corresponding `run`, `cancel`, connection, or `applyResult` cost | Corresponding delegated operation; building a fixed-field command is O(1) |

`StoryEditor` renders K callbacks containing `captions.map(...)`, but creating a
callback does not execute its body. Therefore rendering is not O(K²) solely for
that reason. One edit is O(K), and K separate edits can total O(K²). Similarly,
the several sequential filters/scans in `ExportEditor` remain O(A + J), not O(J²).

The sequence is an ordered dynamic array, with one stable ID per occurrence of a
source. It can grow or shrink within the 200-scene limit. An asset-ID Map
serves lookup, while the array serves playback order. A Set does not provide the
indexed move/insert operations needed here (JavaScript Sets do retain insertion
order). Distinct nodes can reference the same asset without sharing trim values.

The move helper is deliberately O(C), not O(1). A doubly linked list can relink
known nodes in O(1), but finding a position, rendering, and serializing all clips
still require traversal; immutable state updates also require care. With at most
200 nodes, the array is simple to inspect, persist as JSON, and pass to the renderer.
It copies references, not video bytes. Stable IDs also keep component identity
attached to the occurrence as its index changes. See React's
[list-key guidance](https://react.dev/learn/rendering-lists) and
[array-state guidance](https://react.dev/learn/updating-arrays-in-state).

## PowerShell scripts

These scripts have top-level commands rather than named functions. `D` is the
tool-directory traversal size, `Z` compressed archive bytes, `Y` expanded bytes.

| Script | Time | Memory/disk |
| --- | --- | --- |
| `Check-Setup.ps1` | O(D) searches + fixed version subprocesses/dependency loading | Traversal/subprocess output memory; no media-size-dependent work |
| `Install-FFmpeg.ps1` | Existing install O(D); fresh install download/hash/extraction + O(D) | Tool/network/extractor working memory; O(Z + Y) local disk; no claim of constant extractor memory |
| `Create-SampleClips.ps1` | O(D) tool search + four fixed FFmpeg fixture generations if absent | Encoder workspace; generated fixture files on disk; existing fixtures skipped |
| `Create-DemoNarration.ps1` | Installed-voice enumeration + speech synthesis of fixed text | Speech-engine workspace; generated WAV on disk; existing file skipped |
| `Start-Backend.ps1` | O(1) own launcher operations + long-running server | Server and development reload watcher costs dominate |
| `Start-Worker.ps1` | O(1) own launcher operations + `worker.main` | Worker/model/active-job costs above |
| `Start-Frontend.ps1` | O(1) own launcher operations + Next dev server/build/watch | Framework build/server costs; no finite total runtime while serving |
| `Test-Backend.ps1` | O(1) own directory setup + test collection and sum of test workloads | Pytest/fixture peaks; generated test media retained in disposable test-run directories |

## Current limits and growth priorities

The code currently caps scenes at 200, editable captions at 2,000 (300 characters
each), script text at 12,000 characters, imports at 200 MiB/file and 2 GiB of source
media/project, and exports at 1800 seconds/30 fps/1080p. These are practical limits;
they do not make all algorithms meaningfully O(1). Projects, completed jobs,
exports and logs can continue accumulating. Provider-generated timing arrays and
responses also do not inherit every editor-field limit before they are parsed.

For a future performance change, measure first, then consider:

1. Paginate history/projects and return lightweight polling summaries. The current
   snapshots deliberately preserve reproducibility but need not be resent every poll.
2. Add an index on `jobs(project_id, created_at)` and consider
   `assets(project_id, created_at)` / `projects(updated_at)`. Indexes remove scans
   or sorts but do not remove the O(returned bytes) cost of an unbounded response.
3. Implemented 2026-11-27: read only `cancel_requested` in worker polling instead
   of decoding full payloads. HTTP history polling still needs separate work.
4. Independent planning now avoids repeated frame corrections. Profile the legacy
   Fit planner before optimizing its O(C²) allocation path.
5. Tail failure logs without reading the entire file; bound provider-response
   buffering if large or malformed upstream data becomes an observed problem.

The subsequent sequence feature implemented the asset-ID Map optimization and
stable node IDs. For a junior interview, start by explaining `sha256`, `plan_clips`,
`moveClip`, `MediaEditor`, and `Database.jobs`: they demonstrate streaming memory,
repeated scans, immutable updates, indexed lookup, and the difference between
application code and a database execution plan.

## Incremental rendering and preview update — 2026-11-26

These bounds replace the old `render_video` orchestration description above.
Let E be the number of cache artifacts, B_s unique source bytes read, B_c cached
artifact bytes validated, B_o output bytes, and S_d serialized cache dependencies.
Hash-map qualifications from the introduction still apply. No complexity claim
here implies a full 200-scene performance benchmark.

| New/changed function | Time | Additional space |
| --- | --- | --- |
| `plan_scenes` | O(C) | O(C) scene metadata |
| `scene_captions` | O(K) per scene | O(K) cue dictionaries; text is referenced |
| `cache_key` | Conservative O(S_d log(S_d + 1)), including sorted JSON keys | O(S_d) serialization |
| `RenderCache.__init__` | Tool lookup + encoder-version process | Fixed profile/stats plus process output |
| `RenderCache.source_hash` | First unique file O(B); repeated path expected O(1) | Fixed hash buffer + O(A) stored digests across an export |
| `RenderCache.check_cancelled` | Delegated callback cost | Callback-dependent; current worker callback reads job state |
| `RenderCache.artifact` | Dependency serialization + O(artifact bytes) checksum + probe; miss additionally build/validate/hash/write | O(S_d) + metadata/probe/builder workspace; artifact bytes on disk |
| `RenderCache.validate` | Media probe + fixed stream checks | Probe output/process workspace |
| `RenderCache.trim` | O(E log E) sorting plus filesystem operations | O(E) path/size metadata |
| `build_visual`, `build_captions`, `build_audio` closures | Delegated image normalization and FFmpeg encoding of affected layers | Image/codec workspace; encoded artifact on disk |
| `render_video` | Planning + O(CK) cue selection + per-scene cue sorting/text formatting + dependency keys + O(B_s + B_c + B_o) file work + miss encoding/probes + O(E log E) trim | Scene/cue/key metadata + sequential codec workspace; cache/intermediates/final files on disk |
| `Database.project`, `Database.update_project` | JSON validation/defaults/serialization; revision comparison expected O(C) in addition to existing SQL/JSON work | O(S + C) |
| `buildTimeline` and its `empty` helper | Expected O(A + C) independent; O(A + C²) Fit; empty result O(1) | O(A + C) |
| `sceneAtFrame` | O(log C) binary search | O(1) |
| `ScenePreview` and playback `tick` | Replan on changed settings/assets; each frame O(log C + K + active caption text), plus browser media/layout work | O(A + C) memoized metadata; active caption text and decoder buffers |
| Preview `sync` | Fixed media-property operations plus browser seeking/playback | Browser decoder buffers; not all frames in JS RAM |
| Expanded source/motion controls | O(A) options for at most one expanded row | O(A); whole media panel remains expected O(A + C) |

Caption burn-in can encode affected scene derivatives even when base visuals are
reused. Reordering without changed timings/content reuses base visuals; globally
timed captions can still move to different scenes. Hash/probe validation means a
warm cache is not a zero-I/O operation. Joining and writing the complete final MP4
still costs at least O(B_o) byte work regardless of how few scenes changed.

The 8 GiB cache limit is soft, excludes active dependencies, and is enforced after
successful export. Peak rendering space, exports, receipts, and logs are additional.
It is not a hard bound on all application disk usage.

`Create-SceneDemo.py` is a fixed four-slide demonstration helper. `font` tries a
fixed set of fonts; `make_slides` draws O(CQ) pixels and writes PNGs; `main` imports
O(B_s) bytes and optionally waits for three render jobs. Nested `request` costs
request/response bytes plus network time; `render` polls until completion or its
deadline. PNG buffers, upload-library buffers, JSON records and actual render
workspace are separate costs. This script's fixed fixture size is not evidence
that the application scales in constant time.

## Export optimization update — 2026-11-27

The renderer now runs at most P=2 scene tasks concurrently (configurable to one).
This changes scheduling and constants, not the total asymptotic encoding work.
Decoded/codec memory is bounded by P active scenes rather than all C scenes.
Still-image decoding/scaling happens once before an in-memory frame loop; zoom,
compression and burned captions still process each affected frame. Separate base
and caption caches are intentionally preserved.

`RenderCache.artifact` still reads O(B_c) bytes for checksums, but matching receipts
now reuse their saved validation contracts without launching ffprobe. Misses and
legacy receipts are probed. Per-key locks ensure simultaneous identical requests
build once. `write_receipt` uses an atomic temporary file and O(receipt bytes)
memory/time. Locks, futures and indexed outputs require O(C) metadata.

`export_receipt` hashes the ordered scene/audio keys in O(C) fixed-size key work.
`find_export` verifies the final output checksum in O(B_o) time and constant hash
buffer space. A hit returns the same immutable file; it does not copy/remux it.
`remember_export` checksums the new final file and writes a small receipt. A changed
film uses one concat/mux operation, eliminating the full `visual.mp4` intermediate.
Neither the changed nor unchanged export is O(1): hashes still read source,
artifact and output bytes. Cache trimming remains O(E log E), and caption selection
remains O(CK). The original per-function tables above are historical where these
descriptions replace them.

`Database.cancellation_requested` selects one flag by primary key: O(log J) in
the SQLite B-tree model, O(1) result space; it no longer parses the job snapshot.
The repeatable real-worker benchmark is `scripts/Benchmark-Rendering.py`. Its input
generation, output verification and full decoding are outside its recorded export
timings. Its bounded synthetic content is not a general photograph-speed guarantee.

## Narrated-story photo selection follow-up

`ImageSelector` indexes existing Commons assets once, caches at most 16 matches per
distinct query for one job, and counts photo uses. For `A` assets, `C` selections,
`Q` queries and `K <= 16` matches, its metadata work is expected
`O(A + C K log K)` and auxiliary memory `O(A + Q K)`. Network, media validation,
hashing and database operations are additional. See [PHOTO_SELECTION.md](PHOTO_SELECTION.md)
for the bounds, failure behavior and the 200-selection regression; this does not
replace the measured full-video export benchmark.
