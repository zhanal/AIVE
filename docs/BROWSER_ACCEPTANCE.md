# Browser acceptance follow-up — 2026-12-11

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

## Remaining acceptance work

1. Manually import a new image, audio file and video using **Import media**, then
   verify their library entries and previews. The prepared empty project avoids
   modifying the demonstration projects. File-choice automation is the remaining
   obstacle to this browser check; HTTP imports were verified separately.
2. Configure and verify real OpenAI and ElevenLabs calls, then connect a YouTube
   account and review an actual private test upload. These require the user's
   credentials/account access; see [INTEGRATIONS.md](INTEGRATIONS.md).
3. Give the signed-in GitHub account repository write access or sign in with an
   account that has it, before pushing the local source commits.

This evidence does not establish completion of the full external-provider flow.
