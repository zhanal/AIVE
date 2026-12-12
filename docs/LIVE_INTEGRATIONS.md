# Live integration checks — 2026-12-12

These are real provider results from the local editor. They supersede the earlier
unconfigured-account status, but do not establish completion of every integration.
Credentials, token files, private video identifiers and detailed account evidence
remain in ignored local storage.

| Integration | Observed result | Remaining work |
| --- | --- | --- |
| Google OAuth | Valid Desktop client; sign-in completed and the editor displayed the connected channel. The connection survived restarting the API and worker. | Confirm the intended channel before each upload. |
| YouTube upload | The browser queued an 11.067-second technical fixture as private. Upload completed. A separate authenticated videos.list read confirmed private visibility, the exact title/description, and successful processing. | Public release is outside this check. |
| Custom thumbnail | YouTube rejected the selected test thumbnail. The job retained the uploaded video and showed a warning. | A successful thumbnail still needs verification with an eligible channel; the underlying rejection reason was not retained by this run. |
| OpenAI script generation | A real request from the browser-created project failed with HTTP 429. No script was returned. | Resolve the rate/quota restriction using the API account's credits and limits. The HTTP status alone does not distinguish these causes. |
| ElevenLabs voice discovery | Listing voices returned HTTP 401 with provider status missing_permissions. The user supplied a voice ID instead. | Voice-list access is optional when a voice ID is provided directly. |
| ElevenLabs narration | A real Polish test sentence with the supplied voice failed with HTTP 402. No narration file was produced. | Check API credits, subscription and whether the voice is available under that plan. Successful speech/timing remains unverified. |
| GitHub CLI | The browser account is the intended new account, but the device-authorization button remained disabled. The CLI login had not completed at the time of this check. | Complete device authorization and then recheck repository write permission. |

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
