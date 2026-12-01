"""Setup check and the window-inspection helper."""

from pathlib import Path

from typer.testing import CliRunner

from clipforge.analyse.inspect import SHEET_FRAMES, contact_sheet, rank_file
from clipforge.analyse.transcribe import NullTranscriber
from clipforge.cli import app
from clipforge.config import load_settings
from clipforge.doctor import FAIL, OK, WARN, run_checks
from clipforge.media import probe

KEYS = ("YOUTUBE_API_KEY", "LLM_API_KEY", "VISION_API_KEY", "TTS_API_KEY", "YOUTUBE_OAUTH_CLIENT_ID", "YOUTUBE_OAUTH_CLIENT_SECRET")


def by_name(checks):
    return {check.name: check for check in checks}


def test_doctor_passes_core_checks_and_warns_about_missing_keys(root, monkeypatch):
    for key in KEYS:
        monkeypatch.delenv(key, raising=False)
    checks = by_name(run_checks(load_settings(root)))
    for core in ("python", "ffmpeg", "ffprobe", "ffmpeg libx264", "ffmpeg libass", "ffmpeg audio filters", "inbox"):
        assert checks[core].status == OK
    assert checks["YOUTUBE_API_KEY"].status == WARN and "ingest" in checks["YOUTUBE_API_KEY"].detail
    assert checks["live provider keys"].status == WARN and "TTS_API_KEY" in checks["live provider keys"].detail
    assert checks["YouTube OAuth client"].status == WARN and "YouTube channel" not in checks
    assert not any(check.status == FAIL for check in checks.values())


def test_doctor_reports_configured_keys_and_an_unconnected_channel(root, monkeypatch):
    for key in KEYS:
        monkeypatch.setenv(key, "x")
    checks = by_name(run_checks(load_settings(root)))
    assert checks["YOUTUBE_API_KEY"].status == checks["live provider keys"].status == checks["YouTube OAuth client"].status == OK
    assert checks["YouTube channel"].status == WARN and "clipforge auth youtube" in checks["YouTube channel"].detail
    (root / "state").mkdir()
    (root / "state" / "google_token.json").write_text("{}")
    assert by_name(run_checks(load_settings(root)))["YouTube channel"].status == OK


def test_doctor_fails_when_ffmpeg_is_missing(root, monkeypatch):
    monkeypatch.setenv("PATH", str(root))  # nothing installed here
    checks = by_name(run_checks(load_settings(root)))
    assert checks["ffmpeg"].status == FAIL and checks["ffmpeg libx264"].status == FAIL
    assert checks["javascript runtime"].status == WARN


def test_doctor_flags_a_caption_font_that_is_not_installed(root, monkeypatch):
    style = root / "config" / "style.yaml"
    style.write_text(style.read_text().replace("font: DejaVu Sans", "font: No Such Font 123", 1))
    checks = by_name(run_checks(load_settings(root)))
    assert checks["font No Such Font 123"].status == WARN and "substitute" in checks["font No Such Font 123"].detail
    assert checks["font DejaVu Sans"].status == OK


def test_ranking_a_file_and_writing_contact_sheets(fixture_clip, tmp_path):
    ranked = rank_file(fixture_clip, NullTranscriber(), 23, 30, top_k=3)
    assert ranked and ranked == sorted(ranked, key=lambda c: -c.score)
    sheet = contact_sheet(fixture_clip, ranked[0], tmp_path / "sheets" / "01.jpg")
    info = probe(sheet)
    assert info.width == 320 * SHEET_FRAMES and info.height == 180


def test_candidates_command_lists_windows_and_obeys_the_source_policy(root, monkeypatch, inbox_clip, fixture_clip):
    monkeypatch.setenv("CLIPFORGE_HOME", str(root))
    providers = root / "config" / "providers.yaml"
    providers.write_text(providers.read_text().replace("provider: faster-whisper", "provider: none"))
    runner = CliRunner()

    listed = runner.invoke(app, ["candidates", str(inbox_clip), "--top", "2"])
    assert listed.exit_code == 0, listed.output
    assert "start" in listed.output and "sheet:" in listed.output
    assert len(list((root / "work" / "candidates" / "clip").glob("*.jpg"))) >= 1
    assert not (root / "out").exists()  # inspection never renders

    refused = runner.invoke(app, ["candidates", str(fixture_clip)])
    assert refused.exit_code == 1 and "outside the inbox" in refused.output
