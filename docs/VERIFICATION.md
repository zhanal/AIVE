# Verification record

Updated 2026-11-27; earlier sections retain dated evidence. This separates implementation, automated checks, real local
behavior, and external-account checks. It is not a production-readiness claim.

## Export optimizations and full synthetic benchmark — 2026-11-27

The full backend suite passed **43 tests in 55.80 seconds**, including two-format
FFmpeg rendering, shared-key concurrency, sibling cancellation on scene failure,
same-size corruption with restored mtime, missing/corrupt completed exports,
legacy validation receipts, layer invalidation and compressed-picture preservation.
The backend suite ran on the host because sandboxed FastAPI TestClient stalled.
All test data was isolated from the normal editor storage.

The frontend suite passed **8 tests**, `npm run typecheck` passed, and ESLint
passed for the two changed frontend files. An existing unescaped apostrophe in
the touched export component was corrected. No fresh production build or browser
interaction is claimed by these checks.

The isolated real-worker benchmark exported 200 unique synthetic slides, nine
seconds each, with zoom, burned captions and silent AAC audio. The first export
took **1558.553 s**; changing slide 125's zoom direction took **39.039 s**, with
one visual/caption miss and 199 reuses; unchanged export took **12.721 s** and
returned the same completed MP4. Metadata/frame-count and compressed-picture
comparisons passed. Both complete videos also passed FFmpeg decoding with
`-xerror`; 53,730 unchanged picture packets match outside slide 125.
Reproducible evidence is recorded
in [BENCHMARK_200_SCENES.md](BENCHMARK_200_SCENES.md).

These are measurements of this synthetic worker workload on the current machine,
not a 200-image browser responsiveness result, real-provider verification, or a
controlled before/after comparison against the previous renderer revision.

## Earlier milestone: four slides and incremental export — 2026-11-26

On 2026-11-26, the full backend suite passed **41 tests in 50.24 seconds** and the
frontend suite passed **8 tests**. TypeScript and production build passed. The
backend run includes actual FFmpeg exports with changed visual/caption/audio
layers, reordering, changed source bytes, corrupted cache repair, and cancellation
before artifact publication. Compressed picture NAL hashes match between cached
scenes and the assembled export, excluding codec headers inserted by concatenation.
The existing two-format mixed-media render checks also still pass.

The API and independent planner accept 200 scenes; backend and frontend tests
plan 200 nine-second scenes into 1800 seconds, enforce boundaries, and ensure an
independent duration edit does not stretch its neighbours. This is not a full
30-minute render or a 200-image browser responsiveness benchmark.

The real API/worker demo imported four original PNG slides via multipart HTTP,
then exported 16-second landscape films. It used no paid provider or publishing
operation. Observed counters and elapsed time:

| Run | Visual encoded / reused | Audio | Elapsed |
| --- | --- | --- | --- |
| Initial | 4 / 0 | Encoded | 12.539 s |
| Unchanged | 0 / 4 | Reused | 2.849 s |
| Scene 3 zoom | 1 / 3 | Reused | 4.904 s |

Timing includes job pickup and polling, on this machine for one synthetic run.
Local evidence: `.logs/scene-demo-f465c6a13a594c43b2cae69db220b939.json` and the
**Four-slide incremental demo** project. The demo is silent and has captions off;
caption/audio invalidation is covered by separate actual-render tests.

Browser checks exercised Play/Pause, seeking to scene 4, continuous playback
across background refreshes, immediate scene-source replacement, restoring and
saving the original source/motion, and the latest MP4. The player reported
1920 × 1080, 16 seconds, `readyState=4`, no media error, and playback advancing
to 5.07 seconds. The export status displayed 3 reused / 1 rendered and reused
audio. Browser testing found and corrected polling-induced pauses and colliding
React keys between the preview/editor panels. After the final production rebuild,
tab-switch checks observed exactly one draft preview in Media and Story, zero in
Export, and one again when returning to Media. Playback remained active through
multiple 2.5-second polls and reached scene 3 at eight seconds. The captured
browser error/warning log was empty. Screenshot: `.logs/incremental-demo.jpg`.

An API SQLite backup was made at
`storage/backups/before-scene-cache-20261126.sqlite3`. The new scene fields use
additive defaults; database schema version remains 2. Existing projects and job
history were retained. API, worker, and production frontend are left running on
loopback for the demonstration. Earlier shutdown statements below apply only to
their dated verification sessions. External provider and GitHub access were not
retested in this milestone, and no remote push is claimed.

The design, demonstration steps and follow-up boundaries are documented in
[INCREMENTAL_RENDERING.md](INCREMENTAL_RENDERING.md).

## Historical automated checks — 2026-11-22/23

- Backend API, persistence, durable jobs, rendering, and provider contract suite:
  **36 checks passed** in the latest run, including thumbnail-failure recovery,
  the Windows worker-lock regression, unequal picture/audio durations, clip-ID
  migration, persisted node order, and the 40-clip limit.
- Frontend sequence suite: **4 checks passed**, covering immutable moves,
  independent occurrences of one source, invalid positions, and repeated
  rearrangement of all 40 nodes.
- The suite includes real FFmpeg exports with photos, video, audio, and captions
  in both 1080 × 1920 and 1920 × 1080, plus cancellation of a running FFmpeg process.
- Frontend TypeScript and production build passed for the main editor. The final
  check also includes the dedicated `/setup` learning route.
- Python dependency consistency passed earlier; final check recorded below.

## Actual local workflow

The `Studio demo` project persisted video, image, and audio imports submitted as
real multipart HTTP requests. Browser automation created the project, arranged
three visual items, selected narration and music, chose the spoken language,
started transcription, and rendered both output formats.

The first speech-model run exposed an actual compatibility issue between
faster-whisper's decoder and PyAV 19 (`metadata_errors` was rejected). The adapter
now uses the project's bounded FFmpeg decoder to produce mono 16 kHz float samples
and passes a NumPy array to faster-whisper. A regression test checks that boundary.
The subsequent real **base** CPU/int8 model run transcribed an 11.053-second
Windows-generated English recording into four timed captions. No paid transcription
API or mock was used for this run. This is not a general accuracy benchmark and
does not establish Polish transcription quality on arbitrary recordings.

| Output | Dimensions | Codecs | Measured duration | Size | Captions |
| --- | --- | --- | --- | --- | --- |
| Portrait | 1080 × 1920 | H.264 / AAC | 11.066667 s | 394,455 bytes | 4 |
| Landscape | 1920 × 1080 | H.264 / AAC | 11.066667 s | 378,185 bytes | 4 |

Both files contain the selected narration and generated background tones.
Browser media inspection reported `readyState=4`, correct dimensions/duration,
and no media error for both formats. Landscape playback was started through the
actual player control and observed with `paused=false` and increasing time.
HTTP downloads matched the saved files by SHA-256, had attachment disposition,
and supported a 1,024-byte range request with HTTP 206.

Desktop and a 390-pixel mobile viewport were inspected. The mobile document had
no horizontal overflow; the temporary viewport override was reset. A stale
development cache initially served old CSS after a build was run alongside the
development server. Stopping the server and removing only its verified `.next`
cache corrected it. Build and dev processes should not share an active cache.

Local evidence (ignored by Git): `.logs/verification.json`,
`.logs/editor-preview.jpg`, `.logs/editor-media.jpg`, and the `Studio demo` project
under `storage`. The first failed transcription remains in history as an honest
record of the failure before the fix.

## Picture/audio duration regression

A real generated MP4 contained one second of video and 3.01 seconds of audio.
The earlier implementation used its container duration for both. This reproduced
an incorrect successful export with only one second of picture. Two regression
checks failed before the fix: imported picture length was wrong, and the render
did not reject missing video frames.

Imports now record picture and audio durations separately. Narration uses audio
duration, including a fresh stream probe for older imports. Rendering rounds the
required picture length up to a whole frame, checks every normalized clip's frame
count, and verifies both final streams before exposing the export. A short video
can be combined with an extended photo to cover the full narration. Missing or
mismatched caption timings are rejected before visual encoding begins.

The resulting 33-test run passed in 15.87 seconds. Its four added checks cover
separate stream lengths, stale metadata that overstates picture length, a real
photo/video export covering the 3.01-second narration, and early caption failure.
The original two-format real-render checks also passed. The frontend was unchanged
by this fix; its previous TypeScript and production-build results still apply.

## Stable clip nodes and rearrangement

On 2026-11-23 the backend suite passed all 36 tests in 22.11 seconds; the four
frontend sequence tests, TypeScript check, and production build also passed.
Migration coverage checks stable IDs after reopening, preserved trims, version
increments, and unchanged historical job snapshots. API coverage checks persisted
order after restart, duplicate-ID rejection, repeated assets, and the 40-clip cap.

The production frontend was exercised in the in-app browser using the separate
`Sequence nodes check` project and two generated sample videos imported via HTTP.
Three occurrences included two uses of the same video, one trimmed to start at
7 seconds with a 2-second duration. Direct position entry, End/Home/Alt+Up keyboard
controls, and a native drag from the second row to the third were observed.
The moved occurrence retained its ID and trim values, and keyboard focus followed
its row. An invalid position of 99 left the order unchanged. Removing one clip
and adding the same source produced a new ID without changing the surviving nodes.
Saving, reloading, and reopening the project preserved order, IDs, and trims.
The captured browser error log was empty. No new mobile/touch-drag check is claimed.

Before upgrading local storage, a SQLite backup was saved at
`storage/backups/before-clip-ids-20261123-074447.sqlite3`. Current storage is schema
version 2. Local screenshot evidence: `.logs/sequence-nodes.jpg` (ignored by Git).
This feature check did not invoke paid providers or publish a video.

## Verification limits

- The browser tool stalled on the file chooser and on its download automation.
  Neither browser file-selection completion nor the browser's saved download file
  is claimed as verified. The real upload/download HTTP paths were verified, and
  the imported files and export preview were used in the browser.
  A native Windows Chrome fallback was attempted but stopped by Computer Use:
  it could not identify the current browser URL confidently enough to enforce
  its policy. No browser transfer result is inferred from that attempt.
- OpenAI and ElevenLabs keys are not configured. Adapter contract tests use mocks;
  no live script-generation or ElevenLabs narration call has been verified.
- YouTube client credentials and account consent are not configured. State/PKCE,
  upload resumption, metadata, and failure handling have local contract coverage;
  real OAuth connection, video upload, and thumbnail acceptance remain unverified.
- GitHub currently reports read access but no push permission for the authenticated
  account. Local commits are not evidence that the remote repository was updated.
- Local source-media limits exclude exports and work logs. Monitor disk usage.
  Source management currently supports create/read/edit, not project deletion.

## Final verification run

On 2026-11-23, the initial full-editor suite passed all 29 tests; `pip check` reported no
broken requirements; TypeScript passed; and the production build compiled `/`,
`/setup`, and the standard generated routes. `git diff --check` passed. A scan of
tracked/unignored text found no credential-shaped matches; ignored local secrets
and media were not included in source staging.

All project services were stopped, then a clean API, worker, and production
frontend were started. Both pages returned HTTP 200 and the served stylesheet
contained the current editor rules. The worker heartbeat was online, all five
demo assets and both completed exports survived, and exports still served partial
content. A second worker was rejected without claiming jobs. This check found and
fixed a Windows lock-file read error: the startup code now inspects file-size
metadata instead of trying to read a byte held by another worker. Evidence is
saved locally in `.logs/clean-start.json`.

The subsequent duration-fix suite passed all 33 tests as recorded above. A fresh
configuration check still found no OpenAI or ElevenLabs API keys and no Google
client or token JSON files. GitHub's repository permissions still reported
`pull: true` and `push: false`; no remote update is claimed.

The temporary verification servers are stopped at handoff. Use the three README
start commands to run the app again. Live external-provider checks and GitHub
push remain outstanding; the full goal is not marked complete.

## Current continuation: reviewed prompts and photo reuse

The earlier server-stop and test-count statements above describe their respective
verification sessions. The current localhost API, worker and rebuilt production
frontend are running. The frontend responds with HTTP 200.

- Backend: 68 tests passed. Frontend: 13 tests passed. TypeScript and production
  build passed; lint has zero errors and two existing local-image warnings.
- [REVIEWED_PROMPT_EDITING.md](REVIEWED_PROMPT_EDITING.md) records the new plan/apply
  flow, playback-controller regressions and its real 23-second worker export.
- [PHOTO_SELECTION.md](PHOTO_SELECTION.md) records bounded job-scoped photo
  selection, the 200-selection regression, and an eight-scene real Commons/local
  speech export. The 38.667-second H.264/AAC MP4 passed full FFmpeg decoding.
- Browser import/download and revised-control acceptance still await an unlocked
  Windows desktop. HTTP checks are not substituted for browser evidence.
- Current provider flags remain unconfigured for OpenAI, ElevenLabs and YouTube.
  No paid provider request or YouTube upload was made in this continuation.
- A fresh GitHub permission check still identifies account `s25717` with
  `pull: true`, `push: false` for `bustler-asia/video_editor`. No push was attempted.

The full goal remains incomplete pending the required live account/provider and
browser checks.

## Browser follow-up on 2026-12-11

The in-app browser recovered. [BROWSER_ACCEPTANCE.md](BROWSER_ACCEPTANCE.md) records
the verified Polish review/apply flow, draft audio progress, manual library-photo
replacement preserved through rebuilding, portrait export/playback, and a complete
browser MP4 download with matching SHA-256. The 23-second portrait export also
passed full FFmpeg decoding. Applied-plan feedback was corrected and verified
after a passing production build/TypeScript and touched-file lint check.

New-file import through the chooser still needs a manual check: automated file
assignment failed before any upload, while the other browser actions succeeded.
Live provider/account checks and GitHub write access remain outstanding.

## Imported-media follow-up on 2026-12-12

The manual-import project now contains three videos, one photo, narration and
music. The file-choice gesture was not observed, so this is evidence of the
result after the handoff rather than a successful automated chooser interaction.
The subsequent browser workflow was exercised directly: library playback, adding
four visual scenes, fitting them to narration, selecting imported audio, actual
faster-whisper transcription, landscape rendering, playback and file download.

The completed job `1d2a68c8e5fb4a13bbb6a34fe0ecdcad` produced a 1920 × 1080,
30 fps H.264/AAC MP4 with 332 frames and four captions. Video duration is
11.066667 seconds; audio duration is 11.053021 seconds. Full FFmpeg decoding
passed and the browser-saved 449,141-byte file matches the stored export hash.
Details: [BROWSER_ACCEPTANCE.md](BROWSER_ACCEPTANCE.md) and local evidence
`.logs/browser-import-acceptance-20261212/verification.json`.

The exact README Windows backend-test command passed **68 tests in 51.13 seconds**
with project-local temporary files. No application code changed in this follow-up;
the earlier frontend suite/build results were not rerun or relabeled as new runs.

Ten sampled frames of the existing Copernicus email demo show readable Polish
cinematic captions and six illustrations. The narrow Kraków doorway photograph
still needs editorial review. This session could not listen to the audio and
does not establish narration quality or music balance.

Fresh configuration and repository permission checks still show unconfigured
OpenAI/ElevenLabs/Google credentials, no connected YouTube account, and GitHub
`push: false`. Live provider/account checks and the remote source push remain
outstanding; the full goal is incomplete.

## Configured provider and private-upload checks on 2026-12-12

[LIVE_INTEGRATIONS.md](LIVE_INTEGRATIONS.md) supersedes the earlier missing-key and
unconnected-YouTube status. The OAuth flow connected a real channel. The editor
uploaded the technical fixture privately; a separate authenticated read confirmed
the title, description, private status and successful video processing. YouTube
rejected the optional custom thumbnail, and the app retained the video result
with an explicit warning.

Real OpenAI script generation failed with HTTP 429. Real ElevenLabs Polish speech
generation failed with HTTP 402 using the user-provided voice ID. These are failed
live checks, not successful AI generation. New safe error messages explain quota,
rate and payment/plan restrictions without copying private provider responses.
GitHub device login still needs completion. Account restrictions and successful
AI/thumbnail checks remain open, so the full goal is not complete.

## Voice eligibility and thumbnail recovery on 2026-12-12

The provider recovery changes explain the ElevenLabs Free-plan/Voice Library API
restriction and retain safe YouTube thumbnail status/reason details. Eight upload
contract cases check successful JPEG submission, rejected and malformed responses,
private-response redaction, retained video receipts, and worker-level repetition
without another video upload. The public API continues to prevent republishing an
export with a remote video ID; completed-upload thumbnail repair uses Studio.

The documented Windows backend suite passed **80 tests in 52.96 seconds** outside
the execution sandbox. Its initial sandboxed run stalled at the first health test;
a bounded single-test diagnostic exited without a result. Only the identified test
processes were stopped before the successful run. No frontend code changed.

## Complete film with the saved ElevenLabs narration on 2026-12-12

The browser assembled three prepared Commons images, fitted them to the live
Polish narration, added original ambient music, and reviewed/applied Polish prompt
edits. Cinematic and classic caption exports both passed full decoding at
1920 × 1080 / 30 fps / 8.1 seconds. Cinematic playback finished with audio enabled,
and the browser download matched the stored export hash. The caption-style change
reused all visual scenes and the mixed audio. See [BROWSER_ACCEPTANCE.md](BROWSER_ACCEPTANCE.md)
for actual job IDs, sampled frames, audio-level measurements and limitations.
This check required no application-code change, new paid request or YouTube upload.

## GitHub source publication on 2026-12-12

Manual device authorization completed as `zhanal`, with write access to the chosen
`zhanal/AIVE` repository. The remote advertised SHA-256 while the old local checkout
used SHA-1. Conversion in a separate repository preserved all 15 commits' metadata
and parent order and all 95 current files' paths, modes and content. The compatible
history pushed successfully; the local Git metadata was then switched with an
intact ignored backup of the original. Git integrity and a fresh source-only clone
passed. The default branch is `codex/full-editor`. [GIT_REPOSITORY.md](GIT_REPOSITORY.md)
maps earlier commit IDs. This resolves the prior source-push gate; OpenAI success
and YouTube custom-thumbnail acceptance remain separate incomplete live checks.
