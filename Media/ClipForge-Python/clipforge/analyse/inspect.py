"""Show how a file's windows rank, with a contact sheet per window, for labelling and tuning."""

from pathlib import Path

from ..media import ffmpeg, probe
from .audio import energy_per_second
from .highlights import Candidate, candidate_windows
from .scenes import detect_cuts
from .transcribe import Transcriber

SHEET_FRAMES = 6


def rank_file(source: Path, transcriber: Transcriber, min_len: float, max_len: float, top_k: int) -> list[Candidate]:
    """The heuristic ranking only: no LLM or vision call, so it costs nothing."""
    return candidate_windows(
        probe(source).duration, detect_cuts(source), transcriber.transcribe(source), min_len, max_len,
        top_k=top_k, energy=energy_per_second(source),
    )


def contact_sheet(source: Path, candidate: Candidate, dest: Path) -> Path:
    """One image with frames evenly spread over the window, left to right."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    span = candidate.span
    ffmpeg([
        "-ss", f"{span.start:.3f}", "-t", f"{span.length:.3f}", "-i", source,
        "-vf", f"fps={SHEET_FRAMES}/{span.length:.3f},scale=320:-2,tile={SHEET_FRAMES}x1",
        "-frames:v", "1", "-q:v", "4", dest,
    ])
    return dest
