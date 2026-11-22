# Running ClipForge on your own machine

Work top to bottom. After step 2 you can already make mock videos; each later step unlocks one more feature. `uv run clipforge doctor` shows at any point what is set up and what each gap blocks.

## 1. Install the tools

| Tool | Needed for | Get it |
| --- | --- | --- |
| git | getting the code | https://git-scm.com/downloads |
| uv | Python and dependencies (it installs Python 3.11+ itself) | https://docs.astral.sh/uv/getting-started/installation/ |
| ffmpeg (with libx264 and libass) | all video work | https://ffmpeg.org/download.html |
| deno or Node.js | `clipforge ingest` (yt-dlp needs a JavaScript runtime) | https://deno.com/ or https://nodejs.org/ |

Quick installs:

- **macOS:** `brew install git uv ffmpeg deno`
- **Windows:** `winget install Git.Git astral-sh.uv Gyan.FFmpeg DenoLand.Deno`
- **Ubuntu/Debian:** `sudo apt install git ffmpeg nodejs`, then `curl -LsSf https://astral.sh/uv/install.sh | sh`

## 2. Get the code and check it

```bash
git clone https://github.com/monjar/Hobbies.git
cd Hobbies
git checkout feat/friendly-hypatia-wv7zcj     # until the pull request is merged; afterwards stay on master
cd Media/ClipForge-Python
uv sync
cp .env.example .env
uv run clipforge doctor
```

`doctor` must show no `FAIL` lines. Warnings about keys are expected at this point.

The captions use the font "DejaVu Sans". If `doctor` says it is not installed, either install it (https://dejavu-fonts.github.io/) or change `font` in `config/style.yaml` to one you have, such as Arial or Helvetica.

Try a mock video. It needs no keys and costs nothing; drop any gameplay file of at least 23 seconds into `inbox/`:

```bash
uv run clipforge make inbox/yourclip.mp4 --angle detail-spotting
uv run clipforge review          # open http://127.0.0.1:8000
```

The first run downloads the Whisper speech model (about 500 MB) from Hugging Face.

## 3. YouTube API key: discovery and downloads

Put the key you already created into `.env` as `YOUTUBE_API_KEY=...`. To make a new one:

1. Create or pick a project: https://console.cloud.google.com/projectcreate
2. Enable "YouTube Data API v3": https://console.cloud.google.com/apis/library/youtube.googleapis.com
3. Create an API key, restricted to that API: https://console.cloud.google.com/apis/credentials

The key you pasted into the chat earlier is visible to anyone with access to that conversation. Deleting it and creating a new one on the credentials page takes a minute.

Then:

```bash
uv run clipforge discover
uv run clipforge topics --cc --limit 40
uv run clipforge ingest "https://www.youtube.com/watch?v=iQlqF0_zDJQ"
```

`ingest` works from a home connection. It only downloads videos from channels in `allowlist_channels` (`config/sources.yaml`) or videos YouTube reports as Creative Commons.

## 4. Label ten clips for the ranking check

For each downloaded clip:

```bash
uv run clipforge candidates library/iQlqF0_zDJQ.mp4
```

This prints the top windows and writes a contact sheet image per window under `work/candidates/`. Watch the clip, decide which stretches are the real highlights, and write them into a file such as `labels.yaml`:

```yaml
clips:
  - file: library/iQlqF0_zDJQ.mp4
    highlights: [[125.0, 160.0], [402.5, 431.0]]
```

Label from the footage, not from the tool's ranking, or the check proves nothing. Then:

```bash
uv run clipforge eval-highlights labels.yaml
```

It passes when the top-ranked window covers a labelled highlight in at least 7 of 10 clips.

## 5. Script and voice keys: real videos

| `.env` entry | Where to get it |
| --- | --- |
| `LLM_API_KEY` and `VISION_API_KEY` (the same Anthropic key works for both) | https://console.anthropic.com/settings/keys |
| `TTS_API_KEY` | https://elevenlabs.io/app/settings/api-keys |

Pick a voice at https://elevenlabs.io/app/voice-library, copy its voice ID, and set `voice_id` in `config/providers.yaml`.

```bash
uv run clipforge eval-spoilers --live                                # about 18 small calls
uv run clipforge make library/iQlqF0_zDJQ.mp4 --angle detail-spotting --live
```

Spend per video is capped by `MAX_COST_PER_VIDEO_USD` in `.env` (default 0.50). This will be the first run against the real script and voice services, so expect to report or fix something.

## 6. YouTube upload and analytics

1. Enable "YouTube Analytics API": https://console.cloud.google.com/apis/library/youtubeanalytics.googleapis.com
2. Configure the consent screen; while the app is in testing, add your own Google account as a test user: https://console.cloud.google.com/auth/overview
3. Create an OAuth client of type "Desktop app": https://console.cloud.google.com/auth/clients
4. Put its values in `.env` as `YOUTUBE_OAUTH_CLIENT_ID` and `YOUTUBE_OAUTH_CLIENT_SECRET`.

```bash
uv run clipforge auth youtube                                   # approve in the browser
uv run clipforge publish JOB_ID --platform youtube --dry-run    # look at the request first
uv run clipforge publish JOB_ID --platform youtube
uv run clipforge metrics-pull
uv run clipforge report
```

Uploads are public by default. For a first test set `privacy: private` in `config/publish.yaml`.

While the Google app is in "Testing", Google expires its sign-in after 7 days, so you will need to run `clipforge auth youtube` again each week until you publish the app on the consent screen page.

## 7. TikTok and Instagram

```bash
uv run clipforge publish JOB_ID --platform tiktok
uv run clipforge publish JOB_ID --platform instagram
```

Both write the video and a caption file to `out/export/<date>/<platform>/`. Upload them by hand, then record the numbers so the report includes them:

```bash
uv run clipforge metrics-add JOB_ID --platform tiktok --views 1200 --likes 80 --shares 5 --avg-view-s 14.2
```

Instagram can also upload through the API. That needs a professional account, a Meta app with the content publishing permission, `INSTAGRAM_ACCESS_TOKEN` and `INSTAGRAM_USER_ID` in `.env`, and `mode: api` in `config/publish.yaml`. Start at https://developers.facebook.com/docs/instagram-platform/content-publishing

## 8. Run it on a schedule

```bash
uv run clipforge run --jobs 3 --live
```

Cron and systemd examples are in the README. Every video still stops in the review queue.

## Continuing with Claude Code locally

Install it from https://code.claude.com/docs/en/setup, then from the `Hobbies` folder run `claude`. Everything it needs to know is in `Media/ClipForge-Python/README.md`, `PLAN.md` and `docs/integrations.md`.

To let a cloud session work on files on your machine (for example to label the clips in `library/`), share the folder in the Claude desktop app under Settings → Claude Code → Remote Control.
