# Live integration checks — 2026-12-12

These are real provider results from the local editor. They supersede the earlier
unconfigured-account status, but do not establish completion of every integration.
Credentials, token files, private video identifiers and detailed account evidence
remain in ignored local storage.

| Integration | Observed result | Remaining work |
| --- | --- | --- |
| Google OAuth | Valid Desktop client; sign-in completed and the editor displayed the connected channel. The connection survived restarting the API and worker. | Confirm the intended channel before each upload. |
| YouTube upload | The browser queued an 11.067-second technical fixture as private. Upload completed. A separate authenticated videos.list read confirmed private visibility, the exact title/description, and successful processing. | Public release is outside this check. |
| Custom thumbnail | YouTube rejected the selected test thumbnail. A later Studio check showed Intermediate features as Eligible, with phone verification still required. The job retained the uploaded video and warning. | The owner must complete phone verification and confirm Enabled, then explicitly retry the thumbnail. The original API rejection reason was not retained; successful acceptance remains unverified. |
| OpenAI script generation | A real request from the browser-created project failed with HTTP 429. No script was returned. | Resolve the rate/quota restriction using the API account's credits and limits. The HTTP status alone does not distinguish these causes. |
| ElevenLabs voice discovery | Listing voices returned HTTP 401 with provider status missing_permissions. The user supplied a voice ID instead. | Voice-list access is optional when a voice ID is provided directly. |
| ElevenLabs narration | The supplied library voice failed with HTTP 402. A subsequent user-approved standard-voice test with George succeeded: 8.081 seconds of Polish audio and four caption spans, decoded and played in the editor. | George is a temporary test voice retiring on 31 December 2026. Select a supported voice available to the account for continued use; review pronunciation and music balance with real content. |
| GitHub CLI | The first code expired. A fresh manual authorization succeeded as zhanal, and write access to zhanal/AIVE was confirmed. Source push and fresh clone passed after matching its SHA-256 format. | Continue on the current default codex/full-editor branch; see GIT_REPOSITORY.md for history conversion and the backup. |

## Reproducible evidence

- Live AI test project: `8abf54de610d4c239229d5490ed35d36`.
- Script job: `ed29750a9d12412586d0e6c4775158b8` (failed, HTTP 429).
- YouTube publishing job: `302683e296924ae592d350fbca0c0acd` (completed with a
  thumbnail warning), using the previously decoded four-scene import fixture.
- `.logs/live-integrations-20261212/jobs-verification.json` records saved job
  outcomes without credentials.
- `.logs/live-integrations-20261212/youtube-video-verification.json` records the
  actual remote privacy, metadata, processing state and private video identifier.
- The exported source is 11.066667 seconds; YouTube's contentDetails duration is
  reported at whole-second precision as `PT12S`.

The OpenAI result was not replaced by a claimed AI success. A short manually
written Polish sentence was used solely to test ElevenLabs independently. Neither
failed AI request was automatically retried, and the Copernicus demo was not edited.

## Error feedback improvement

The live failures exposed an overly generic recovery message. The backend now
maps recognized OpenAI error codes to credits, spending limits, usage allowance
or temporary rate limiting. Unknown HTTP 429 responses retain both possibilities.
ElevenLabs HTTP 402 now points to payment/plan/voice eligibility rather than only
suggesting a key or network problem. OpenAI edit planning uses the same safe
messages as script generation.

Only fixed, allowlisted explanations and numeric HTTP statuses reach the user.
Provider exception text and arbitrary error-code strings are not copied into
messages. Existing paid-request retry behavior is unchanged. Historical job
errors remain as originally recorded; the improved explanations apply to future
attempts. Regression tests exercise actual SDK/HTTP error objects, one-request
behavior, client cleanup, response-text privacy and absence of an audio artifact
after a rejected request.

Validation: the README Windows backend-test command passed **73 tests in 61.16
seconds** after these changes. No frontend code changed or frontend tests were
rerun during this follow-up. No additional paid request was made to retest the
blocked accounts.

See [INTEGRATIONS.md](INTEGRATIONS.md) for account setup and recovery steps.

## Browser and read-only diagnosis follow-up

The OpenAI API dashboard displayed an add-credits prompt. This supports a billing
explanation for the failed request, but the original HTTP 429 body was not retained,
so its exact error code remains unknown.

ElevenLabs displayed Free with 10,000 credits remaining. Its current
[API pricing FAQ](https://elevenlabs.io/pricing/api) explicitly excludes Voice
Library voices from API use on Free. This is a likely explanation for the selected
library voice's HTTP 402, not a recovered error message from the failed request.
Read-only GET checks of the selected voice and user subscription both returned
HTTP 401 / missing_permissions on 12 December. The configured key cannot confirm
those details. Neither check generated audio or spent generation credits. Safe
results are in the ignored local file
`.logs/live-integrations-20261212/elevenlabs-readonly-diagnostics.json`.

The editor now includes the Free-plan/Voice Library distinction in HTTP 402
guidance. It keeps numeric thumbnail HTTP status and allowlisted YouTube failure
reasons, with guidance for eligibility, invalid images, limits and temporary
service failures. Arbitrary response messages and unknown reason strings are
excluded. Contract tests exercise a successful thumbnail, known and malformed
errors, retained video receipts, JPEG upload, and a worker-level repeat that performs
only the thumbnail request. The API still rejects a new publishing job for an export
with a remote video ID; completed-upload thumbnail repair uses YouTube Studio.
This does not turn the earlier rejected live thumbnail
into a successful check; its original reason remains unknown.

## Successful standard-voice check

After the user explicitly chose to test an eligible standard voice, the real
worker generated a 106-character Polish test sentence with George
(`JBFqnCBsd6RMkjVDRZzb`) and `eleven_multilingual_v2`. The request was submitted
through the local API, not the browser's Generate narration button. The job
completed with `cached: false` and applied its audio and four caption spans to
the new **ElevenLabs — standard voice check** project.

- Job `8dd4f3c3e942443c8f195eca5a26fe26` completed successfully.
- MP3: 44.1 kHz, mono, 130,446 bytes, 8.080544 seconds.
- Caption text matches the input script; spans are ordered and within the audio
  duration to millisecond rounding. Full FFmpeg decoding passed.
- The browser displayed the selected narration and all four captions. Playback
  advanced to 7.859944 seconds with audio unmuted and no media error. This verifies
  playback, not a human listening assessment of Polish pronunciation.
- Safe evidence: `.logs/live-integrations-20261212/standard-voice-verification.json`.
  Listening copy: `storage/demos/integrations/elevenlabs-george-pl.mp3`.

George is the temporary local default for testing. The provider's
[Default voice notice](https://elevenlabs.io/docs/help-center/product/voices/my-voices/what-are-default-voices)
says these voices expire on **31 December 2026**; the replacement Infinity voices
are Voice Library voices, so API plan eligibility still matters. This success does
not establish access to the previously requested Robert voice or resolve OpenAI
billing and YouTube thumbnail eligibility.

Validation after the recovery changes: **80 backend tests passed in 52.96 seconds**.
The successful ElevenLabs call and browser playback are separate live evidence;
the automated suite uses mocked provider responses and spends no API credits.

The saved narration was subsequently used through the browser to export a
three-photo film with original ambient music at 8%, reviewed Polish motion/style
commands, and cinematic/classic captions. Both 8.1-second landscape MP4s passed
full decoding; cinematic browser playback finished and its download hash matched.
The second export reused every visual scene and the audio mix. No new ElevenLabs
request was made. See [the complete film check](BROWSER_ACCEPTANCE.md#real-elevenlabs-narration-in-a-complete-film-on-2026-12-12)
for the preparation boundaries, job IDs, dimensions, frame review and audio levels.

## Repository destination selected

On 12 December the user selected **zhanal/AIVE** as the destination for the finished
project. The local `origin` now points to `https://github.com/zhanal/AIVE.git`;
the earlier repository is retained as `previous-origin`. Setup/clone links, the
workspace source link and the Commons client contact URL use the selected repo.
The frontend production build, including TypeScript checks, passed after this
link change. These local updates do not establish a successful push.

The latest read-only check still identified GitHub CLI as `s25717`, with
`push: false` for both repositories. CLI authorization as an account that can
write to `zhanal/AIVE` remains necessary. The previous device code expired and
must not be reused.

The subsequent fresh device authorization completed successfully as **zhanal**.
Write permission was confirmed. The first push exposed an algorithm mismatch:
local SHA-1 versus the remote's advertised SHA-256. A verified conversion preserved
all 15 commits' metadata/order and all 95 current files, then pushed successfully.
The same checkout now uses SHA-256, tracks the remote branch, and keeps its original
metadata backup. A fresh source-only clone matched the pushed tree. See
[GIT_REPOSITORY.md](GIT_REPOSITORY.md). Earlier failed-access observations above
remain historical, not the current account state.

## Remaining account gates confirmed in the browser

The OpenAI billing page confirmed no available API balance and an unfinished
subscription-credit activation flow. An offer alone does not establish a grant.
Account amounts and organization identifiers are kept out of this public report.
The owner needs to complete the account-side activation and verify the receiving
organization's balance before another script request. No paid request was retried.

YouTube Studio → Settings → Channel → Feature eligibility showed Standard features
as **Enabled** and Intermediate features as **Eligible**. Expanding Intermediate
features listed custom thumbnails and videos over 15 minutes, with **Verify phone
number** as the remaining requirement. This confirms a current eligibility gate,
not the exact body of the earlier API rejection. The verification form was not
submitted and no phone number or code was entered.

The account owner must complete these steps before the outstanding OpenAI script
and custom-thumbnail checks can succeed. No new video upload or thumbnail retry
was made during this read-only diagnosis. Safe point-in-time account observations
are stored locally in the ignored
`.logs/live-integrations-20261212/account-gates.json`.
