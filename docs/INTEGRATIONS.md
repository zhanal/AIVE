# Configure optional external services

The editor runs locally without paid API keys. Import your own recording, write
a script, transcribe locally, and export first. Configure only the services you
intend to use. API subscriptions and usage charges are separate from Codex.

## Local configuration

Edit `backend/.env` in VS Code. Use `backend/.env.example` as a reference without
overwriting an existing `.env`. Real credentials must stay out of Git, screenshots,
browser variables, issues, and chat. Restart **both FastAPI and the worker** after
editing the file. The frontend receives only configured/not-configured flags.

## OpenAI scripts

1. Create an API project/key in your own OpenAI account and configure billing and
   usage limits appropriate to your budget.
2. Set `OPENAI_API_KEY` in `backend/.env`.
3. Set `OPENAI_MODEL=gpt-6.2-sol`, or another model available to your project that
   supports Responses API structured outputs.
4. Restart the backend and worker. Open **Story & sound**, enter a topic, select
   the language and target duration, then click **Generate script**.
5. Review facts and wording before generating narration. The response is saved
   in job history even if an intervening edit prevents it replacing your draft.

The adapter uses typed structured output (`title`, `narration`), bounded output,
`store=false`, and no automatic paid retry. Your topic and language/duration
instructions are sent to OpenAI. Rendering does not send video to OpenAI.

References: [API quickstart](https://developers.openai.com/api/docs/quickstart),
[structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs),
[configured model](https://developers.openai.com/api/docs/models/gpt-6.2-sol).

## ElevenLabs narration

1. Create an ElevenLabs API key with permission to use text-to-speech.
2. Choose a voice available to your account. Copy its voice ID.
3. Set `ELEVENLABS_API_KEY` and optionally `ELEVENLABS_VOICE_ID` in the backend
   environment. The default model is `eleven_multilingual_v2`.
4. Restart the API and worker. Review the script and click **Generate narration**.
5. Listen to the result. The app stores the MP3 and character-alignment captions.

The script is sent to ElevenLabs. Repeating the same script, voice, and configured
model reuses the saved result when its file still exists. A changed script needs
new narration; changing text alone does not modify existing audio. A paid request
already in flight may finish after cancellation; the result is kept locally.

Reference: [text-to-speech with timestamps](https://elevenlabs.io/docs/api-reference/text-to-speech/convert-with-timestamps).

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

1. In your Google Cloud project, enable **YouTube Data API v3**.
2. Configure the OAuth consent screen for your own application. If the app is in
   testing, add the Google account you will use as a test user.
3. Create an OAuth client with application type **Desktop app**. Download its JSON.
4. Save it as `storage/private/google-client.json`, or set
   `YOUTUBE_CLIENT_SECRETS_FILE` to its path. Keep this file private.
5. Start the local API on port 8000 and frontend on port 3000. Click **Connect
   YouTube** in **Export & publish**. Sign in yourself and review Google's consent
   screen. The app requests upload and channel-read access.
6. The browser returns to `http://127.0.0.1:8000/oauth/youtube/callback` and then the
   editor. Verify the displayed channel name and ID before uploading.
7. Select a completed export. Enter title, description, visibility, and optional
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
and reports a warning. Custom thumbnails depend on your channel's eligibility and
video type.

Google account consent, quota, organizational restrictions, test-user setup, and
channel eligibility must be verified using your own account. Mock tests cannot
prove these permissions. Do not assume historical API restrictions still apply.

References: [desktop OAuth](https://developers.google.com/identity/protocols/oauth2/native-app),
[video upload](https://developers.google.com/youtube/data/guides/uploading_a_video),
[resumable upload protocol](https://developers.google.com/youtube/data/guides/using_resumable_upload_protocol),
[thumbnails](https://developers.google.com/youtube/data/reference/rest/v3/thumbnails/set).
