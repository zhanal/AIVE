# Reliable photo selection for long stories

Photo selection previously examined only the first five Commons results and
refused to use the same photo twice. A sixth scene with the same search could
therefore fail even when the project already contained usable photos.

The editor now keeps a small photo-selection cache for each job:

1. Search Commons once for each distinct query, retaining up to 16 filtered matches.
2. Prefer unused matches in Commons relevance order. Try another match when a
   download or image validation fails; do not retry that failed match every scene.
3. Use an existing project photo when its Commons page ID and local file match.
4. When unique usable matches run out, reuse the least-used matching photos.
5. Show a warning in the completed job when photos repeat. Manual replacements
   remain available, and manually selected photos survive story rebuilding.

This changes exhaustion and reuse behavior, not semantic ranking. Automatic
matches still need human review. The editor does not invent a match when a search
returns no usable image: the job explains how to upload a photo or refine the
query. The next job can retry failed downloads; the failure cache is not permanent.
Source and license metadata remain attached to each downloaded photo and appear
in the export's credits file.

## Use and review

Build a narrated film from the essay as before. In **Export & publish → Job
history**, inspect the completed `build_story` job. If it reports repeated photos,
review those scenes in the preview and replace images or use a more specific photo
search prompt. A repeated image does not change narration duration or captions.

The **Retry** action also now retains the chosen prompt interpreter and reviewed
plan ID. Retrying an OpenAI plan no longer silently switches to the local parser.
Applying an old plan still requires the server's project-version check; if the
project changed, review a new plan first.

## Verification

- Backend: **68 passed**, including seven new photo-selection regression tests.
- Frontend: **13 passed**; TypeScript and production build passed. Lint reports
  zero errors and the two existing local-image warnings.
- A controlled **200-selection** regression with six available matches makes
  **one search and six downloads**; the other 194 selections reuse project files.
  Use counts differ by at most one. This is a photo-selection test, not a new
  200-scene video-render benchmark.
- Tests also cover overlapping queries, existing files on a subsequent job,
  missing cached files, cancellation cleanup, five failed matches followed by a
  usable sixth, the 16-candidate limit, and a complete eight-scene story with
  simulated speech and preserved caption/narration timing.
- A separate **Photo reuse — local acceptance** project completed a real-worker
  eight-scene story using Commons and local Polish speech: one search, three
  downloaded photos and five reused selections. Its completed job included the
  repetition warning. Story generation took **33.294 s**, including downloads;
  export took **34.589 s**. These are one run's observed timings, not a benchmark
  promise. No existing Copernicus demonstration was edited.
- The exported film is **38.667 s / 1,160 frames, 1920 × 1080 at 30 fps,
  H.264/AAC**. Both audio and video cover the full duration, and full FFmpeg
  decoding with `-xerror` passed. This isolated test has narration and captions;
  it does not add another music/style acceptance claim.
- Local evidence: `.logs/progress-review/photo-reuse-verification.json` and project
  `0fa1d0bc82db47c19649c6dd4f1c40a7`, export job
  `4d381c0e1b9240a3a930d30b71c3e184`. This used HTTP and the real worker, not a
  browser walkthrough. Live provider and browser acceptance remain separate checks.

The first sandbox test attempt failed because its deeply nested Windows temporary
paths could not be opened by media tools. The same tests and the full suite passed
using normal host temporary paths. No application workaround was added for that
test environment.

## Implementation and learning

`ImageSelector` in `backend/app/story.py` owns one job's searches, photo index,
failed-candidate set and use counter. `build_story` and prompt-edit jobs share that
selector within their operation. Results include `image_selection` counts and an
optional user-visible warning. Cancellation still propagates immediately and
partial downloads are removed.

For `A` existing assets, `C` selections, `Q` distinct queries and at most `K = 16`
matches per query, metadata selection uses expected **O(A + C·K log K)** work and
**O(A + Q·K)** memory, assuming ordinary hash-map performance. Searches fall from
up to `C` network requests to `Q`. With intact local files, each new candidate is
downloaded at most once per job. Network latency, image decoding, hashing and
SQLite insert/quota checks are additional costs; these figures do not predict
end-to-end film generation time. The 200-scene rendering measurements remain in
[BENCHMARK_200_SCENES.md](BENCHMARK_200_SCENES.md).

The junior-developer lesson is to separate *identity* (Commons page ID), *order*
(which scene uses which image), and *reuse policy* (unused first, then balanced
reuse). Cache repeated work within a clearly bounded lifetime, keep cancellation
observable, and test exhausted or failing inputs as well as the happy path.
