"""Setup check: what is installed and configured on this machine, and what each gap blocks."""

import shutil
import subprocess
import sys
from dataclasses import dataclass

from .config import Settings

OK, WARN, FAIL = "ok", "warn", "FAIL"


@dataclass(frozen=True)
class Check:
    status: str
    name: str
    detail: str


def _ffmpeg_lists(flag: str) -> str:
    try:
        return subprocess.run(["ffmpeg", "-hide_banner", flag], capture_output=True, text=True).stdout
    except FileNotFoundError:
        return ""


def _fonts() -> str | None:
    if not shutil.which("fc-list"):
        return None
    return subprocess.run(["fc-list", ":", "family"], capture_output=True, text=True).stdout.lower()


def run_checks(settings: Settings) -> list[Check]:
    """Checks in the order a first-time setup needs them. FAIL blocks every video; warn blocks one feature."""
    checks = []

    def add(ok: bool, name: str, good: str, bad: str, required: bool = False) -> None:
        checks.append(Check(OK if ok else (FAIL if required else WARN), name, good if ok else bad))

    add(sys.version_info >= (3, 11), "python", f"{sys.version_info.major}.{sys.version_info.minor}",
        "Python 3.11 or newer is required", required=True)
    for binary in ("ffmpeg", "ffprobe"):
        add(bool(shutil.which(binary)), binary, "found", f"{binary} is not on PATH; install ffmpeg", required=True)
    encoders, filters = _ffmpeg_lists("-encoders"), _ffmpeg_lists("-filters")
    add("libx264" in encoders, "ffmpeg libx264", "found", "this ffmpeg build cannot encode H.264 (libx264)", required=True)
    add(" ass " in filters, "ffmpeg libass", "found", "this ffmpeg build cannot burn captions (no ass filter)", required=True)
    add(" loudnorm " in filters and " sidechaincompress " in filters, "ffmpeg audio filters", "found",
        "this ffmpeg build lacks loudnorm or sidechaincompress", required=True)

    fonts = _fonts()
    for style in {s.font: s for s in settings.style.caption_styles}.values():  # one check per font
        if fonts is None:
            checks.append(Check(WARN, f"font {style.font}", "cannot check (fc-list not available); captions fall back to another font if it is missing"))
        else:
            add(style.font.lower() in fonts, f"font {style.font}", "installed",
                f"not installed; '{style.name}' captions will use a substitute font. Install it or change config/style.yaml")

    runtime = next((name for name in ("deno", "node") if shutil.which(name)), None)
    add(runtime is not None, "javascript runtime", f"{runtime} found",
        "neither deno nor node is on PATH; `clipforge ingest` cannot download from YouTube")

    env = settings.env
    add(bool(env.get("YOUTUBE_API_KEY")), "YOUTUBE_API_KEY", "set", "not set; `discover` and `ingest` will not work")
    live = [name for name in ("LLM_API_KEY", "VISION_API_KEY", "TTS_API_KEY") if not env.get(name)]
    add(not live, "live provider keys", "LLM, vision and TTS keys set",
        f"{', '.join(live)} not set; `--live` will not work (mock runs still do)")
    oauth = bool(env.get("YOUTUBE_OAUTH_CLIENT_ID") and env.get("YOUTUBE_OAUTH_CLIENT_SECRET"))
    add(oauth, "YouTube OAuth client", "set", "not set; YouTube upload and `metrics-pull` will not work")
    if oauth:
        add((settings.root / "state" / "google_token.json").is_file(), "YouTube channel", "connected",
            "not connected; run `clipforge auth youtube`")
    if settings.publish.instagram.mode == "api":
        add(bool(env.get("INSTAGRAM_ACCESS_TOKEN") and env.get("INSTAGRAM_USER_ID")), "Instagram", "token and user ID set",
            "mode is api but INSTAGRAM_ACCESS_TOKEN or INSTAGRAM_USER_ID is not set")

    transcribe = settings.providers.transcribe
    checks.append(Check(OK, "transcription", "off (provider: none)" if transcribe.provider == "none"
                        else f"faster-whisper '{transcribe.model}', downloaded from Hugging Face on first use"))
    add(settings.inbox.is_dir(), "inbox", str(settings.inbox), f"{settings.inbox} does not exist; create it and drop footage in")
    return checks
