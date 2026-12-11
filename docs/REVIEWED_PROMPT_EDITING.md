# Reviewed editing prompts and preview playback

This follow-up adds a review step to prompt editing and fixes the draft player's
handling of interrupted media requests. The existing Copernicus demos are preserved.

## Use the new flow

1. Open a project with scenes, then **Story & sound**.
2. Leave **Prompt interpreter** on **Local commands** and enter:

   ```text
   Proszę przybliżyć drugą scenę, ustawić muzykę na 8% i włączyć napisy filmowe.
   ```

3. Click **Review proposed edits**. A background job prepares a list of supported
   commands and the scene count before/after. It does not change the project.
4. Inspect the commands, then click **Apply reviewed edits**. Dismiss the plan if
   it is not what you intended. Scene numbers refer to the order after each command.
5. Play the draft and export the film. If you edit the project after preparing a
   plan, prepare a new plan; both UI and API reject stale application.

Local mode understands the existing explicit commands plus common Polish polite
forms, infinitives, ordinal scene numbers from first to tenth, and conjunctions
between supported actions. It is not a general language model. Vague requests,
unsupported effects, and invalid scene numbers produce an error, not partial edits.
Already-valid commands retain literal photo names, including words such as “and”.

## Optional OpenAI interpretation

The OpenAI choice is available when `OPENAI_API_KEY` is configured in the existing
local `backend/.env`. Restart the API and worker after configuration. Never put
credentials in the frontend or commit them. No key is required for local commands.

`OPENAI_EDIT_MODEL` optionally selects an edit model; otherwise the existing
`OPENAI_MODEL` is used. Use a model available to your account that supports the
Responses structured-output API. Model availability and live interpretation quality
have not been checked here because this machine has no OpenAI key configured.

The request, scene descriptions and image names/IDs are sent to OpenAI. Media
bytes, credentials and local file paths are not included. The model returns only
candidate commands or a clarification. There is no model-generated code execution,
publishing, deletion or silent paid retry. The ordinary command executor validates
the proposed actions and bounds before a plan can be reviewed. Image searches are
deferred until application; matching and historical accuracy still need review.

Supported operations remain zoom in/out/still, move, split, music level, caption
style, replacement with an imported image, and Commons image search. Requests for
other operations require clarification rather than pretending they were performed.

## Why playback changed

A browser may reject a pending `play()` request when the user pauses, seeks, changes
the scene, or replaces the audio source. Previously all rejections were described
as blocked playback. The controller now tracks one in-flight request per media
track, ignores intentional interruption/stale results, pauses retired elements,
and reports genuine permission or media failures. It does not repeatedly seek
while a play request is pending. A real failure stops draft playback for a retry.

## Verification and limits

- Backend suite: **60 passed** before the final literal-filename refinement;
  the affected prompt/API suites then passed **20 tests**, including the added
  filename regression. No test failures remain.
- Frontend: **13 tests passed**, production build and TypeScript passed; lint has
  zero errors and the two existing local-image warnings.
- The first build hit a generated-cache compiler startup failure. A fresh `.next`
  build succeeded; the previous cache is preserved under `.logs/next-before-reviewed-edits`.
- Real API/worker acceptance used the separate **Prompt review — acceptance**
  project, with two imported photos, Polish local speech and ambient music. Preparing
  a plan left the saved project unchanged; applying it set scene 2 to zoom out,
  music to 8%, and subtitles to classic.
- The worker exported **23 seconds, 1920 × 1080, 30 fps, 690 frames**, H.264/AAC.
  Full FFmpeg decoding passed. An HTTP attachment download matched the stored MP4
  byte for byte. Evidence: `.logs/progress-review/worker-verification.json`.
- An initial test-copy export correctly rejected an imported WAV without scene
  timing provenance. Rebuilding local narration in the isolated project resolved
  this test setup issue. The original Copernicus project remained unchanged.
- Browser verification was initially blocked by an unavailable embedded browser
  and a Windows PIN/lock screen. The subsequent
  [browser acceptance follow-up](BROWSER_ACCEPTANCE.md) verifies reviewed edits,
  playback, manual library-photo replacement and completed MP4 download. New-file
  chooser imports remain unverified.
- OpenAI translation is covered by contract/validation tests only. No paid calls
  were made. Automatic image ranking is unchanged in this follow-up.

## Implementation and learning

- `prompt_plans.py`: translate intent, then validate with the same executor used
  for actual edits. Separating a proposal from a mutation makes results reviewable.
- `main.py` / `worker.py`: bind application to the server's stored plan and project
  version. This is optimistic concurrency: an older plan cannot overwrite newer work.
- `PromptEditor`: display the exact commands and let the user apply or dismiss them.
- `preview-media.ts`: distinguish an expected asynchronous interruption from an
  actual failure. Regression tests exercise pause/seek, permission failure, retry,
  source replacement and late promise completion.

The later browser follow-up also corrects the applied-plan confirmation:
`PromptEditor` checks for the matching edit job's applied result, so the version
change caused by successful application no longer looks like an outdated proposal.
