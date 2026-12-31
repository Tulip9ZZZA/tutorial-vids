"""Zero-Touch TTS pass (Mode 2) + Viseme Track computation for the Mascot."""
from __future__ import annotations

from pathlib import Path

import numpy as np

from .. import domain as D
from ..schema import Timeline, dump_timeline
from .engines import synthesize
from .master import concat_with_gaps
from .sync import snap_caption_segments


def tts_pass(project, tl: Timeline, engine: str = "auto",
             voice: str | None = None, raw_mic: bool = False) -> Timeline:
    """Synthesize each scene script -> per-scene wav -> retime -> snap -> master."""
    wavs: list[Path] = []
    used_engine = None
    for sc in tl.scenes:
        out = project.audio_dir / f"{sc.id}.wav"
        text = sc.script_plain or sc.title
        used_engine, _ = synthesize(text, out, engine=engine,
                                    voice=voice or tl.voice,
                                    language=tl.language)
        wavs.append(out)

    # retime scenes to real audio + breath gap tails; captions are remapped
    # from the compiled estimate window into the real window, proportionally.
    t = 0.0
    durations = []
    from .sync import audio_duration
    old_windows = [(sc.start_sec, sc.end_sec) for sc in tl.scenes]
    for i, sc in enumerate(tl.scenes):
        dur = audio_duration(wavs[i])
        durations.append(dur)
        sc.start_sec = round(t, 3)
        sc.end_sec = round(t + dur + (D.BREATH_GAP if i < len(tl.scenes) - 1 else 0.0), 3)
        sc.audio_path = str(wavs[i].relative_to(project.root))
        t = sc.end_sec
    tl.duration = round(t, 3)

    for i, sc in enumerate(tl.scenes):
        dur = durations[i]
        old_start, old_end = old_windows[i]
        old_span = max(old_end - old_start, 1e-9)
        for cap in sc.captions:
            rel0 = (cap.start_sec - old_start) / old_span
            rel1 = (cap.end_sec - old_start) / old_span
            rel0 = min(max(rel0, 0.0), 1.0)
            rel1 = min(max(rel1, rel0 + 0.02), 1.0)
            cap.start_sec = round(sc.start_sec + rel0 * dur, 3)
            cap.end_sec = round(sc.start_sec + max(rel1 * dur,
                                                   cap.start_sec + D.MIN_CAPTION_DUR), 3)
        for co in sc.callouts:
            rel0 = (co.start_sec - old_start) / old_span
            rel1 = (co.end_sec - old_start) / old_span
            rel0 = min(max(rel0, 0.0), 1.0)
            rel1 = min(max(rel1, rel0 + 0.02), 1.0)
            co.start_sec = round(sc.start_sec + rel0 * dur, 3)
            co.end_sec = round(sc.start_sec + max(rel1 * dur,
                                                  co.start_sec + D.MIN_CAPTION_DUR), 3)
        snap_caption_segments(wavs[i], sc.captions, sc.start_sec)
        if not sc.captions:
            sc.captions = _auto_captions_from_script(sc.script_plain,
                                                     sc.start_sec, dur)

    if tl.presenter == "mascot":
        for i, sc in enumerate(tl.scenes):
            sc.viseme_track = _viseme_track(wavs[i], sc.start_sec, durations[i])

    master_dur = concat_with_gaps(wavs, project.audio_dir / "master.wav",
                                  raw_mic=raw_mic)
    tl.audio_master = str((project.audio_dir / "master.wav").relative_to(project.root))
    dump_timeline(tl, project.timeline_path)
    return tl


def _auto_captions_from_script(script_plain: str, scene_start: float,
                               audio_dur: float):
    from ..compiler import auto_captions
    return auto_captions(script_plain, scene_start,
                         max(D.MIN_SCENE_DUR, audio_dur))


def _viseme_track(wav_path: Path, scene_start: float, dur: float,
                  hop: float = 0.08) -> list[dict]:
    """Deterministic lip flap from audio envelope (ADR-005): 80ms windows,
    RMS threshold -> sil; voiced windows cycle [ai, e, o, mbp, fv]."""
    import wave
    with wave.open(str(wav_path), "rb") as w:
        sr = w.getframerate()
        n = w.getnframes()
        pcm = np.frombuffer(w.readframes(n), dtype="<i2").astype(np.float32) / 32767.0
    win = int(sr * hop)
    if win <= 0 or len(pcm) < win:
        return [{"t0": scene_start, "t1": scene_start + dur, "viseme": "sil"}]
    n_win = len(pcm) // win
    rms = np.sqrt((pcm[:n_win * win].reshape(n_win, win) ** 2).mean(axis=1))
    thr = max(0.02, float(rms.max()) * 0.18)
    cycle = ["ai", "e", "o", "mbp", "fv"]
    runs: list[dict] = []
    cur_v, cur_t0 = None, 0.0
    for i, r in enumerate(rms):
        v = "sil" if r < thr else cycle[i % len(cycle)]
        t0 = i * hop
        if v != cur_v:
            if cur_v is not None:
                runs.append({"t0": round(scene_start + cur_t0, 3),
                             "t1": round(scene_start + t0, 3), "viseme": cur_v})
            cur_v, cur_t0 = v, t0
    if cur_v is not None:
        runs.append({"t0": round(scene_start + cur_t0, 3),
                     "t1": round(scene_start + dur, 3), "viseme": cur_v})
    return runs
