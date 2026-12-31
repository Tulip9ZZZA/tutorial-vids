"""Mastering (ADR-006): concat + Breath Gaps + loudnorm -> 48kHz stereo Master."""
from __future__ import annotations

import subprocess
from pathlib import Path

from .. import domain as D
from ..probe import run_ffmpeg


def _input_chain(raw_mic: bool) -> str:
    pre = f"{D.RAW_MIC_CHAIN}," if raw_mic else ""
    return f"{pre}aresample=48000"


def concat_with_gaps(paths: list[str | Path], out_wav: str | Path,
                     gap: float = D.BREATH_GAP, raw_mic: bool = False) -> float:
    """Concat scene audios with 0.32s breath gaps; loudnorm; 48kHz stereo."""
    if not paths:
        raise ValueError("no audio paths")
    if len(paths) == 1:
        af = f"{_input_chain(raw_mic)},{D.LOUDNORM}"
        proc = run_ffmpeg(["-i", str(paths[0]), "-af", af,
                           "-ar", "48000", "-ac", "2", str(out_wav)])
        if proc.returncode != 0:
            raise RuntimeError(f"mastering failed: {proc.stderr[-400:]}")
    else:
        inputs: list[str] = []
        for p in paths:
            inputs += ["-i", str(p)]
        parts = [f"[{i}:a]{_input_chain(raw_mic)}[a{i}];"
                 for i in range(len(paths))]
        # one dedicated silence source per gap (a filter pad may feed one link)
        for g in range(len(paths) - 1):
            parts.append(f"aevalsrc=0:d={gap}:s=48000[sil{g}];")
        chain = ""
        for i in range(len(paths)):
            chain += f"[a{i}]"
            if i < len(paths) - 1:
                chain += f"[sil{i}]"
        af = "".join(parts) + (
            f"{chain}concat=n={len(paths) * 2 - 1}:v=0:a=1,"
            f"{D.LOUDNORM}[out]")
        proc = run_ffmpeg([*inputs, "-filter_complex", af, "-map", "[out]",
                           "-ar", "48000", "-ac", "2", str(out_wav)])
        if proc.returncode != 0:
            raise RuntimeError(f"mastering failed: {proc.stderr[-500:]}")
    return _duration(out_wav)


def normalize(path: str | Path, out_wav: str | Path,
              raw_mic: bool = False) -> float:
    """Single-file loudnorm (used by ingest-audio)."""
    af = f"{_input_chain(raw_mic)},{D.LOUDNORM}" if not raw_mic else \
         f"{D.RAW_MIC_CHAIN},{D.LOUDNORM}"
    proc = run_ffmpeg(["-i", str(path), "-af", af,
                       "-ar", "48000", "-ac", "2", str(out_wav)])
    if proc.returncode != 0:
        raise RuntimeError(f"normalize failed: {proc.stderr[-400:]}")
    return _duration(out_wav)


def _duration(path: str | Path) -> float:
    from ..probe import audio_info
    return audio_info(path)["duration"]
