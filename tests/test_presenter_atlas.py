"""Upgrade D-2/D-3: No-Tasweer atlas pose engine + --presenter modes."""
import re
import xml.etree.ElementTree as ET

from tutorial_vids import domain as D
from tutorial_vids.visual.presenter import (BASE_SCALE, POSE_VIEW_MAP,
                                            atlas_alignment_report,
                                            generate_atlas_poses)
from tutorial_vids.schema import validate_timeline
from tutorial_vids.project import Project


def _mini_atlas_project(tmp_path):
    sop = """# SOP-ATL-001 :: Atlas presenter
@meta aspect=16:9 fps=24 output=both language=en presenter=atlas

## S01 :: Intro :: Meet the operator
@pose greeting
@script Meet the operator who runs this procedure.
@caption 0.0-2.4 | Meet the **operator**.
"""
    root = tmp_path / "proj"
    root.mkdir()
    (root / "sop.md").write_text(sop, encoding="utf-8")
    project = Project(root).ensure_dirs()
    from tutorial_vids.compiler import run_compile
    tl = run_compile(root / "sop.md", root)
    return project, tl


def test_no_tasweer_atlas_source_is_faceless():
    """Structural check: the atlas draws no facial features (No-Tasweer rule)."""
    from tutorial_vids.visual.presenter import DEFAULT_ATLAS
    tree = ET.parse(DEFAULT_ATLAS)
    hits = []
    for el in tree.getroot().iter():
        for v in (el.get("id"), el.get("class"), el.tag):
            if v and re.search(
                    r"\b(eye|eyes|nose|mouth|pupil|iris|lip|eyebrow|eyelash)s?\b",
                    str(v).lower()):
                hits.append(v)
    assert hits == [], f"facial features found in atlas: {hits}"


def test_atlas_pose_map_covers_all_domain_poses():
    assert set(POSE_VIEW_MAP) == set(D.PRESENTER_POSES)


def test_sprites_deterministic_and_aligned(tmp_path):
    project, tl = _mini_atlas_project(tmp_path)
    first = generate_atlas_poses(project, force=True)
    report = atlas_alignment_report(project)
    assert report["aligned"], report
    assert report["crown_spread_px"] <= 2
    assert not report["missing"]
    # deterministic: re-render byte-identical
    import shutil
    backup = tmp_path / "copy"
    backup.mkdir()
    for pose, path in first.items():
        shutil.copy(path, backup / path.name)
    generate_atlas_poses(project, force=True)
    for pose, path in first.items():
        assert path.read_bytes() == (backup / path.name).read_bytes(), pose


def test_sprite_geometry_matches_card(tmp_path):
    from PIL import Image
    project, _ = _mini_atlas_project(tmp_path)
    out = generate_atlas_poses(project, force=True)
    for pose, path in out.items():
        with Image.open(path) as im:
            assert im.size == (268, 476), pose
            assert im.mode == "RGBA"


def test_base_scale_locks_crown_and_chin():
    # crown(11) -> 24, chin(79.5) -> 236 with the same scale
    s = BASE_SCALE
    assert abs(24 + (79.5 - 11) * s - 236.0) < 1e-6


def test_none_layout_bounds():
    """--presenter none: centered full viewport + centered captions, no card."""
    z = D.layout_for("16:9", no_presenter=True)
    assert z["viewport"] == (110, 72, 1700, 888)
    assert z["caption"] == (110, 966, 1700, 102)
    assert "presenter" not in z
    for a, b in (("top_bar", "viewport"), ("viewport", "caption")):
        assert D.intersection_area(z[a], z[b]) == 0.0


def test_schema_accepts_atlas_presenter():
    from test_schema import base_timeline
    tl = validate_timeline(base_timeline(presenter="atlas"))
    assert tl.presenter == "atlas"


def test_qa_atlas_presenter_check(tmp_path):
    from tutorial_vids.qa import run_qa
    project, tl = _mini_atlas_project(tmp_path)
    from conftest import tone_audio
    tl = tone_audio(project, tl)
    generate_atlas_poses(project, force=True)
    report = run_qa(project, tl, presenter="atlas")
    assert report["passed"], report["checks"]
    pc = report["presenter_check"]
    assert pc["ok"] and pc["crown_spread_px"] <= 2
    assert (project.build_dir / "qa" / "presenter_check.png").exists()


def test_atlas_presenter_path_prefers_atlas_and_falls_back(tmp_path):
    from tutorial_vids.visual.presenter import resolve_presenter_dir
    project, _ = _mini_atlas_project(tmp_path)
    # Without presenter/atlas/, fallback to presenter/
    assert resolve_presenter_dir(project, "atlas") == project.presenter_dir
    # Once presenter/atlas/ exists, atlas resolves directly to presenter/atlas/
    (project.presenter_dir / "atlas").mkdir(parents=True, exist_ok=True)
    assert resolve_presenter_dir(project, "atlas") == project.presenter_dir / "atlas"
