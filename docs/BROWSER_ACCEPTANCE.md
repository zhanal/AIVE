# Browser acceptance follow-up — 2026-12-11 and 2026-12-12

Latest result: the six files present after the manual import handoff were used
successfully in a four-scene, narrated landscape export on 12 December. The
file-selection gesture itself was not observed. The earlier failed automation
attempt below is retained as dated evidence, not a current empty-library state.

## Browser checks on 2026-12-11

This follow-up used the actual local interface and the existing separate
**Prompt review — acceptance** project. The stakeholder Copernicus projects and
recording were not edited. The in-app browser became available again; a Windows
desktop unlock was not needed for the checks below.

| Check | Observed result |
| --- | --- |
| Create a project | Created **Browser acceptance — manual media** through the sidebar. |
| Import new files | Import media opened a multiple-file chooser. Assigning a photo and MP4 through the automation failed; the library still contained zero files after recovery. This check is incomplete, not evidence that the app rejects normal imports. |
| Review a Polish prompt | Requested zoom on scene 1, music at 9%, and cinematic subtitles. The plan displayed the three commands while current settings remained at 8% and classic. |
| Apply the plan | Clicking Apply changed music to 9% and selected cinematic subtitles. The saved job confirms application. |
| Applied-plan feedback | Fixed the confusing outdated-plan message after successful application. After rebuilding and reloading, the interface says the changes were applied and offers a new review or dismissal. |
| Draft playback | Narration and music both advanced to about 5.2 seconds with readyState 4 and no media error. Seeking and changing subtitle style stopped playback without the previous blocked-playback warning. This is not a listening-quality assessment. |
| Manual photo replacement | Selected the imported Copernicus portrait for scene 2, saved, then rebuilt narration through the UI. The selected photo remained manual and unchanged. |
| Portrait export | Selected 9:16 and clicked Render video. The worker completed an export, which appeared in the completed-export selector. |
| Export playback | Played the result with audio enabled. Browser media state showed 23-second duration, advancing playback, readyState 4, and no media error. |
| Download MP4 | Clicked the download link and received a completed browser download. The saved file's SHA-256 matches the stored export. |
| Desktop layout | Checked the desktop layout with a viewport override; the effective CSS viewport was 1309 × 818 and document width 1295, without horizontal overflow. The override was reset afterwards. |

## Verified artifact and implementation

- Project: `a9af281a3f0b40f3b11b720f25f170a1`.
- Render job: `4a5cb2e6f3164e0a8a13042b0f2f1b48`.
- MP4: **1080 × 1920, 30 fps, 690 frames, 23 seconds, H.264/AAC**.
  Both streams span 23 seconds; full FFmpeg decoding with `-xerror` passed.
- Browser-saved file: `Downloads/video-4a5cb2e6f3164e0a8a13042b0f2f1b48.mp4`,
  **7,096,669 bytes**, SHA-256
  `ddd0ccc21ef4cd9bb8408fa13fdb0c5137cf2b06393c99032116ff8fd45469df`.
- Detailed local evidence: `.logs/browser-acceptance-20261211/verification.json`.
- `PromptEditor` now derives applied-plan feedback from a matching prompt-edit
  job whose result says it was applied. A proposal with a mismatched project
  version still cannot be applied. Production build/TypeScript and touched-file
  lint passed after the change; the revised message was then verified in-browser.
- The previous full suites remain 68 backend and 13 frontend passing tests. No
  backend logic changed in this follow-up, and those full suites were not rerun.

The useful distinction for a junior developer: a version mismatch is expected
after a successful edit. It is not by itself proof that an unapplied proposal went
stale. Use the completed operation's result to explain what happened to the user,
while retaining server-side version checks to prevent overwrites.

## Imported-media workflow on 2026-12-12

After the manual handoff, **Browser acceptance — manual media** contained three
10-second videos (landscape, portrait and square), one image, an 8-second music
file, and an 11.053-second narration. All six were visible in the library. This
confirms the resulting imported assets; it does not retroactively establish a
successful automated file-choice action.

Through the actual interface:

1. Played the video and narration library previews; both advanced with loaded
   data and no media error.
2. Added the three videos and image to a four-scene sequence; selected **Fit all
   scenes to narration / target** and **16:9 Landscape**.
3. Selected the imported narration and background music, with music at 12%.
   This fixture uses English speech; the separate Copernicus demo uses Polish.
4. Ran **Transcribe narration**. Local faster-whisper produced four timed captions.
5. Clicked **Render video**, waited for completion, and played the exported MP4
   with audio enabled. Its playback advanced beyond five seconds without a
   browser media error.
6. Clicked **Download MP4** and verified the completed download against the export.

Artifact evidence:

- Project: `a054fb1531624687bdea33025b467d4d`.
- Render job: `1d2a68c8e5fb4a13bbb6a34fe0ecdcad`.
- MP4: **1920 × 1080, 30 fps, 332 frames, 11.066667 seconds, H.264/AAC**.
  The audio lasts 11.053021 seconds; the video extends by less than one frame.
  Full FFmpeg decoding with `-xerror` passed.
- Four visual segments and four caption layers were rendered; audio was mixed
  and compatible video segments were assembled using stream copy.
- Browser-saved file: `Downloads/video-1d2a68c8e5fb4a13bbb6a34fe0ecdcad.mp4`,
  **449,141 bytes**, SHA-256
  `be6972e007c6617c6ff34b11a053005c4bef08f4956584021def0f435f35c1b7`.
- Detailed local evidence: `.logs/browser-import-acceptance-20261212/verification.json`.
- The README command `powershell.exe -NoProfile -ExecutionPolicy Bypass -File
  .\scripts\Test-Backend.ps1` passed **68 tests in 51.13 seconds** using its
  project-local temporary directory. No application code changes were needed for
  this follow-up. The frontend suite was not rerun in this documentation update.

## Copernicus visual review on 2026-12-12

Sampled ten frames at 0, 5, 10, 15, 20, 30, 40, 50, 60 and 70 seconds from
`storage/demos/copernicus/kopernik-demo-email.mp4` (73.9 seconds, 1280 × 720).
The samples show readable Polish cinematic subtitles and all six illustrations.
The Kraków illustration remains a narrow doorway view with large side bars and
would benefit from editorial replacement. This sparse review does not establish
frame-by-frame quality, historical accuracy, or exact audiovisual synchronization.
The review session could not consume the returned audio, so no listening-quality
judgment is claimed. The existing stakeholder film was not changed.

## Remaining acceptance work

1. Complete successful OpenAI and ElevenLabs generation after resolving the live
   HTTP 429 and 402 responses. OAuth and a private YouTube upload now passed;
   custom thumbnail acceptance remains outstanding. See the later
   [live checks on 12 December](LIVE_INTEGRATIONS.md) and
   [INTEGRATIONS.md](INTEGRATIONS.md).
2. Give the signed-in GitHub account repository write access or sign in with an
   account that has it, before pushing the local source commits.
3. Listen to the Polish narration and music together, and review the historical
   relevance and framing of the automatically suggested illustrations.

This evidence does not establish completion of the full external-provider flow.
