# ClipForge

A local pipeline that turns gaming footage into narrated vertical short videos (YouTube Shorts, TikTok, Instagram Reels). The full design is in [PLAN.md](PLAN.md).

## Status

| Milestone | State |
| --- | --- |
| M0 — one video from a local file | Built. Tested end to end with real ffmpeg, scene detection and Whisper. Not yet run with live script and voice providers. |
| M1 — review queue | Built and tested. |
| M2 — analysis quality | Built and tested on synthetic clips. The acceptance check (7 of 10 hand-labelled real clips) has not been run: it needs the clips. |
| M3 — discovery | YouTube works live. Reddit is not built: Reddit closed new API access (see docs/integrations.md). |
| M4 — gated URL ingest | Built. The policy check works live. No real download has completed yet (blocked from cloud machines). |
| M5 — publishing | YouTube upload and Instagram Reels built against stubs, not yet used for real. TikTok is export-only by necessity. |
| M6 — metrics loop | Built against stubs. Manual entry covers platforms without an API. |
| M7 — scheduler | Built and tested. |

## Setup

Requirements: Python 3.11+, [uv](https://docs.astral.sh/uv/), and `ffmpeg` / `ffprobe` on `PATH` built with libx264 and libass. `clipforge ingest` also needs a JavaScript runtime (deno or node) on `PATH`, which yt-dlp uses for YouTube.

```bash
uv sync
cp .env.example .env    # then fill in the keys you need
```

Run commands from this folder, or set `CLIPFORGE_HOME` to it. Then check the machine:

```bash
uv run clipforge doctor
```

A step-by-step guide for a new machine, with links for every key, is in [docs/local-setup.md](docs/local-setup.md).

## Environment variables

| Variable | Used for | Needed for |
| --- | --- | --- |
| `LLM_API_KEY` | Anthropic key: scripts, spoiler check, window choice | `--live` |
| `VISION_API_KEY` | Anthropic key: frame descriptions (can equal `LLM_API_KEY`) | `--live` |
| `TTS_API_KEY` | ElevenLabs key: narration | `--live` |
| `MAX_COST_PER_VIDEO_USD` | Spend cap per video, default `0.50`. The job aborts when it is exceeded. | always |
| `CLIPFORGE_HOME` | Project root, if not the current folder | optional |
| `YOUTUBE_API_KEY` | YouTube Data API key: discovery and the licence check before any download | `discover`, `ingest` |
| `YOUTUBE_OAUTH_CLIENT_ID`, `YOUTUBE_OAUTH_CLIENT_SECRET` | Google OAuth client for uploads and analytics | `auth youtube`, `publish`, `metrics-pull` |
| `INSTAGRAM_ACCESS_TOKEN`, `INSTAGRAM_USER_ID` | Instagram Reels upload | Instagram in `api` mode |
| `NOTIFY_WEBHOOK_URL` | Webhook told when videos wait for review | optional |

## Make a video

Put footage in `inbox/`, then:

```bash
uv run clipforge make inbox/clip.mp4 --angle detail-spotting          # offline mocks, no spend
uv run clipforge make inbox/clip.mp4 --angle detail-spotting --live   # real script and voice
```

Without `--live` the paid providers are replaced by mocks. You get a real MP4 with a placeholder script and a tone for narration, which is enough to check cutting, framing, captions and audio. Mock renders are named `*_MOCK.mp4` and cannot be approved.

The video and its sidecar JSON (title, description, hashtags, source attribution, cost, spoiler verdict) are written to `out/`. The job then waits in the review queue.

What happens in order: source policy check → transcribe (faster-whisper) → shot detection (PySceneDetect) → candidate 20–40 s windows scored by shot-change and speech rate → vision description of sampled frames → LLM picks a window → spoiler check → script → validation → TTS → 9:16 reframe → word-level captions → audio mix → encode → output validation.

## Find topics and download allowed footage

```bash
uv run clipforge discover     # search YouTube for the keywords in config/sources.yaml; stores metadata only
uv run clipforge topics       # print stored topics, fastest-growing first, with a suggested angle
uv run clipforge topics --cc  # only Creative Commons uploads, the ones ingest may download
uv run clipforge ingest "https://www.youtube.com/watch?v=VIDEO_ID"
uv run clipforge make library/VIDEO_ID.mp4 --angle detail-spotting
```

`discover` never downloads. `ingest` asks the YouTube Data API about the video first and downloads only if its channel is in `allowlist_channels` or the API reports a Creative Commons licence. The download goes to `library/`, and the source row records the URL, channel, licence, the rule that allowed it and the time. Videos made from it carry a credit line in the sidecar and the description. The five highest-ranked topic titles are given to the script prompt as background.

To get a key: create a project in the Google Cloud console, enable "YouTube Data API v3", and create an API key. Each keyword uses two of the 100 daily search calls per `discover` run: one for trending results and one limited to Creative Commons uploads.

Run `ingest` from a home connection. From cloud servers YouTube refuses with a "confirm you're not a bot" check.

## Publish

Only renders approved in the review queue can be published.

```bash
uv run clipforge publish JOB_ID --platform youtube --dry-run   # print the exact requests, send nothing
uv run clipforge publish JOB_ID --platform youtube
uv run clipforge publish JOB_ID --platform tiktok              # writes out/export/<date>/tiktok/
```

Each platform is set in `config/publish.yaml` to `api` or `export`. Export writes the MP4 and a caption file for manual upload.

- **YouTube** uploads through the API. One-time setup: in the Google Cloud console, enable "YouTube Data API v3" and "YouTube Analytics API", create an OAuth client of type "Desktop app", put its ID and secret in `.env`, then run `uv run clipforge auth youtube` and approve in the browser. Uploads are `public` unless you change `privacy` in the config.
- **TikTok** is export-only. TikTok keeps unaudited apps private-only and its rules exclude tools for uploading to your own accounts.
- **Instagram** defaults to export. To upload Reels through the API, set `mode: api` and provide `INSTAGRAM_ACCESS_TOKEN` and `INSTAGRAM_USER_ID` for a professional account.

The narration is a synthetic voice. Check the disclosure settings in `config/publish.yaml` against each platform's current policy before your first post.

## Measure

```bash
uv run clipforge metrics-pull                                   # YouTube posts made through the API
uv run clipforge metrics-add JOB_ID --platform tiktok --views 1200 --likes 80 --shares 5 --avg-view-s 14.2
uv run clipforge report --days 7                                # markdown, also saved to out/reports/
```

The report ranks posts by retention (average view time over clip length) and breaks results down by angle, template, clip length and hook wording. The five best-retained scripts and recent rejection reasons are given to the script prompt.

## Run unattended

```bash
uv run clipforge run --jobs 3 --live
```

This runs discovery, then works through unprocessed files in `inbox/` and the highest-ranked topics the source policy allows, until it has made the requested number of videos. Every video stops in the review queue; nothing is published. Footage that already has a job, including a failed one, is skipped so a scheduled run cannot keep paying for the same failure. Set `NOTIFY_WEBHOOK_URL` to get a `{"text": "..."}` POST when videos are waiting.

Cron, every six hours:

```cron
0 */6 * * * cd /path/to/Media/ClipForge-Python && /path/to/uv run clipforge run --jobs 3 --live >> state/run.log 2>&1
```

systemd, as `~/.config/systemd/user/clipforge.service` and `clipforge.timer`:

```ini
[Unit]
Description=ClipForge batch

[Service]
Type=oneshot
WorkingDirectory=/path/to/Media/ClipForge-Python
ExecStart=/path/to/uv run clipforge run --jobs 3 --live
```

```ini
[Unit]
Description=Run ClipForge every six hours

[Timer]
OnCalendar=*-*-* 00/6:00:00
Persistent=true

[Install]
WantedBy=timers.target
```

Enable with `systemctl --user enable --now clipforge.timer`.

## Commands

| Command | What it does |
| --- | --- |
| `clipforge make PATH --angle ANGLE [--live] [--template T] [--caption-style S] [--new]` | Make one video from a file in `inbox/` or one downloaded by `ingest`. Re-running resumes or reuses the existing job for that file and angle; `--new` starts another. |
| `clipforge discover` | Search YouTube for the configured keywords, store topics, print quota used. |
| `clipforge topics [--limit N] [--cc]` | Print ranked topics from stored data. `--cc` keeps only downloadable Creative Commons uploads. No network. |
| `clipforge ingest URL` | Download one YouTube video into `library/` if the source policy allows it. |
| `clipforge run [--jobs N] [--live]` | Unattended batch that stops at the review queue. |
| `clipforge review [--lan] [--port 8000]` | Serve the review queue. `--lan` listens on all interfaces so a phone can open `http://<your-computer-ip>:8000`. There is no login, so use it only on a network you trust. |
| `clipforge approve JOB_ID` | Approve a pending render. |
| `clipforge reject JOB_ID --reason "..."` | Reject a pending render. The reason is required and is given to later script prompts. |
| `clipforge regenerate JOB_ID [--feedback "..."]` | Reject a pending render and make a new one from the same footage with a new script. |
| `clipforge auth youtube` | Connect a YouTube channel for uploads and analytics. |
| `clipforge publish JOB_ID --platform P [--dry-run]` | Publish or export an approved render. |
| `clipforge metrics-pull` | Store today's numbers for YouTube posts. |
| `clipforge metrics-add JOB_ID --platform P --views N ...` | Enter numbers by hand for a manually uploaded post. |
| `clipforge report [--days N]` | Markdown performance report. |
| `clipforge eval-highlights LABELS.yaml` | Check highlight ranking against hand-labelled clips (M2 acceptance). |
| `clipforge eval-spoilers [CASES.yaml] [--live]` | Run the spoiler classifier over the labelled cases in `tests/fixtures/spoilers.yaml`. |
| `clipforge candidates PATH [--top N] [--no-sheets]` | Print a file's top-ranked windows and write a contact sheet per window to `work/candidates/`. No LLM call, no cost. |
| `clipforge doctor` | Check this machine's setup and say what each missing piece blocks. |
| `clipforge jobs [--limit N]` | List recent jobs with state and failure reason. |
| `clipforge show JOB_ID` | Print a job's script and sidecar as JSON. |

## How footage is chosen and framed

- **Ranking.** Candidate windows start on shot changes or a 5-second grid. Each is scored on shot-change rate, audio level and speech rate; the top three go to the vision model and the LLM picks one.
- **Duplicates.** Five keyframes of each chosen window are stored as perceptual hashes. A window whose frames match an existing render is skipped, even if the file was renamed, rescaled or recoloured. Rejecting or failing a job frees its footage.
- **Framing.** Four templates rotate: `blur_fill`, `center_crop`, `stack_zoom` and `subject_crop`. `subject_crop` crops around where the motion is. When motion is spread over the whole frame or absent, it falls back to `blur_fill` and says so in the sidecar.

To run the M2 acceptance check, list ten clips and their highlight spans in a YAML file and run `eval-highlights`:

```yaml
clips:
  - file: library/iQlqF0_zDJQ.mp4
    highlights: [[125.0, 160.0], [402.5, 431.0]]
```

## Rules enforced in code

- **Source policy.** `clipforge/ingest/policy.py` denies by default. Allowed: a real file inside `inbox/` (a symlink pointing outside is refused); a YouTube video from an allowlisted channel; a YouTube video the API reports as Creative Commons. A file in `library/` is usable only if it has an ingest record and its hash still matches.
- **No auto-publish.** Every render stops at `pending_review`. Only `approve` (CLI or queue) moves it on, `publish` refuses anything that is not approved, and `run` never publishes. No flag skips this.
- **Narration.** A render fails if narration covers less than 60% of it or if any uninterrupted stretch of source footage is longer than 15 s. The limits are constants in `clipforge/rules.py`, not config.
- **Spoiler gate.** A clip classified as an ending, an isolated cutscene or a major story reveal fails before any script is written.
- **Cost cap.** Every provider call is recorded in the `costs` table. The job fails as soon as the total passes the cap, and TTS is refused up front when its known price would not fit.
- **Loud failures.** A job that cannot meet a rule ends in `failed` with the reason. The one automatic adjustment is speeding narration up by at most 1.12× to fit the clip, and that is logged and flagged in the sidecar.

## How two plan rules were interpreted

- **The 15-second segment limit.** A 20–40 s video cannot be one continuous stretch of footage. The chosen window is split at shot boundaries into segments of at most 12 s, with a 0.5 s jump cut between them, because two back-to-back segments are still one uninterrupted stretch.
- **Spoiler rejection.** The state machine only allows `rejected` from `pending_review`, so a spoiler clip ends in `failed` with a `spoiler gate` reason.

## Job states

```
discovered -> ingested -> analysed -> scripted -> voiced -> rendered
  -> pending_review -> approved -> published
                    -> rejected
any non-terminal state -> failed (with reason)
```

`clipforge/db.py` is the only place a state changes, and illegal moves raise. State lives in `state/clipforge.db`. Tables: `jobs`, `sources`, `moments`, `scripts`, `renders`, `costs`, `reviews`, `topics`, `quota_log`, `keyframe_hashes`, `posts`, `metrics`, `ingest_failures`.

## Configuration

| File | Contents |
| --- | --- |
| `config/sources.yaml` | Inbox and library paths, channel allowlist, Creative Commons rule, discovery keywords |
| `config/providers.yaml` | Provider, model and price per role; transcription settings |
| `config/style.yaml` | Narration angles, visual templates, caption styles, output size and length |
| `config/publish.yaml` | Per platform: API or export, privacy, disclosure settings |

Templates and caption styles (`karaoke`, `pop`) rotate per job. The caption font must be installed on the machine; if it is not, libass substitutes another one.

Transcription downloads a Whisper model from Hugging Face on first use. For footage without commentary, or on a machine that cannot reach Hugging Face, set `transcribe.provider: none`.

## Tests

```bash
uv run pytest
```

All paid providers are mocked. The end-to-end tests run real ffmpeg encodes on a generated fixture clip, so the suite takes about four minutes.

API details and the dates they were checked are in [docs/integrations.md](docs/integrations.md).
