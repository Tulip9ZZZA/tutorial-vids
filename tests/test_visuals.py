"""US-004: visual sourcing gate — Mode A suppression + bbox json merge."""
from PIL import Image

from tutorial_vids.schema import Callout
from tutorial_vids.visual.shots import resolve_visuals


def _shot(project, scene_id, size=(1920, 1080)):
    project.shots_dir.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, "#336699").save(project.shots_dir / f"{scene_id}.png")


def test_user_shot_without_json_suppresses_mockup_callouts(tmp_path):
    from conftest import compile_project
    project, tl = compile_project(tmp_path)
    _shot(project, "S01")
    tl.scenes[0].callouts = [Callout(bbox=(1, 1, 10, 10), label="fake",
                                     start_sec=1.0, end_sec=2.0)]
    resolve_visuals(project, tl, write_checklist=False)
    sc = tl.scenes[0]
    assert sc.visual_source == "user_shot"
    assert sc.shot_path == "shots/S01.png"
    assert all(co.suppressed for co in sc.callouts)


def test_bbox_json_replaces_callouts(tmp_path):
    import json
    from conftest import compile_project
    project, tl = compile_project(tmp_path)
    _shot(project, "S01")
    (project.shots_dir / "S01.json").write_text(json.dumps({
        "callouts": [{"label": "Real button", "bbox": [500, 300, 220, 80]}]}))
    tl.scenes[0].callouts = [Callout(bbox=(1, 1, 10, 10), label="Real button",
                                     start_sec=1.0, end_sec=2.0)]
    resolve_visuals(project, tl, write_checklist=False)
    co = tl.scenes[0].callouts[0]
    assert not co.suppressed
    assert co.bbox == (500.0, 300.0, 220.0, 80.0)


def test_mockup_scenes_listed_in_checklist(tmp_path):
    from conftest import compile_project
    project, tl = compile_project(tmp_path)
    resolve_visuals(project, tl, write_checklist=True)
    text = project.checklist_path.read_text(encoding="utf-8")
    for sc in tl.scenes:
        if sc.visual_source == "ui_mockup":
            assert sc.id in text


def test_gate_wires_auto_shot_for_mockup(tmp_path):
    """shots/SXX.png present but SOP lacks @shot -> gate adopts it (Mode A wins)."""
    from conftest import compile_project
    project, tl = compile_project(tmp_path)
    _shot(project, "S01")
    resolve_visuals(project, tl, write_checklist=False)
    assert tl.scenes[0].visual_source == "user_shot"
    assert tl.scenes[0].shot_path == "shots/S01.png"
