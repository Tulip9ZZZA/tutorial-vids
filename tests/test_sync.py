"""US-003: silence-valley detection + boundary snapping."""
from tutorial_vids.audio.engines import synth_tone
from tutorial_vids.audio.sync import (detect_silences, snap_boundaries,
                                      valley_midpoints)


def test_tone_bed_has_silence_valleys(tmp_path):
    wav = tmp_path / "t.wav"
    synth_tone("One two three. Four five. Six.", wav, None, "en")
    silences = detect_silences(wav)
    assert len(silences) >= 2  # sentence pauses detected
    assert all(b > a for a, b in silences)


def test_snap_moves_to_nearest_valley(tmp_path):
    wav = tmp_path / "t.wav"
    synth_tone("Alpha beta. Gamma delta.", wav, None, "en")
    valleys = valley_midpoints(detect_silences(wav))
    planned = [0.0, 2.9, 5.0]  # off-valley boundaries
    snapped = snap_boundaries(planned, valleys,
                             audio_end=5.8)
    assert snapped[0] == 0.0
    # every interior boundary that had a valley within tolerance moved
    for i in (1, 2):
        near = min((abs(v - planned[i]) for v in valleys), default=99)
        if near <= 0.9:
            assert snapped[i] != planned[i] or near == 0
    # monotonic + min duration preserved
    assert snapped[1] >= snapped[0] + 0.6
    assert snapped[2] >= snapped[1] + 0.6


def test_snap_falls_back_when_no_valley():
    snapped = snap_boundaries([0.0, 2.5, 4.0], [1.0], audio_end=4.8)
    assert snapped[0] == 0.0
    assert snapped[1] == 2.5 or abs(snapped[1] - 1.0) < 0.01


def test_snap_respects_min_duration():
    snapped = snap_boundaries([0.0, 0.3, 0.5, 2.0], [], audio_end=3.0)
    for a, b in zip(snapped, snapped[1:]):
        assert b - a >= 0.6 - 1e-6
