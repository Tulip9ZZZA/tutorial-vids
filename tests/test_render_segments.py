"""US-007: segment planner (exact frames + dissolve placement)."""
from tutorial_vids.render import build_segments, representative_t


def test_segments_cover_full_duration(with_audio):
    project, tl = with_audio
    segs = build_segments(tl, no_presenter=False)
    assert segs[0]["t0"] == 0.0
    assert abs(segs[-1]["t1"] - tl.duration) < 1e-6
    # contiguity: no gaps, no overlaps
    for a, b in zip(segs, segs[1:]):
        assert abs(a["t1"] - b["t0"]) < 1e-6


def test_frame_counts_sum_to_duration(with_audio):
    project, tl = with_audio
    fps = tl.fps
    segs = build_segments(tl, no_presenter=False)
    total = sum(round((s["t1"] - s["t0"]) * fps) for s in segs)
    assert abs(total - round(tl.duration * fps)) <= len(segs)  # rounding slack


def test_dissolve_on_scene_cuts_only(with_audio):
    project, tl = with_audio
    segs = build_segments(tl, no_presenter=False)
    scene_starts = {round(sc.start_sec, 3) for sc in tl.scenes[1:]}
    for s in segs:
        if s["t0"] in scene_starts or s["t0"] == 0.0:  # scene entry = 8 frames
            assert s["dissolve"] == 8
        elif s["dissolve"]:
            assert s["dissolve"] == 4  # callout/caption state change


def test_representative_t_past_ease_ins(with_audio):
    project, tl = with_audio
    segs = build_segments(tl, no_presenter=False)
    for s in segs:
        if s["t1"] - s["t0"] > 1.6:
            assert representative_t(s) >= s["t0"] + 0.8
        else:
            assert s["t0"] <= representative_t(s) <= s["t1"]
