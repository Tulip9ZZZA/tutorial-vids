"""ingest-audio: Human-in-the-Loop Mode 1 (ADR / GLOSSARY Voiceover Mode 1).

Two input shapes:
  * one file per scene:  --audio audio/S01.mp3 audio/S02.mp3 ...
  * one combined file + optional .srt: scene cuts derived from valleys nearest
    to the compiled plan; captions from .srt cues when provided.
After ingest, timeline scenes are retimed to real audio and captions are
valley-snapped, then the Master is rendered.
"""
from __future__ import annotations

import re
from pathlib import Path

from .. import domain as D
from ..schema import CaptionSegment, Timeline, dump_timeline
from .engines import EngineUnavailable
from .master import concat_with_gaps, normalize
from .sync import (audio_duration, detect_silences, snap_caption_segments,
                   snap_boundaries, valley_midpoints)


def parse_srt(path: str | Path) -> list[dict]:
    """-> [{'start': s, 'end': s, 'text': str}]"""
    raw = Path(path).read_text(encoding="utf-8", errors="replace")
    cue_re = re.compile(
        r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)\s*\n(.*?)(?:\n\n|\n*$)",
        re.S)
    out = []
    for m in cue_re.finditer(raw):
        def ts(h, mi, s, ms):
            return int(h) * 3600 + int(mi) * 60 + int(s) + int(ms) / 1000.0
        text = re.sub(r"<[^>]+>", "", m.group(9)).replace("\n", " ").strip()
        if text:
            out.append({"start": ts(*m.groups()[:4]), "end": ts(*m.groups()[4:8]),
                        "text": text})
    return out


def ingest(project, tl: Timeline, audio_files: list[Path],
           srt_path: Path | None = None, raw_mic: bool = False) -> Timeline:
    audio_dir = project.audio_dir
    audio_dir.mkdir(parents=True, exist_ok=True)
    n = len(tl.scenes)

    if len(audio_files) == n:
        return _ingest_per_scene(project, tl, audio_files, raw_mic)
    if len(audio_files) == 1:
        return _ingest_combined(project, tl, audio_files[0], srt_path, raw_mic)
    raise ValueError(
        f"expected {n} audio files (one per scene) or exactly 1 combined file "
        f"(+ optional --srt); got {len(audio_files)}")


def _retiming_pass(project, tl: Timeline, scene_audios: list[Path],
                   gap: float = D.BREATH_GAP) -> float:
    """Rewrite scene start/end from real audio durations (+ breath gap tail).

    Compiled captions are remapped from the estimated window to the real one
    proportionally, then valley-snapped by the caller.
    """
    t = 0.0
    for i, sc in enumerate(tl.scenes):
        dur = audio_duration(scene_audios[i])
        old_start = sc.start_sec
        old_span = sc.end_sec - sc.start_sec
        sc.start_sec = round(t, 3)
        sc.end_sec = round(t + dur + (gap if i < len(tl.scenes) - 1 else 0.0), 3)
        sc.audio_path = str(scene_audios[i].relative_to(project.root))
        for cap in sc.captions:
            rel0 = (cap.start_sec - old_start) / max(old_span, 1e-9)
            rel1 = (cap.end_sec - old_start) / max(old_span, 1e-9)
            rel0 = min(max(rel0, 0.0), 1.0)
            rel1 = min(max(rel1, rel0 + 0.02), 1.0)
            cap.start_sec = round(sc.start_sec + rel0 * dur, 3)
            cap.end_sec = round(sc.start_sec + max(rel1 * dur,
                                                   cap.start_sec + D.MIN_CAPTION_DUR), 3)
        t = sc.end_sec
    tl.duration = round(t, 3)
    return t


def _ingest_per_scene(project, tl: Timeline, files: list[Path],
                      raw_mic: bool) -> Timeline:
    wavs: list[Path] = []
    for sc, src in zip(tl.scenes, files):
        if not src.exists():
            raise FileNotFoundError(f"audio file not found: {src}")
        wav = project.audio_dir / f"{sc.id}.wav"
        import subprocess
        from ..probe import run_ffmpeg
        proc = run_ffmpeg(["-i", str(src), "-ar", "48000", "-ac", "1", str(wav)])
        if proc.returncode != 0:
            raise RuntimeError(f"decode failed for {src}: {proc.stderr[-300:]}")
        wavs.append(wav)
    _retiming_pass(project, tl, wavs)
    for sc, wav in zip(tl.scenes, wavs):
        snap_caption_segments(wav, sc.captions, sc.start_sec)
    master_dur = concat_with_gaps(wavs, project.audio_dir / "master.wav",
                                  raw_mic=raw_mic)
    tl.audio_master = str((project.audio_dir / "master.wav").relative_to(project.root))
    dump_timeline(tl, project.timeline_path)
    return tl


def _ingest_combined(project, tl: Timeline, src: Path, srt_path: Path | None,
                     raw_mic: bool) -> Timeline:
    if not src.exists():
        raise FileNotFoundError(f"audio file not found: {src}")
    norm = project.audio_dir / "ingest_norm.wav"
    normalize(src, norm, raw_mic=raw_mic)
    total = audio_duration(norm)

    cues = parse_srt(srt_path) if srt_path else []
    valleys = valley_midpoints(detect_silences(norm))

    # planned scene starts from compiled proportions, snapped to valleys
    old_span = tl.duration or 1.0
    planned = [0.0] + [round(total * sc.start_sec / old_span, 3)
                       for sc in tl.scenes[1:]]
    starts = snap_boundaries(planned, valleys, audio_end=total)

    # scene audio slices
    wavs: list[Path] = []
    for i, sc in enumerate(tl.scenes):
        a = starts[i]
        b = starts[i + 1] if i + 1 < len(tl.scenes) else total
        wav = project.audio_dir / f"{sc.id}.wav"
        from ..probe import run_ffmpeg
        proc = run_ffmpeg(["-i", str(norm), "-ss", f"{a:.3f}", "-to", f"{b:.3f}",
                           "-ar", "48000", "-ac", "1", str(wav)])
        if proc.returncode != 0:
            raise RuntimeError(f"slice failed for {sc.id}: {proc.stderr[-300:]}")
        wavs.append(wav)

    # captions: srt cues inside each scene window, else keep compiled captions
    for i, sc in enumerate(tl.scenes):
        a = starts[i]
        b = starts[i + 1] if i + 1 < len(tl.scenes) else total
        scene_cues = [c for c in cues if c["start"] >= a - 0.05 and c["start"] < b]
        if scene_cues:
            sc.captions = [CaptionSegment(
                text=c["text"],
                start_sec=round(max(a, c["start"]), 3),
                end_sec=round(min(b, max(c["end"], c["start"] + D.MIN_CAPTION_DUR)), 3))
                for c in scene_cues]
        else:
            for cap in sc.captions:  # re-proportion into new window
                rel0 = max(0.0, cap.start_sec - tl.scenes[i].start_sec) / max(old_span, 1e-9)
                rel1 = min(1.0, (cap.end_sec - tl.scenes[i].start_sec) / max(old_span, 1e-9))
                cap.start_sec = round(a + rel0 * (b - a), 3)
                cap.end_sec = round(a + max(rel1, rel0 + D.MIN_CAPTION_DUR / max(b - a, 0.1)) * (b - a), 3)

    _retiming_pass(project, tl, wavs)
    for sc, wav in zip(tl.scenes, wavs):
        snap_caption_segments(wav, sc.captions, sc.start_sec)
    master_dur = concat_with_gaps(wavs, project.audio_dir / "master.wav",
                                  raw_mic=raw_mic)
    tl.audio_master = str((project.audio_dir / "master.wav").relative_to(project.root))
    dump_timeline(tl, project.timeline_path)
    return tl
