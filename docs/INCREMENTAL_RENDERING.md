# Four-slide demo and incremental rendering

The first deliverable is a small example: four imported slides, immediate draft
preview, one changed slide, and an export that reuses the other three. The model
and planners accept up to 200 scenes and 30 minutes. A separate
[200-scene benchmark](BENCHMARK_200_SCENES.md) now records actual 30-minute exports.
The four-slide result alone is not a long-film speed promise; the larger
benchmark uses synthetic content too.

## Show Andrzej the result

Open the local editor and select **Four-slide incremental demo**. The demo uses
four original geometric city illustrations, four seconds each, in 16:9. These
are placeholder assets, not artwork from the channel. It contains silent audio
and no captions so the first demonstration isolates visual reuse.

1. In **Media & sequence**, play the draft and seek between the four slides.
2. Open **Edit scene 3** and choose its photo motion. The draft updates without
   submitting an encoding job. Source replacement is available in the same row.
3. Open **Export & publish** and compare the three saved exports. The latest one
   changes only slide 3 to **Slow zoom in**. Its status reports **3 reused,
   1 rendered**, and reused audio.
4. Make another change and click **Render video** to demonstrate the process.
   Undoing to a previously rendered setting can reuse that older cached version.

Suggested explanation in Polish:

> Film składamy z osobnych scen. Na tym przykładzie mamy cztery slajdy.
> Po zmianie trzeciego slajdu program przelicza tylko tę scenę, wykorzystuje
> pozostałe trzy i ponownie składa plik MP4. Podgląd zmian działa od razu.
> Następnie sprawdzimy wydajność na dłuższym filmie i rzeczywistych materiałach.

The supplied [reference video](https://youtu.be/kvzNDH4a22Q) is a 2:57 Polish FAQ
about the Master of City board game, on the
[Master of City channel](https://www.youtube.com/@masterofcity), as inspected on
2026-11-26. The 30-minute biography in the email is a scale example; it does not
establish this channel's content format or a requirement to copy its artwork.

To reproduce the demo after starting the API and worker:

```powershell
.\.venv\Scripts\python.exe scripts\Create-SceneDemo.py --verify
```

The script creates a new project, generates four PNGs, imports them through the
real multipart HTTP API, queues three actual jobs, and records cache counts and
elapsed time under `.logs/scene-demo-<project-id>.json`. No AI credits or YouTube
calls are used. Repeating it may reuse artifacts from an earlier demo, so a new
project does not necessarily mean a cold cache. Browser file-picker automation
is not part of this evidence.

## Measured small example

One run on this Windows machine, 2026-11-26, 1920 × 1080, 30 fps, 16 seconds:

| Export | Visual scenes encoded | Visual scenes reused | Audio | Elapsed |
| --- | ---: | ---: | --- | ---: |
| Initial | 4 | 0 | Encoded | 12.539 s |
| Same settings | 0 | 4 | Reused | 2.849 s |
| Slide 3 zoom | 1 | 3 | Reused | 4.904 s |

Elapsed time includes queue pickup and half-second status polling. This is one
small synthetic run, not an average or a guarantee. The real-render test suite
also exercises captions, music offset, source replacement, corruption recovery,
reordering, cancellation, and preservation of compressed picture data in export.
The 200-scene / 1800-second checks validate planning and limits, not full encoding
throughput, memory use, or browser responsiveness with 200 imported photographs.

## Scene model and dependency rules

Each scene is an occurrence in `settings.clips`: `id`, `asset_id`, `start`,
`duration`, `effect`, and `revision`. The stable ID survives a move. The server
increments the scene revision for changes to source, trim, duration, or motion;
reordering alone does not increment it. Source bytes remain independent files.

New projects use **Independent scene durations** (`timing_mode="scenes"`). Each
duration rounds up to an integer number of 30-fps frames. Changing one scene's
duration preserves its neighbours' lengths, although their start times move.
Narration may be shorter and padded with silence; longer narration is rejected
until the scenes are extended. Existing projects retain **Fit all scenes to
narration / target** (`"fit"`); proportional fitting can change several lengths.

The worker stores three kinds of reusable artifacts in `storage/cache/render`:

```mermaid
flowchart LR
    Original[Original photo or video] --> Visual[Cached visual scene]
    Visual --> Overlay[Optional cached captioned scene]
    Captions[Local caption timings and text] --> Overlay
    Visual --> Join[Join chosen scene outputs]
    Overlay --> Join
    Voice[Narration and music] --> Audio[Cached audio mix]
    Join --> MP4[Assemble final MP4]
    Audio --> MP4
```

| Change | Work invalidated |
| --- | --- |
| One photo, trim, or motion effect | That visual scene and any captioned derivative; unchanged-length audio is reused. |
| Caption text/timing | Captioned scenes whose local cues change; base visuals and audio stay reusable. A cue across a cut affects both scenes. |
| Narration/music source, volume, music start | Audio mix; visuals remain reusable when scene lengths are unchanged. |
| Scene order | Base visuals reused; captions use global times, so overlays can change after a move. Narration is currently a global track. |
| One independent duration | That scene, time-dependent caption overlays, and the audio mix if total length changes. |
| Aspect ratio, framing, renderer profile, encoder build | All visual artifacts depending on the changed parameter. |

Keys are SHA-256 hashes of content and effective parameters. Scene ID/revision
are intentionally not key inputs: two identical scenes, reordering, or undo can
reuse identical rendered content. Sources are hashed once per unique path per
export, detecting a changed file even at the same path. A cache receipt contains
the artifact checksum and the media properties that were validated. Reuse checks
the full checksum; matching bytes and validation requirements reuse that proof
without launching ffprobe. Legacy receipts are probed once and upgraded. Same-size
corruption with a restored modification time still invalidates the checksum.
Incomplete temporary files never count as hits. A build is validated before
atomic renames. Two scene tasks can run concurrently, with per-key locks to avoid
building an identical artifact twice. Playback order is preserved independently
of task completion order. The renderer profile is now `scene-cache-v2`, so the
first export after this change regenerates artifacts made by the old pipeline.

All scene outputs share H.264, resolution, pixel format, frame rate and time base.
The join and final audio/video assembly use one `-c copy` invocation, without a
full-size intermediate visual MP4. This follows FFmpeg's
[concat compatibility requirements](https://ffmpeg.org/ffmpeg-formats.html#concat-1)
and [stream-copy behavior](https://ffmpeg.org/ffmpeg.html#Streamcopy). A caption
burn-in still encodes that captioned scene. The saved base scene remains reusable.

## Cost and storage boundaries

With C scenes, independent planning is O(C); reordering copies O(C) references,
not media. Preview scene lookup is O(log C). Encoding cost follows affected
frames, while hashing, cache checks, and assembly still read files. Every export
writes a complete MP4 when the selected scene or audio keys changed. An unchanged
export reuses its previous file after checksumming it, avoiding both assembly and
a duplicate output file. Neither case is O(1): source/cache/output hashes still
read bytes. Completed job records may share a final file; retention must respect
all those references.
See [COMPLEXITY.md](COMPLEXITY.md) for assumptions and remaining history costs.

Still images are decoded and scaled once per scene; FFmpeg's decoded-frame
`loop` filter supplies the subsequent frames. Zoom and caption encoding remain
frame-dependent. Captioned scenes retain a separate base visual so changing text
can reuse the image/zoom work. Burned-in captions still require their own encoding
pass; merging them into the only visual artifact would remove that useful layer
independence. Parallelism is bounded at two scenes, each with two encoder threads
and one filter thread. `VIDEO_EDITOR_RENDER_SCENES=1` disables concurrency.

The cache has an 8 GiB soft artifact budget. After a successful export, least
recently used artifacts not used by that export are evicted. Current dependencies
are retained even above the budget, with a UI notice. Receipts/logs, partial files
left by a process crash, failed work directories, sources, and completed exports
are additional disk usage. Peak usage can exceed the budget during rendering.
Do not remove files while the worker is active. Bounded export retention and
crash-orphan cleanup remain operational follow-ups.

## Preview and follow-up work

The draft uses source images/video, CSS motion, DOM captions, and browser audio.
It does not wait for FFmpeg. It is approximate: subtitle wrapping, font rendering,
audio limiting/gain above 100%, and seek timing can differ from the export.
Unchanged polling responses preserve the current draft and do not pause playback.

This milestone does not add independent AI narration generation per scene,
cross-scene transitions, multiple music tracks, or a full graphical timeline.
Narration generation still applies to the project's script. Before a large-film
release, benchmark real 200-slide content, improve history/polling payloads and
retention, and then add per-scene narration with explicit alignment rules.

For junior-developer learning, explain these four ideas using the code:

- Stable IDs identify scenes; array position only determines order.
- Cache invalidation follows actual dependencies, not every project save.
- Encoding transforms frames; stream copying assembles already encoded media.
- Test evidence has a scope: a four-slide export and a 200-scene planner test
  answer different questions.
