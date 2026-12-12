# Full editor requirements and verification map

The goal supplied on 2026-11-22 expands the earlier small milestone to the full
AI Video Editor. `MVP_SCOPE.md` describes the earlier incremental milestone;
this document is the authoritative delivery scope for ongoing implementation.

On 2026-11-26 the immediate milestone became a **3–4 imported-slide demo** of
incremental rendering and live draft preview. Large inputs remain a design target:
200 scenes / 30 minutes are accepted by the model and tested by the planners.
See [INCREMENTAL_RENDERING.md](INCREMENTAL_RENDERING.md) for acceptance evidence
and [BENCHMARK_200_SCENES.md](BENCHMARK_200_SCENES.md) for the subsequent isolated
200-slide / 30-minute synthetic export measurements on 2026-11-27.

On 2026-12-02 the next milestone became a desktop **essay-to-film Copernicus demo**:
speech-led scene lengths, automatically selected Commons photographs with manual
replacement, ambient music, two subtitle styles, and prompt-based editing.
See [NARRATED_STORIES.md](NARRATED_STORIES.md) for implementation, measured evidence,
usage, and the explicit limits of the local command parser and provider checks.

| ID | Required capability | Evidence required before completion |
| --- | --- | --- |
| R01 | Reproducible local setup and Git repository | Fresh-install instructions, dependency records, working start commands, repository commit |
| R02 | Persistent project management and SQLite storage | Create/read/edit integration checks and restart persistence |
| R03 | Video, image, and audio import | Real files validated, unsupported and oversized inputs rejected, browser import flow |
| R04 | AI script generation with OpenAI | Provider contract tests, editable result, real configured-provider check |
| R05 | ElevenLabs voice-over | Stored playable audio and valid timing data, provider failure handling, real configured-provider check |
| R06 | Automatic trimming and joining | Real FFmpeg renders using mixed input dimensions and multiple clips/images |
| R07 | Synchronization with narration | Output duration covers narration; insufficient footage explained; valid audio stream |
| R08 | Automatic captions with faster-whisper | Actual local transcription, timestamp validation, subtitle rendering |
| R09 | Background music and volume | Imported music mixed at selected level; narration audible; valid export |
| R10 | Preview and MP4 export in 16:9 and 9:16 | Browser playback/download and ffprobe dimensions/codecs/duration for both |
| R11 | YouTube OAuth 2.0 | State/PKCE handling, local token storage, real account connection |
| R12 | Automatic YouTube upload | Approved export uploaded by background job with selected privacy and resumable progress |
| R13 | Title, description, and thumbnail | Metadata persisted and sent correctly; upload thumbnail handling |
| R14 | Processing status and recovery | Persistent jobs, separate worker, cancellation, failures, restart recovery, duplicate prevention |
| R15 | Tests and documentation | Useful unit/integration/render checks, browser flow, user guide, learning notes, known limitations |
| R16 | Launch finished local app | Verified clean start of frontend, API, and worker with a complete user workflow |
| R17 | Incremental visual, caption, and audio rendering | Four-slide real export; unchanged reuse; one-scene invalidation; compatible stream-copy assembly; corrupt/partial cache handling |
| R18 | Immediate scene preview and scale preparation | Draft preview without a render job; independent durations; 200-scene / 30-minute planning and a separate real-worker export benchmark |
| R19 | Essay-to-film workflow | Real Polish speech sets scene durations; speech and captions follow scene reorder/split |
| R20 | Automatic photo matching and manual overrides | Commons downloads with source/license metadata; manual selections survive rebuilding |
| R21 | Ambient music and two subtitle styles | Original ambient asset with volume control; classic and cinematic MP4 exports |
| R22 | Prompt-based editing | Bounded Polish/English local commands, ownership/parameter validation, version-protected job application |

## Fixed technology choices

Next.js + React + Tailwind CSS, Python + FastAPI, SQLite, local media storage,
FFmpeg, OpenAI API, ElevenLabs API, faster-whisper, and YouTube Data API v3.
No Docker or n8n. The initial deployment is one user on one local machine.

## Reliability rules

- HTTP requests enqueue expensive work instead of waiting for a render.
- Input files have generated storage names and bounded size/duration/dimensions.
- Local file paths cannot escape storage; media tools do not fetch network URLs.
- Jobs retain input snapshots. Later edits cannot silently change a queued job.
- One worker owns an OS lock; startup recovers interrupted work explicitly.
- Failures produce actionable messages and never report a nonexistent output.
- Retry of a paid or publishing operation requires an explicit user action.
- Cancellation is cooperative and terminates owned rendering processes.
- In-progress/failed outputs are not exposed as completed videos.
- Secrets and OAuth tokens remain in ignored backend/local storage files.
- Publishing uses the selected account and privacy, with a clear user action.

## Implementation sequence and learning

1. Foundation (implemented): environments, Git, HTTP, React state, configuration.
2. Local engine: ffprobe, FFmpeg, safe subprocesses, durations, codecs, captions.
3. Persistence/imports: SQL transactions, migrations, validation, filesystem safety.
4. Jobs: state machines, snapshots, cancellation, crash recovery, process locks.
5. Workspace UI: forms, typed API calls, uploads, polling, accessible feedback.
6. AI/transcription: provider boundaries, real versus mocked checks, cached artifacts.
7. YouTube: OAuth, tokens, resumable upload, user consent and retry semantics.
8. Reliability/release: failure tests, visual QA, reproducible launch, documentation.

The original 25-task estimate totals 37–67.5 hours arithmetically. It is not a
delivery promise and excludes substantial learning, troubleshooting, and
external account setup. Implementation and verification determine completion.

## Current evidence

Stage 1 evidence is in `SETUP_STATUS.md`; initial source commit is `3a23d6d`.
Current detailed evidence and limitations are in `VERIFICATION.md`.

| Requirements | Current state |
| --- | --- |
| R01 | Local setup, dependency records and checks verified. Source pushed to zhanal/AIVE on the default codex/full-editor branch after matching the remote's SHA-256 format; all 15 existing commits and 95 current files were checked during conversion. Fresh source-only clone and clean working tree verified. See GIT_REPOSITORY.md for earlier commit IDs and the original metadata backup. |
| R02 | Project create/read/edit and restart persistence tested; browser project creation/editing exercised. |
| R03 | Actual video/image/audio HTTP imports verified. After the manual browser handoff, six imported assets were present and used through the UI for previews, sequencing, transcription, export and download on 12 December. The file-selection gesture itself was not observed. Manual library-photo replacement also survived narration rebuilding. See BROWSER_ACCEPTANCE.md. |
| R04 | Credentials configured; real browser-triggered OpenAI script generation returned HTTP 429 on 12 December. Billing subsequently confirmed no available API balance and unfinished subscription-credit activation. Account-side activation and successful script generation remain pending. See LIVE_INTEGRATIONS.md. |
| R05 | After the selected library voice returned HTTP 402, the user approved a standard-voice check. George produced 8.081 seconds of real Polish narration with four valid caption spans; the MP3 passed full decoding and played in the editor. The saved audio then worked in a complete three-photo film with music, prompt edits and both caption styles. George is a temporary test choice: ElevenLabs retires Default voices on 31 December 2026. A supported long-term voice and perceptual quality review remain necessary. See LIVE_INTEGRATIONS.md and BROWSER_ACCEPTANCE.md. |
| R06–R07 | Real mixed-media renders verified in both formats. Stream-length regressions, stable nodes, saved order, and queued snapshot isolation are tested. Limit expanded to 200 scenes; new projects use independent durations and older projects retain proportional fitting. |
| R08 | Actual local faster-whisper transcription and subtitle exports verified. On 12 December, Transcribe narration in the browser produced four timed captions from imported English narration, included in the new landscape export. |
| R09 | Selected narration and background tones mixed in actual exports; perceptual music balance needs review with real content. |
| R10 | Both formats probed and played in browser with audio enabled. Portrait (11 December) and imported-media landscape (12 December) browser downloads completed and matched their stored export SHA-256 values; both files passed full FFmpeg decoding. HTTP range support was verified separately. See BROWSER_ACCEPTANCE.md. |
| R11–R13 | Real OAuth connection and private video upload completed through the browser. A separate YouTube API read confirmed privacy, title/description and successful processing. Custom thumbnail was rejected; Studio later confirmed Intermediate features are Eligible and require phone verification. The owner must enable those features before a successful thumbnail check or upload over 15 minutes. The completed video and warning were retained. See LIVE_INTEGRATIONS.md. |
| R14 | Persistent states, atomic claims, idempotency, cancellation, stale edits, recovery, and resumable transfers tested. |
| R15 | README Windows test command passed 80 backend tests in 52.96 s after voice-eligibility and thumbnail-recovery improvements on 12 December. Previously: 13 frontend checks, TypeScript and production build passed; lint had zero errors and two existing image warnings. Browser and live-provider evidence is recorded in BROWSER_ACCEPTANCE.md and LIVE_INTEGRATIONS.md. |
| R16 | API, worker, and production frontend passed a clean restart with persisted assets/exports and current CSS. Local browser workflows now cover prompt review/application and imported media through transcription, render, playback and download. Complete external-provider workflow remains pending. |
| R17 | Actual four-slide exports recorded 4 encoded, then 4 reused, then 1 encoded / 3 reused. Tests cover layer invalidation, corruption, cancellation, reorder, and compressed picture preservation. |
| R18 | Source-based draft preview and linear independent planning implemented. Full synthetic 200-scene / 1800-second exports measured: 25:58.6 first, 39.0 s after one visual edit, 12.7 s unchanged. Real-photo/browser scale checks and per-scene AI narration remain follow-ups. |
| R19–R21 | Polish narration-led Copernicus workflow, Commons suggestions, ambient music and two subtitle styles implemented. Photo selection now caches repeated queries, tries all bounded matches and warns when matches are reused; 200-selection regression passes. See PHOTO_SELECTION.md and NARRATED_STORIES.md. Image relevance still needs review. |
| R22 | Local Polish review-before-apply flow verified in the browser, including unchanged settings before application and corrected applied-plan feedback. Broader local phrasing and stale-version protection are implemented. Optional OpenAI interpretation is contract-tested; live provider verification remains pending. See REVIEWED_PROMPT_EDITING.md and BROWSER_ACCEPTANCE.md. |

The full goal remains incomplete while required live provider/account behavior is
unverified. Mock provider tests alone do not prove OpenAI, ElevenLabs, or YouTube
operation, and the local studio is not a public hosted product.
