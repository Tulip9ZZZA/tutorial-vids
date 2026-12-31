"""US-003: mastering (concat + breath gaps + loudnorm) and engines."""
from pathlib import Path

from tutorial_vids.audio.engines import (EngineUnavailable, resolve_engine,
                                         synth_tone)
from tutorial_vids.audio.master import concat_with_gaps, normalize
from tutorial_vids.probe import audio_info
from tutorial_vids import domain as D


def test_tone_engine_deterministic(tmp_path):
    a, b = tmp_path / "a.wav", tmp_path / "b.wav"
    d1 = synth_tone("same words here", a, None, "en")
    d2 = synth_tone("same words here", b, None, "en")
    assert d1 == d2


def test_resolve_engine_chain():
    assert resolve_engine("tone") == "tone"
    assert resolve_engine("auto") in ("edge", "pyttsx3", "tone")


def test_unknown_engine_raises(tmp_path):
    import pytest
    from tutorial_vids.audio.engines import synthesize
    with pytest.raises(EngineUnavailable):
        synthesize("x", tmp_path / "o.wav", engine="nope")


def test_concat_gaps_exact(tmp_path):
    wavs = []
    for i, text in enumerate(("Alpha one.", "Bravo two.", "Charlie three.")):
        w = tmp_path / f"s{i}.wav"
        synth_tone(text, w, None, "en")
        wavs.append(w)
    out = tmp_path / "master.wav"
    dur = concat_with_gaps(wavs, out, gap=D.BREATH_GAP)
    raw = sum(audio_info(w)["duration"] for w in wavs)
    expected = raw + 2 * D.BREATH_GAP
    assert abs(dur - expected) < 0.05
    info = audio_info(out)
    assert info["sample_rate"] == 48000 and info["channels"] == 2


def test_normalize_single(tmp_path):
    src = tmp_path / "s.wav"
    synth_tone("Normalize me please.", src, None, "en")
    out = tmp_path / "n.wav"
    dur = normalize(src, out)
    info = audio_info(out)
    assert info["sample_rate"] == 48000 and info["channels"] == 2
    assert abs(info["duration"] - dur) < 0.05


def test_raw_mic_chain_accepted(tmp_path):
    src = tmp_path / "s.wav"
    synth_tone("Raw mic test.", src, None, "en")
    out = tmp_path / "r.wav"
    dur = normalize(src, out, raw_mic=True)
    assert dur > 0.5
