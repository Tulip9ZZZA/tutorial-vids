"""US-001: timeline.json schema validator."""
import pytest
from pydantic import ValidationError

from tutorial_vids.schema import Callout, CaptionSegment, Scene, Timeline, validate_timeline


def base_timeline(**overrides):
    scenes = [
        Scene(id="S01", start_sec=0.0, end_sec=6.0, presenter_pose="greeting"),
        Scene(id="S02", start_sec=6.0, end_sec=11.0, presenter_pose="neutral"),
    ]
    data = dict(
        sop_id="SOP-T-1", title="t", aspect_ratio="16:9", resolution=(1920, 1080),
        fps=24, output_mode="both", duration=11.0, scenes=scenes)
    data.update(overrides)
    return data


def test_valid_timeline_passes():
    tl = validate_timeline(base_timeline())
    assert tl.sop_id == "SOP-T-1" and len(tl.scenes) == 2


def test_resolution_must_match_aspect():
    with pytest.raises(ValidationError):
        validate_timeline(base_timeline(resolution=(1080, 1920)))


def test_fps_restricted():
    with pytest.raises(ValidationError):
        validate_timeline(base_timeline(fps=60))


def test_scene_ids_unique():
    s2 = Scene(id="S01", start_sec=6.0, end_sec=11.0)
    with pytest.raises(ValidationError):
        validate_timeline(base_timeline(
            scenes=[Scene(id="S01", start_sec=0.0, end_sec=6.0), s2]))


def test_scenes_must_be_monotonic():
    scenes = [
        Scene(id="S01", start_sec=0.0, end_sec=6.0),
        Scene(id="S02", start_sec=5.5, end_sec=11.0),  # overlap
    ]
    with pytest.raises(ValidationError):
        validate_timeline(base_timeline(scenes=scenes))


def test_duration_must_match_last_scene():
    with pytest.raises(ValidationError):
        validate_timeline(base_timeline(duration=99.0))


def test_caption_inside_scene_accepted():
    cap = CaptionSegment(text="x", start_sec=5.0, end_sec=6.0)
    sc = Scene(id="S01", start_sec=0.0, end_sec=6.0, captions=[cap])
    assert sc.captions[0].end_sec == 6.0


def test_caption_outside_scene_rejected():
    cap = CaptionSegment(text="x", start_sec=5.0, end_sec=7.5)  # past scene end
    with pytest.raises(ValidationError):
        Scene(id="S01", start_sec=0.0, end_sec=6.0, captions=[cap])


def test_caption_too_short_rejected():
    with pytest.raises(ValidationError):
        CaptionSegment(text="x", start_sec=1.0, end_sec=1.2)


def test_caption_overlap_rejected():
    with pytest.raises(ValidationError):
        Scene(id="S01", start_sec=0.0, end_sec=9.0, captions=[
            CaptionSegment(text="a", start_sec=1.0, end_sec=3.0),
            CaptionSegment(text="b", start_sec=2.5, end_sec=5.0)])


def test_callout_bbox_validation():
    with pytest.raises(ValidationError):
        Callout(bbox=(10, 10, 0, 50), label="x", start_sec=0, end_sec=1)
    ok = Callout(bbox=(10, 10, 40, 50), label="x", start_sec=0, end_sec=1)
    assert ok.bbox[2] == 40


def test_aspect_916_valid():
    tl = validate_timeline(base_timeline(
        aspect_ratio="9:16", resolution=(1080, 1920)))
    assert tl.resolution == (1080, 1920)
