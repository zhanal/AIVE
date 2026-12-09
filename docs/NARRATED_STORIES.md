# Narrated stories and the Copernicus demo

Implemented locally on 2026-12-02 in response to Andrzej's feedback. Desktop web
application; no Docker, mobile app, or external publishing is involved.

## Try it

Start the API, worker and frontend using the README. Open http://127.0.0.1:3000.
The saved project **Mikołaj Kopernik — narrated demo** contains six narrated scenes.

1. Open **Story & sound**. Enter a topic and the complete essay in **Narration
   script**. Separate paragraphs with blank lines. Long paragraphs split at sentence
   boundaries; the supplied text is read rather than silently rewritten.
2. Select **Local Polish voice**, then **Build narrated film**. The first run downloads
   a roughly 63 MB voice model; subsequent runs use local files. Speech duration sets
   scene length. The builder finds Commons images, records their credits, and adds
   an original ambient composition if no music is selected.
3. Review the pictures in **Media & sequence**. Import a photograph and choose it
   under **Edit scene → Source** to replace an automatic match. Manual selections
   survive rebuilding the story. Imported photos can also supply the initial scenes.
4. Adjust music volume or choose **Classic** / **Cinematic** captions. Caption text
   can be corrected per scene. Rebuild the essay to change the spoken words.
5. Enter an editing command and click **Review proposed edits**, then inspect the
   plan and click **Apply reviewed edits**. The job saves the current draft first.
   Go to **Export & publish → Render video** to create the edited MP4.
   Image credits are a separate download next to the MP4; keep them with the film.

Supported commands (Polish accents and their unaccented equivalents work):

```text
Przybliż scenę 2
Oddal scenę 3
Bez ruchu 1
Przenieś scenę 3 przed 1
Przenieś scenę 1 za 4
Podziel scenę 2 po 4 s
Podziel scenę 2
Muzyka 12%
Napisy klasyczne
Napisy filmowe
Zamień zdjęcie 2 na własne-zdjęcie.jpg
Znajdź zdjęcie 2: Frombork cathedral
```

Separate up to ten commands with semicolons. Scene numbers refer to the current
order after each preceding command. A split without a time uses the midpoint;
splits preserve the audio but may occur mid-sentence. Review the cut before moving
the resulting parts. Unsupported or invalid commands do not update the project.

Local mode is a deterministic command parser, usable without credentials. A
follow-up adds broader Polish phrasing, review-before-apply, and optional OpenAI
translation into validated commands. Vague or unsupported requests may require
clarification. Live OpenAI behavior is unverified without a configured key.
See [reviewed prompt editing and playback](REVIEWED_PROMPT_EDITING.md) for the
current workflow, verification and remaining UI checks.

## Implementation

| Component | Responsibility |
| --- | --- |
| `story.py` | Paragraph planning, narration and image orchestration, imported-photo precedence, generated assets |
| `story_audio.py` | Piper Polish voice, measured phrase timing, original chord-based ambient bed, streaming PCM assembly |
| `commons.py` | Topic/place search hints, Commons result selection, license metadata, bounded image download, credits |
| `prompt_edits.py` | Whitelisted commands, scene operations, bounds and asset validation |
| `worker.py` | Durable build/edit/music jobs; optimistic version check before applying a result |
| `schemas.py` | Additive scene narration offsets, local captions, image provenance mode and subtitle style |
| `render.py` | Scene-local captions, audio assembly in edited order, separate visual/caption/audio cache dependencies |
| Frontend story/sequence/preview/export components | Essay workflow, local commands, source replacement, scene-linked preview, caption styles and credits |

The master narration is mono 22050 Hz PCM WAV. Scene boundaries are padded to
30 fps (735 samples per frame), and clips store an offset into that source plus
their own captions. Reordering scenes therefore reorders speech; splitting divides
both the range and its captions. An edit never needs hundreds of simultaneous
FFmpeg audio inputs. PCM ranges stream in bounded chunks into one temporary WAV
only when the mixed audio cache is invalidated.

Each spoken phrase has its measured start/end. These are phrase captions, not
word-level karaoke alignment. Very long phrases are formatted as successive
readable subtitle blocks. Classic uses white outlined text; cinematic uses warm
gold, bold text and a dark backing. Preview CSS approximates the export styles;
libass determines the final subtitle layout.

Voice clips are cached by text/provider/voice/model configuration. Rebuilding an
essay reuses unchanged recordings, then writes a new master narration. ElevenLabs
scene MP3s and timing receipts are retained before conversion so retries can reuse
paid results. Existing version checks retain generated assets if the project was
edited while the job ran; the user can explicitly copy the completed result into
the current draft from job history.

Photos are suggested from Commons search rankings and topic/place hints, with
at most 16 search results and five download attempts per scene. JPEG/PNG/WebP
downloads are host-restricted, size-limited, and passed through normal image
validation. Creator, title, source page, license and modifications are recorded.
Public domain, CC0, CC BY and CC BY-SA are accepted; unknown, NC and ND labels are
excluded. This does not establish historical relevance: the demo review caught
a later book edition, and the search was refined to the original 1543 edition.
Automatic photo selection remains a reviewable suggestion, especially outside
biographies with recognizable names/places.

The ambient bed is an original deterministic chord composition, generated locally.
It loops beneath the narration at the selected volume and fades at the film end.
The demo uses 16% music volume. Imported music remains supported.

The 200-scene / 30-minute limits remain. For N scenes and A audio samples,
PCM assembly is O(N + A) time with fixed-size audio buffers. Prompt application
is O(P(N + M) + C) for P commands, M library assets and C stored caption data.
Internet search and speech generation add provider-dependent latency. Scene
rendering and cache behavior retain the existing incremental-rendering model.
Model/speech caches are local; the 8 GiB render-cache budget does not trim speech
models or source recordings.

## Reproduce the demo

With the editor services running, from the repository root:

```powershell
.\.venv\Scripts\python.exe scripts\Create-Copernicus-Demo.py
```

This creates a project, builds the essay, exports classic captions, applies
`Napisy filmowe`, exports cinematic captions, applies `Przybliż scenę 2`, and exports
the scene edit. It does not publish or send anything. To resume an existing demo,
use `--project PROJECT_ID`. Results and immutable job snapshots are written under
`.logs/copernicus-demo`; media remain under ignored `storage/projects`.

The supplied essay draws on the official
[Małopolska biography](https://www.malopolska.pl/rok-mikolaja-kopernika/biografia)
and the [Polish Space Agency account](https://polsa.gov.pl/rok-kopernika/o-koperniku-u-jego-dziele/).
The local engine is [Piper](https://github.com/OHF-Voice/piper1-gpl), version 1.8.0
(GPL-3.0). The Polish model is
[pl_PL-darkman-medium](https://huggingface.co/rhasspy/piper-voices/blob/main/pl/pl_PL/darkman/medium/MODEL_CARD)
(model card: CC0), pinned to repository revision
`670c4b326e8dfbdbbe6c14a9c5f56d4bb93dcd05`. Separate image license details accompany
each export. This voice is a local demo option; ElevenLabs remains configurable.

## Verification on this machine

- Real API/worker flow produced three 1920×1080, 30 fps H.264/AAC MP4s, each
  **73.9 seconds / 2,217 frames**, with 23 subtitle blocks.
- All three files decoded completely through FFmpeg with `-xerror`.
- Extracted classic/cinematic frames were visually inspected. Speech and music
  contain nonzero audio; mixed audio spans exactly the video duration. Independent
  faster-whisper transcription recovered the Polish story but made errors in
  proper names and Latin words. It is a diagnostic check, not a listening-quality
  approval. Review the voice and balance before an external presentation.
- Cinematic style export reused all six base visuals and the audio; six caption
  layers were rendered. The subsequent scene-2 motion edit reused five visuals,
  five caption layers and the audio; exactly one visual/caption pair was rendered.
- Local job times after the image-review iteration: classic 28.327 s, cinematic
  42.912 s, one-scene edit 26.327 s. **These are warm-cache demo runs**, not a new
  cold-export benchmark. See the separate 200-scene benchmark for its methodology.
- Final backend regression suite: **50 passed**. Frontend: nine tests, TypeScript
  and production build passed; lint has zero errors and two existing local-image
  warnings.
- Initial browser verification on 2026-12-02 was blocked by tool failures. On
  2026-12-03, the desktop UI was exercised successfully from project creation and
  essay entry through story generation, photo review, narration-based durations,
  music volume, both subtitle previews, and a prompt applying zoom/split/music
  changes. After recovery from a browser-tool stall, **Render video** completed
  the edited seven-scene export, and the result played in the UI with audio enabled.
  A temporary draft-playback warning occurred; manual import and download/save
  actions remain unverified in this pass.
  See [the end-user acceptance report and recording](END_USER_ACCEPTANCE.md).
- Live ElevenLabs/OpenAI/YouTube calls were not tested: no credentials are
  configured. The delivered Copernicus film uses local speech, Commons and local music.

Friendly local copies are in `storage/demos/copernicus/`:
`kopernik-napisy-klasyczne.mp4`, `kopernik-napisy-filmowe.mp4`, and
`kopernik-zmiana-sceny-2.mp4`, each with its own `.credits.txt` file. Byte-for-byte
checksums were compared against the verified exports when making these copies.

Later follow-ups add [reviewed prompt editing](REVIEWED_PROMPT_EDITING.md) and
[reliable long-story photo selection](PHOTO_SELECTION.md). These include fresh
tests and separate worker exports; the original stakeholder recording shows the
earlier interface. Current automatic selection reuses limited matches with a
warning instead of failing when unique photos run out. Image relevance still
needs review.
