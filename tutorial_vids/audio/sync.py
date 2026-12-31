"""Silence-Valley detection and boundary snapping (ADR-004).

`silencedetect=noise=-32dB:d=0.22` finds natural breath pauses; caption swaps
and scene cuts snap to valley midpoints so we never chop mid-word.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

from .. import domain as D

SILENCE_RE = re.compile(
    r"silence_(start|end):\s*(-?[\d.]+)")


def detect_silences(path: str | Path, noise_db: float = D.SILENCE_NOISE_DB,
                    min_d: float = D.SILENCE_MIN_D) -> list[tuple[float, float]]:
    """-> [(silence_start, silence_end), ...] from ffmpeg silencedetect."""
    cmd = ["ffmpeg", "-i", str(path), "-af",
           f"silencedetect=noise={noise_db}dB:d={min_d}",
            "-f", "null", "-"]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    log = proc.stderr
    out: list[tuple[float, float]] = []
    pending_start: float | None = None
    for m in SILENCE_RE.finditer(log):
        kind, val = m.group(1), float(m.group(2))
        if kind == "start":
            pending_start = val
        elif kind == "end" and pending_start is not None:
            out.append((pending_start, val))
            pending_start = None
    if pending_start is not None:  # silence runs to EOF
        dur = audio_duration(path)
        out.append((pending_start, max(dur, pending_start + min_d)))
    return out


def audio_duration(path: str | Path) -> float:
    import wave
    with wave.open(str(path), "rb") as w:
        return w.getnframes() / float(w.getframerate())


def valley_midpoints(silences: list[tuple[float, float]]) -> list[float]:
    return [round((a + b) / 2.0, 3) for a, b in silences]


def snap_boundaries(planned: list[float], valleys: list[float],
                    tolerance: float = D.SNAP_TOLERANCE,
                    min_dur: float = D.MIN_CAPTION_DUR,
                    audio_end: float | None = None) -> list[float]:
    """Snap interior planned boundaries to nearest valley within tolerance.

    Keeps order, enforces min caption duration, never moves index 0,
    never exceeds audio_end - min_dur.
    """
    snapped = list(planned)
    for i in range(1, len(snapped) - 1 if audio_end is not None else len(snapped)):
        b = snapped[i]
        best, best_d = None, tolerance
        for v in valleys:
            d = abs(v - b)
            if d <= best_d:
                best, best_d = v, d
        if best is not None:
            snapped[i] = round(best, 3)
    # validity pass: monotonic + min duration; revert violations to planned
    for i in range(1, len(snapped)):
        lo = snapped[i - 1] + min_dur
        if snapped[i] < lo:
            snapped[i] = max(planned[i], lo)
    if audio_end is not None:
        for i in range(1, len(snapped)):
            snapped[i] = min(snapped[i], round(audio_end - min_dur, 3))
    return [round(x, 3) for x in snapped]


def snap_caption_segments(scene_audio: str | Path, captions: list,
                          scene_start: float):
    """Snaps caption boundaries of one scene (absolute times) to valleys of its
    scene audio. Mutates caption start/end in place. Returns snapped count."""
    if not captions:
        return 0
    valleys = valley_midpoints(detect_silences(scene_audio))
    audio_end = scene_start + audio_duration(scene_audio)
    planned = [scene_start] + [c.start_sec for c in captions[1:]]
    starts = snap_boundaries(planned, valleys, audio_end=audio_end)
    # ends: keep caption lengths but clamp to next caption start / audio end
    n = 0
    for i, cap in enumerate(captions):
        cap.start_sec = starts[i]
        nxt = starts[i + 1] if i + 1 < len(captions) else audio_end
        if cap.end_sec > nxt or cap.end_sec <= cap.start_sec:
            cap.end_sec = round(min(max(nxt, cap.start_sec + D.MIN_CAPTION_DUR),
                                    audio_end), 3)
            n += 1
    return n
