# 200-scene rendering benchmark — 2026-11-27

This is a local engineering experiment, separate from the four-slide presentation.
All three exports and independent full decoding of both distinct videos passed.
Earlier four-slide extrapolations are not measurements of this run.

## Measured results

| Export | Elapsed | Visual scenes encoded / reused | Caption scenes encoded / reused | Audio |
| --- | ---: | ---: | ---: | --- |
| First, empty render cache | 25 min 58.553 s | 200 / 0 | 200 / 0 | Encoded |
| Change slide 125's zoom direction | 39.039 s | 1 / 199 | 1 / 199 | Reused |
| Export again without changes | 12.721 s | 0 / 200 | 0 / 200 | Reused |

The one-slide export was approximately **39.9 times faster** than the first
export (97.5% less elapsed time). This compares cold and edited exports of the
same optimized implementation; it does not isolate speedup over the previous
source revision. Both films are 1800 seconds / 54,000 frames. The first MP4 is
1,256,296,047 bytes and the edited MP4 is 1,256,271,079 bytes (about 1.26 GB each).
The unchanged run returns the edited file rather than writing a third copy.
The 39-second edited export still checks cached media and writes a complete
1.26 GB MP4. Encoding only 0.5% of the visual frames therefore does not yield a
200-fold reduction in total elapsed time. Approximately 5.27 GB of local evidence
(sources, both exports, cache and diagnostics) is retained for this run.

Cache artifact probes: 401 on the first export, 2 after the edit, 0 unchanged.
Saved validation proofs were reused 399 and 401 times in the latter two runs.
Final-output probing is separate from those artifact counters. Artifact bytes
are still checksummed, so reuse has real I/O cost. The cache after the edit holds
2,746,422,984 bytes, below its 8 GiB soft budget.

Local raw evidence: `.logs/bench-20261127-173123/results.json`,
`hardware.json`, and that directory's database, work logs and exports. The
compressed-picture comparison passed: all 53,730 packets outside the changed
270-frame scene match, and slide 125 differs.

Both outputs passed complete video/audio decoding with FFmpeg `-xerror`. The
stored validation result has `full_decode_passed: true`. Regression checks also
passed: 43 backend tests, 8 frontend tests, TypeScript, touched-file ESLint and
`git diff --check` (apart from a non-failing LF/CRLF normalization notice).

Local outputs under `.logs/bench-20261127-173123/`:

- First: `projects/f7b27f924e41489382c2ae46c325f99f/exports/4c6fe0782bcc445d993fa9b455e12a09.mp4`.
- Edited: `projects/f7b27f924e41489382c2ae46c325f99f/exports/a34cff23ae6f4037842bf6fc722c5d39.mp4`.

The benchmark started a fresh isolated worker using the new source. Restart the
normal editor worker to load these rendering changes in an already running app.

## Workload and measurement

- 200 unique, deterministically generated city illustrations, 1920 × 1080 PNG.
- Nine seconds per scene: 1800 seconds and 54,000 output frames at 30 fps.
- Slow zoom on every slide and one burned-in caption per scene.
- Silent stereo AAC track; no narration generation, transcription or paid API.
- CPU H.264 (`libx264`, `veryfast`, CRF 21, two encoder threads per process).
- Up to two scene tasks concurrently; one worker holds the isolated storage lock.
- Empty render cache for the first export; the OS disk cache was not flushed.
  Slide 125 changes from zoom-in to
  zoom-out for the second export; durations, captions and audio remain unchanged.
- A third unchanged export checks reuse of the completed MP4.

Elapsed time wraps the real worker's `process_one`: claiming the queued job,
database progress/cancellation checks, rendering, cache validation, assembly and
completion. It excludes input creation, interpreter startup, HTTP/browser polling,
queue contention, and the independent post-run verification. The test uses its
own database/cache; it does not alter the demo project or call external providers.

Hardware: Intel Core i5-9300HF @ 2.40 GHz, 4 cores / 8 logical processors,
approximately 8 GB RAM, Windows. Ordinary desktop applications remained open.
At roughly two minutes, CPU load was 100% and available physical memory was
about 670 MiB. This is a single observed run, not a controlled comparison of
hardware or a guarantee for photographs, different resolutions or AI services.

## Reproduction

From the repository root in PowerShell:

```powershell
.\.venv\Scripts\python.exe scripts\Benchmark-Rendering.py
```

For a short check, use `--scenes 4 --seconds 1`. Use `--parallel 1` to measure
sequential scene scheduling in a separate fresh run. Every invocation creates a
new ignored `.logs/bench-<timestamp>` directory, with a SQLite job history,
source PNGs, cache artifacts, work logs, MP4 outputs and `results.json`.
The script requires 12 GiB free before starting. Generated data is retained for
inspection; it is not committed or automatically removed.

## Validation

The runner requires 200 visual and 200 caption cache misses on the first export,
then exactly one visual/caption miss and 199 reuses on the edited export. It checks
H.264/AAC codecs, 1080p dimensions, 30 fps, durations and exact frame counts.
It compares compressed picture packet hashes outside the changed scene and
requires the changed scene to differ. Finally, it fully decodes both videos with
FFmpeg error checking; that verification time is excluded from export timing.

## Implementation notes

- Images are decoded/scaled once before a decoded-frame loop.
- Two bounded scene tasks share per-key locks; timeline order survives out-of-order
  completion. Failures stop sibling processes and cancel queued work.
- Matching SHA-256 checksums and validation receipts avoid repeated ffprobe starts.
  Checksums still detect corruption even if size and modification time are retained.
- One concat/mux invocation avoids a full-size intermediate visual MP4.
- An unchanged ordered scene/audio key set can reuse a verified completed MP4.
  Several jobs can reference that file; future retention must preserve references.
- Cancellation polling selects one SQL flag instead of parsing the entire snapshot.

Burned-in captions deliberately retain their separate encoding pass and cache,
so changing caption text can reuse the base visual. No GPU encoder or change in
CRF/preset was used to obtain faster results. These changes reduce repeated work
and constants; they do not make a changed export O(1), because checksum and final
file I/O still grow with the amount of media.
