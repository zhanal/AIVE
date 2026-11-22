# Smaller MVP: scope and acceptance criteria

## Intended user and result

One person working locally can turn a few clips into a 30–60-second vertical
video, with an editable narration script, one synthetic voice, subtitles, and
optional background music. They can preview and download the result.

These are planned requirements, not features already implemented in Stage 1.

## Initial media contract

- 3–8 uploaded clips per project.
- MP4 containers with H.264 video; inspect actual streams with ffprobe.
- Up to 100 MiB per clip and 500 MiB total per project.
- At most 120 seconds per source clip and at most 1920 pixels on either axis.
- Landscape and portrait clips are allowed; normalize to one output preset.
- User-defined order, simple cuts, and a fixed center-crop policy.
- Source audio is muted; use narration and optional background music.
- Require enough usable footage to cover narration. Explain insufficient
  footage instead of silently looping clips or cutting off speech.
- Final export: 1080 x 1920, 30 fps, MP4 with H.264 video, AAC audio, and burned-in
  subtitles. Final duration must be between 30 and 60 seconds.

Enforce limits when uploads and rendering are implemented. This deliberately
does not promise support for every file labelled `.mp4`.

## Completed workflow, when the MVP is finished

1. Create a project and upload valid clips.
2. Arrange clips in a simple list.
3. Enter a script manually or generate a draft, then review and save it.
4. Generate narration and derive subtitle timings from the provider response.
5. Start a render and observe its persistent status.
6. Preview and download the MP4.
7. Receive a useful explanation if processing fails and explicitly retry.

## Boundaries

One local user, one worker, one voice, one template, and local storage. SQLite
will store metadata and job state, while media stays on disk. API credentials
belong on the backend. No Docker or n8n is required.

Later milestones may add images, transcription of uploaded audio, horizontal
exports, a timeline editor, automatic shot selection, user accounts, cloud
storage, public hosting, and YouTube publishing.

## Sample media plan

`scripts/Create-SampleClips.ps1` creates three ten-second synthetic color clips
in landscape, portrait, and square formats. These prepare Stage 2 without
downloading copyrighted media. Later, use your own footage or files with a
documented license. Keep media under the ignored `storage/` directory; do not
commit large uploads or exported videos. Commit the generation script instead.
