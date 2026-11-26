# Make your first video

## 1. Start and create a project

Start the API, worker, and frontend using the README. Open `http://127.0.0.1:3000`.
Enter a project name in the left sidebar and click **Create project**. You can
rename it in the large title field. Click **Save project** to save manual edits.
Starting a job saves your draft first. Unsaved changes are kept during polling;
switching projects asks whether to discard them.

## 2. Import and arrange

In **Media & sequence**, use **Import media** to select local files. Supported
extensions are shown in the import area. Files are copied into project storage;
their original locations are not modified. Invalid media is rejected rather than
accepted solely because its extension looks correct.

Click **Add to sequence** on a video or photo. The sequence can contain 0–200 scenes;
the same source can appear several times with independent trims. Each occurrence
keeps its identity and settings when moved. To rearrange it:

- Drag its grip onto another row to take that row's position.
- Enter a position in **Move to**, then press Enter or leave the field. Escape
  cancels the entry; invalid positions leave the sequence unchanged.
- Use the up/down arrows, or focus the grip and press **Alt + ↑ / ↓**, **Home**
  (first position), or **End** (last position).

Use × to remove a clip without deleting its source. Click **Save project** to
persist the new order. A video's **Start** is the trim-in time. **Edit scene** lets
you replace its source or choose Still / Slow zoom in / Slow zoom out for a photo.
Replacing a source resets its trim start and motion; review its duration.

New projects use **Independent scene durations**: each Duration determines that
scene's length and the film is their sum. A duration rounds up to a 30-fps frame.
Changing one scene does not stretch the others. Narration longer than the film
requires extending scenes; shorter narration is padded with silence.

Older projects retain **Fit all scenes to narration / target**. In that mode,
Duration is usable capacity; lengths are distributed proportionally and photos
can be extended. A change can therefore affect several scene lengths.

Choose **9:16** or **16:9**, and either a centered crop or fitting with black bars.
The film must total 2–1800 seconds. In Fit mode without narration, choose the
target duration; with narration, its measured duration controls the export.
If footage is too short,
add a photo or more footage, increase selected clip durations, or shorten narration.

Use **Play draft** and **Preview position** above the editor for an immediate
source-based preview. Changing a setting pauses playback for review. This preview
does not create an export job; exact subtitles and final audio balance should be
checked in the rendered MP4.

## 3. Script, voice, and music

In **Story & sound**, write your script or enter a topic and generate a draft with
OpenAI. Choose the spoken language. Generate narration with ElevenLabs after
configuring its key and voice ID, or select an imported recording. Preview the
recording using the audio player.

Choose background music and adjust its volume. A starting music level of 12% is a
convenience, not an audio-quality guarantee; listen to your export. Music loops and
fades at the end. **Music start (seconds)** delays its start on the timeline.
The source audio of visual clips is muted. You can select a video's
audio explicitly as narration or music.

Changing script text does not change a previously generated recording. Generate
new narration when the words change. Paid calls are explicit actions; the editor
does not repeatedly call providers while you type.

## 4. Captions

ElevenLabs narration includes timing data. Imported narration needs **Transcribe
narration**, or manually entered captions. First transcription downloads a local
model and can take longer. Set the correct spoken language, check the words, and
edit start/end times as needed. A caption must end after it starts.

Captions are bound to the narration they describe. Choosing a new narration clears
the old selection's draft captions and loads that file's saved captions when
available. The renderer rejects mismatched timing sources. Turn **Include captions**
off if you want a video without subtitles.

## 5. Render and review

In **Export & publish**, click **Render video**. Watch the job phase and progress.
The app queues a snapshot of your saved project. Later edits do not change a
running render. If another operation is active, wait or cancel it first.

When the render completes, play the preview and inspect the full video. Use
**Download MP4** to save a copy. Earlier completed exports stay in the selector;
changing the output format requires another render. Exports use 1080p H.264 video
at 30 fps and AAC audio in an MP4 container.

The selected export reports scenes reused/rendered, caption layers rendered, and
audio reuse. Unchanged content is cached. Editing one photo normally rebuilds one
scene, then assembles the complete MP4 without re-encoding its other scenes.
Caption timing and duration changes may affect additional layers. See the
[four-slide demo](INCREMENTAL_RENDERING.md) for a reproducible example and limits.

## 6. Publish deliberately

Follow `INTEGRATIONS.md` to connect YouTube. Select the exact completed export you
want, enter metadata and visibility, and review the upload summary. The default is
private. Click **Upload to YouTube** only after checking the displayed channel.
The background worker handles the transfer and stores the resulting video link.

## Errors, retries, and restart

- **Worker offline:** start `scripts/Start-Worker.ps1`. Editing still works.
- **Backend unavailable:** start the API, check `/health`, and verify the frontend
  environment points to port 8000. Refresh job history before repeating a request
  whose response was lost.
- **Project changed:** another operation saved a newer version. Your draft is kept;
  review it before choosing **Reload saved version**, which discards the draft.
- **AI result not applied:** retrieve it from job history using **Use this result**.
  The app keeps the result rather than overwriting intervening edits.
- **No speech detected:** choose a recording with audible speech, check language,
  or turn captions off. Instrumental music is not narration.
- **Render failed:** read the job error. Common causes are insufficient footage,
  missing files, invalid trim times, or missing captions for selected narration.
- **Cancellation:** queued jobs stop immediately; FFmpeg jobs terminate their child
  process. Network calls and model loading can take time to return. A completed paid
  result may still be retained. Completed exports are not deleted by cancellation.
- **Worker stopped:** running jobs become failed on next start, with an interruption
  message. Review possible external results before retrying AI or publishing work.
- **Upload interrupted:** retry the saved upload with unchanged metadata/account.
  Do not create new exports merely to bypass duplicate protection.

This version keeps local media and completed exports. Remove or archive projects
only using a future documented management feature; do not delete files from an
active project's storage manually. Source quota does not include completed exports,
so monitor available disk space during large sessions.
