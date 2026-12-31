"""US-006: QA gate passes on good projects, fails on injected overlaps."""
import json

from tutorial_vids.qa import run_qa


def test_qa_passes_on_good_project(with_audio):
    report = run_qa(with_audio[0], with_audio[1])
    assert report["passed"] is True, report["checks"]
    assert (with_audio[0].qa_dir / "qa_report.json").exists()
    assert (with_audio[0].qa_dir / "contact_sheet.png").exists()
    keyframes = list(with_audio[0].qa_dir.glob("keyframe_*.png"))
    assert len(keyframes) == 5


def test_qa_flags_caption_overflow(tmp_path):
    """A 3+ line caption must fail the layout audit (max 2 lines rule)."""
    from conftest import compile_project, tone_audio
    project, tl = compile_project(tmp_path)
    tl = tone_audio(project, tl)
    filler = " ".join(f"word {i} lorem ipsum dolor sit amet" for i in range(30))
    tl.scenes[0].captions[0].text = filler  # same window, overflowing text
    report = run_qa(project, tl)
    assert report["passed"] is False
    layout = next(c for c in report["checks"] if c["name"] == "layout_audit")
    assert layout["ok"] is False
