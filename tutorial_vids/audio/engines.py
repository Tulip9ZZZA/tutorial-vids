"""TTS engine chain (ADR-009): edge -> pyttsx3 -> deterministic tone bed."""
from __future__ import annotations

import asyncio
import hashlib
import re
import struct
import subprocess
import wave
from pathlib import Path

import numpy as np

from .. import domain as D
from ..probe import MediaError, run_ffmpeg


class EngineUnavailable(RuntimeError):
    pass


def resolve_engine(engine: str) -> str:
    """auto -> first available of edge/pyttsx3/tone (edge probed lazily by caller)."""
    if engine != "auto":
        return engine
    try:  # edge-tts importable and network reachable is checked at synth time
        import edge_tts  # noqa: F401
        return "edge"
    except Exception:
        pass
    try:
        import pyttsx3  # noqa: F401
        return "pyttsx3"
    except Exception:
        pass
    return "tone"


def normalize_pause_text(text: str) -> str:
    """Collapse whitespace; keep `...` as pause markers."""
    text = re.sub(r"\s+", " ", text).strip()
    return text


def synth_edge(text: str, out_wav: Path, voice: str | None, language: str) -> float:
    try:
        import edge_tts
    except Exception as exc:  # pragma: no cover
        raise EngineUnavailable(f"edge-tts unavailable: {exc}") from exc
    v = voice or ("th-TH-NiwatNeural" if language.startswith("th")
                  else "en-US-AriaNeural")
    tmp_mp3 = out_wav.with_suffix(".tmp.mp3")
    async def _run():
        comm = edge_tts.Communicate(normalize_pause_text(text), voice=v)
        await comm.save(str(tmp_mp3))
    try:
        asyncio.run(_run())
    except Exception as exc:
        raise EngineUnavailable(f"edge-tts synth failed: {exc}") from exc
    proc = run_ffmpeg(["-i", str(tmp_mp3), "-ar", "48000", "-ac", "1", str(out_wav)])
    tmp_mp3.unlink(missing_ok=True)
    if proc.returncode != 0:
        raise EngineUnavailable(f"edge-tts convert failed: {proc.stderr[-300:]}")
    return _wav_duration(out_wav)


def synth_pyttsx3(text: str, out_wav: Path, voice: str | None, language: str) -> float:
    try:
        import pyttsx3
    except Exception as exc:
        raise EngineUnavailable(f"pyttsx3 unavailable: {exc}") from exc
    tmp = out_wav.with_suffix(".tmp.wav")
    try:
        eng = pyttsx3.init()
        eng.save_to_file(normalize_pause_text(text), str(tmp))
        eng.runAndWait()
    except Exception as exc:
        raise EngineUnavailable(f"pyttsx3 failed: {exc}") from exc
    if not tmp.exists() or tmp.stat().st_size < 100:
        raise EngineUnavailable("pyttsx3 produced no audio")
    proc = run_ffmpeg(["-i", str(tmp), "-ar", "48000", "-ac", "1", str(out_wav)])
    tmp.unlink(missing_ok=True)
    if proc.returncode != 0:
        raise EngineUnavailable(f"pyttsx3 convert failed")
    return _wav_duration(out_wav)


def synth_tone(text: str, out_wav: Path, voice: str | None, language: str) -> float:
    """Deterministic offline voice stand-in (ADR-009): per-word tone bursts,
    `...` -> 420ms pause, sentence end -> 300ms. For tests/CI without network."""
    sr = 48000
    seed = int(hashlib.sha256(text.encode()).hexdigest()[:8], 16)
    rng = np.random.default_rng(seed)
    pieces: list[np.ndarray] = []
    base_f = 165.0 + (seed % 40)
    tokens = re.split(r"(\s+|\.\.\.)", normalize_pause_text(text))
    for tok in tokens:
        if tok == "...":
            pieces.append(np.zeros(int(sr * D.NATURAL_PAUSE_MS / 1000)))
            continue
        if not tok or tok.isspace():
            pieces.append(np.zeros(int(sr * 0.06)))
            continue
        for ch_i, word in enumerate(re.findall(r"[\w']+", tok)):
            if not word:
                continue
            dur = float(np.clip(0.045 * len(word) + 0.10, 0.14, 0.55))
            n = int(sr * dur)
            f = base_f * (1.0 + rng.uniform(-0.08, 0.12)) * (1.0 if ch_i % 2 == 0 else 1.19)
            t = np.arange(n) / sr
            env = np.minimum(1.0, np.minimum(t / 0.02, (dur - t) / 0.03).clip(0, 1))
            wavef = 0.55 * np.sin(2 * np.pi * f * t) + 0.25 * np.sin(
                2 * np.pi * 2 * f * t) + 0.12 * np.sin(2 * np.pi * 3 * f * t)
            pieces.append(0.32 * env * wavef)
            pieces.append(np.zeros(int(sr * 0.05)))
        if tok.rstrip().endswith((".", "!", "?")):
            pieces[-1] = np.zeros(int(sr * 0.30))
    audio = np.concatenate(pieces) if pieces else np.zeros(sr)
    # fade tail 40ms
    tail = min(len(audio), int(sr * 0.04))
    if tail:
        audio[-tail:] *= np.linspace(1, 0, tail)
    _write_wav(out_wav, audio, sr)
    return _wav_duration(out_wav)


def _write_wav(path: Path, audio: np.ndarray, sr: int = 48000) -> None:
    pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())


def _wav_duration(path: Path) -> float:
    with wave.open(str(path), "rb") as w:
        return w.getnframes() / float(w.getframerate())


ENGINES = {
    "edge": synth_edge,
    "pyttsx3": synth_pyttsx3,
    "tone": synth_tone,
}


def synthesize(text: str, out_path: Path, engine: str = "auto",
               voice: str | None = None, language: str = "en") -> tuple[str, float]:
    """Synthesize per-scene voiceover -> 48kHz mono WAV. Returns (engine, dur)."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    chain = [engine] if engine != "auto" else ["edge", "pyttsx3", "tone"]
    errors = []
    for name in chain:
        fn = ENGINES.get(name)
        if fn is None:
            raise EngineUnavailable(f"unknown engine {name!r}; "
                                    f"choose from {list(ENGINES)}")
        try:
            dur = fn(text, out_path, voice, language)
            return name, dur
        except EngineUnavailable as exc:
            errors.append(f"{name}: {exc}")
            continue
    raise EngineUnavailable("all engines failed:\n" + "\n".join(errors))
