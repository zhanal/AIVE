# Configure OpenAI, ElevenLabs, and YouTube

Setup instructions checked against the implementation and official documentation
on 2026-11-23. Dashboard labels can change; use the linked official guides if a
screen differs.

The editor runs locally without paid API keys. Import your own recording, write
a script, transcribe locally, and export first. Configure only the services you
intend to use. API subscriptions and usage charges are separate from Codex.

## Local configuration

In this checkout, open `C:\Users\zhane\projects\kasipkerlik\ai-video-editor`
in VS Code and edit `backend/.env`. This file already exists. Use
`backend/.env.example` as a reference without
overwriting an existing `.env`. Real credentials must stay out of Git, screenshots,
browser variables, issues, and chat. Restart **both FastAPI and the worker** after
editing the file. The frontend receives only configured/not-configured flags.

Fill in the existing entries; leave unrelated settings alone:

```dotenv
OPENAI_API_KEY=your_actual_openai_key
OPENAI_MODEL=gpt-6.2-sol
ELEVENLABS_API_KEY=your_actual_elevenlabs_key
ELEVENLABS_VOICE_ID=your_selected_voice_id
ELEVENLABS_MODEL=eleven_multilingual_v2
```

The `your_...` values above are placeholders, not working credentials. An API key
authorizes requests against your account; a voice ID selects a voice and is not
a password. The Google JSON file identifies your OAuth application; the later
browser sign-in grants access to your YouTube channel. Keep both Google client
and generated token files private. Git ignore rules cover these local files.

## OpenAI scripts

1. Sign in to the [OpenAI API platform](https://platform.openai.com/). Create or
   select a project named `AI Video Editor`.
2. Check the project's available API credits/billing. Eligible ChatGPT subscribers
   may have an API-credit benefit to claim; verify your account's eligibility.
   In the project's **Limits**, choose a small test budget and enable **Enforce
   a hard limit** if you want requests stopped at the tracked limit. Alerts alone
   do not stop requests, and enforcement can slightly overshoot.
3. Open [API keys](https://platform.openai.com/api-keys), select the intended
   project, and create a secret key named `video-editor-local`. If restricting
   permissions, allow requests to `/v1/responses`. Paste the key into
   `OPENAI_API_KEY` in `backend/.env` and save the file.
4. Keep `OPENAI_MODEL=gpt-6.2-sol`, or use another model available to your project that
   supports Responses API structured outputs.
5. Restart the backend and worker. Open **Story & sound**, enter a topic, select
   the language and target duration, then click **Generate script**.
6. Review facts and wording before generating narration. The response is saved
   in job history even if an intervening edit prevents it replacing your draft.

A displayed subscription-credit offer is not an available API balance until
activation finishes. In the benefit flow, verify the intended receiving API
organization, confirm the link yourself, then check its billing balance before
retrying script generation. If setup is unavailable, check the official benefit
requirements, including matching account email and ownership of the receiving
organization. Do not assume that signing in or starting the link issued credits.

The adapter uses typed structured output (`title`, `narration`), bounded output,
`store=false`, and no automatic paid retry. Your topic and language/duration
instructions are sent to OpenAI. Rendering does not send video to OpenAI.

References: [API quickstart](https://developers.openai.com/api/docs/quickstart),
[project keys and spend controls](https://help.openai.com/en/articles/9186755-managing-projects-in-the-api-platform),
[API-credit benefit](https://help.openai.com/en/articles/20001626-api-credits-benefit-for-eligible-chatgpt-subscriptions),
[structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs),
[configured model](https://developers.openai.com/api/docs/models/gpt-6.2-sol).

## ElevenLabs narration

1. Sign in to ElevenLabs and open [API keys](https://elevenlabs.io/app/developers/api-keys).
   Create a user key named `video-editor-local`, permit text-to-speech, and set a
   credit quota suitable for your test. Confirm the account has available credits.
   Paste it into `ELEVENLABS_API_KEY` in `backend/.env`.
2. Open **My Voices**, choose a voice available to your account, and use its
   three-dot menu → **Copy voice ID**. If choosing from the Voice Library, first
   add the voice to your account. Use a voice you have permission to use. Check
   **API** eligibility as well as website playback: the Free plan does not permit
   Voice Library voices through the API, even when credits remain. Choose a voice
   eligible for your plan or review the subscription before generating narration.
3. Paste the ID into `ELEVENLABS_VOICE_ID`. The app also accepts it in the workspace.
   Keep `ELEVENLABS_MODEL=eleven_multilingual_v2` for the first check.
4. Restart the API and worker. Review the script and click **Generate narration**.
5. Listen to the result. The app stores the MP3 and character-alignment captions.

The script is sent to ElevenLabs. Repeating the same script, voice, and configured
model reuses the saved result when its file still exists. A changed script needs
new narration; changing text alone does not modify existing audio. A paid request
already in flight may finish after cancellation; the result is kept locally.

The current checkout uses George as a **temporary tested default**. ElevenLabs
[retires its older Default voices on 31 December 2026](https://elevenlabs.io/docs/help-center/product/voices/my-voices/what-are-default-voices).
Do not treat that choice as a permanent Free-plan solution. Before the retirement,
select a supported voice with API access under your account's plan and update the
voice ID; existing saved audio does not need regeneration merely because the
provider retires its source voice.

References: [API keys and quotas](https://elevenlabs.io/docs/overview/administration/workspaces/api-keys),
[copy a voice ID](https://elevenlabs.io/docs/help-center/technical/how-do-i-find-the-voice-id-of-my-voices-via-the-website-and-api),
[API plan eligibility](https://elevenlabs.io/pricing/api) (checked 12 December 2026),
[text-to-speech with timestamps](https://elevenlabs.io/docs/api-reference/text-to-speech/convert-with-timestamps).

## Local faster-whisper captions

No API key is required. `WHISPER_MODEL=base` uses CPU/int8 inference with two CPU
threads. First use downloads model files from the upstream model repository into
`storage/models`. Later jobs reuse the cache. Windows can warn that symlink caching
is unavailable; this is not a reason to run the app as administrator.

Choose the spoken language and narration source, then **Transcribe narration**.
Review the text and timestamps. Automatic transcription can make mistakes,
especially with names, music, noise, or the wrong language. Transcription runs on
this computer; the media file is not uploaded to a transcription API.

Reference: [faster-whisper project](https://github.com/SYSTRAN/faster-whisper).

## YouTube OAuth and publishing

1. Confirm that your Google account has the YouTube channel you intend to use.
   In [Google Cloud Console](https://console.cloud.google.com/), create/select a
   project named `AI Video Editor`. Under **APIs & Services → Library**, enable
   **YouTube Data API v3**.
2. Open **Google Auth Platform → Branding**, then **Get started** if prompted.
   Set the app name and your support/contact email. For a personal Google account,
   choose **External** as the audience. Review Google's terms yourself.
3. Keep the app in **Testing**. Under **Audience → Test users**, add the exact
   Google account you will use to connect the channel.
4. Under **Data Access → Add or remove scopes**, add the two scopes used by this
   app: `https://www.googleapis.com/auth/youtube.upload` and
   `https://www.googleapis.com/auth/youtube.readonly`. Save.
5. Under **Clients → Create client**, select **Desktop app**, name it
   `Video Editor Local`, create it, and download the JSON. This implementation
   expects a Desktop client (`installed` in the JSON), not a Web client. A separate
   YouTube API key is not used by this app.
6. Rename the downloaded file to `google-client.json` and place it at
   `C:\Users\zhane\projects\kasipkerlik\ai-video-editor\storage\private\google-client.json`.
   Check that Windows has not added a second extension. On another checkout,
   the path is `storage/private/google-client.json`. Leave the environment override
   commented out when using this default location.
7. Start the local API on port 8000 and frontend on port 3000. Click **Connect
   YouTube** in **Export & publish**. Sign in yourself and review Google's consent
   screen. The app requests upload and channel-read access.
8. The browser returns to `http://127.0.0.1:8000/oauth/youtube/callback` and then the
   editor. Verify the displayed channel name and ID before uploading.
9. Select a completed export. Enter title, description, visibility, and optional
   image thumbnail. Review the audience and synthetic-content fields for your
   video. Click **Review upload**, inspect the summary, then **Upload to YouTube**.

The default visibility is **private**. Selecting public or unlisted is an explicit
choice. The editor does not upload merely because rendering finishes. A publishing
job uploads automatically after your confirmation; you do not need to use Studio
for the normal transfer. YouTube can still take time to process the upload.

OAuth uses a random, single-use state value, a ten-minute authorization window,
and PKCE. Tokens are stored under `storage/private`; they are not encrypted by this
app. Protect your operating-system account and backups. **Disconnect locally**
removes the local token file; it does not revoke your Google account's grant.
You can revoke the grant from your Google account separately.

Uploads use a durable resumable session. After a network error, retry the saved
upload with the same video, account, title, description, and visibility. The server
is queried for accepted bytes, preventing duplicate chunks. A saved final video
ID prevents another upload of that export. If a session expires or the result is
uncertain, inspect your channel before creating a replacement export/upload.
Thumbnail failure does not hide a successful video upload: the job keeps its link
and reports a warning with the HTTP status and a recognized reason, when available.
Permission failures point to channel/video eligibility, image failures to choosing
another image, and rate limits to waiting. Unknown provider content is not shown.
Once an export has a remote video ID, the API prevents another publishing job for
it. Set a rejected thumbnail in YouTube Studio after resolving the reported issue.
The worker's saved receipt also protects against duplicate video uploads during
recovery. No automatic retry occurs. Custom thumbnails depend on your channel's
eligibility and video type.

For **custom thumbnails** and uploads **longer than 15 minutes**, open YouTube
Studio → **Settings → Channel → Feature eligibility → Intermediate features**.
The status must be **Enabled**. **Eligible** means the verification step is still
available; it does not mean the feature can already be used. The channel owner
completes **Verify phone number** and its SMS/voice-code check. Review the status
again before retrying a thumbnail or uploading a long export. The editor cannot
complete this account verification on the owner's behalf.

Google account consent, quota, organizational restrictions, test-user setup, and
channel eligibility must be verified using your own account. Mock tests cannot
prove these permissions. Do not assume historical API restrictions still apply.
With an External app in Testing, the refresh token for these scopes expires after
seven days; reconnect when required. This is separate from your video's visibility.

References: [desktop OAuth](https://developers.google.com/identity/protocols/oauth2/native-app),
[consent screen and test users](https://developers.google.com/workspace/guides/configure-oauth-consent),
[YouTube project/client setup](https://developers.google.com/youtube/data/quickstart/python),
[refresh-token expiration](https://developers.google.com/identity/protocols/oauth2#expiration),
[video upload](https://developers.google.com/youtube/data/guides/uploading_a_video),
[resumable upload protocol](https://developers.google.com/youtube/data/guides/using_resumable_upload_protocol),
[YouTube feature access and verification](https://support.google.com/youtube/answer/9890437),
[thumbnails](https://developers.google.com/youtube/data/reference/rest/v3/thumbnails/set).

## First configured check

Run the three startup commands from `README.md`, each in its own terminal, then
open `http://127.0.0.1:3000`. The worker must be ready before generating anything.
For the first test, use a short topic such as “A 15-second introduction to my
video-editing portfolio.” Generate one script, review it, generate narration,
listen, add visuals, render, and preview the exported file. Script and narration
generation consume the relevant provider's credits.

Connect YouTube and check the channel before preparing an upload. Use **Private**
for the first reviewed test. The upload button sends the selected video and
metadata to YouTube; connecting the account alone does not upload anything.

| Symptom | What to check |
| --- | --- |
| Key still shown as missing | Save `backend/.env`, then restart both API and worker. |
| OpenAI 401/403 | Correct key/project, Responses permission, and model access. |
| OpenAI 429 | Account quota/credits and rate limits; do not repeatedly retry blindly. |
| ElevenLabs 401/403 | Valid key, text-to-speech permission, selected voice access, and any key restrictions. |
| ElevenLabs voice listing says missing_permissions | Supply a voice ID directly; listing voices is not required for narration when the ID is known. |
| ElevenLabs 402 | Review API credits and voice eligibility. Free-plan credits do not grant API access to Voice Library voices; choose an eligible voice or review the plan. |
| Google client file missing/invalid | Exact default filename, real downloaded JSON, and Desktop application type. |
| Google access denied | Correct test-user account, consent, and any organization policy. |
| OAuth callback fails | API running on `127.0.0.1:8000`; start a fresh connection from the editor. |
| Connected channel later needs authorization | Reconnect; Testing tokens can expire after seven days. |

For help, share only the service name and redacted error message. Do not share
API keys, the JSON file, or the OAuth callback URL containing an authorization code.

Real account checks and the private-upload result from 12 December are recorded
in [LIVE_INTEGRATIONS.md](LIVE_INTEGRATIONS.md). A configured key is not proof of
available credits, voice eligibility, or a successful generation request.
