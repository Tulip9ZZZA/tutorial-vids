"""Upgrade D-1: project paths resolve relative to the project dir, never
double-joined — identical non-nested `build/out` whether the CLI runs from the
repo root or from inside the project."""
from pathlib import Path

import pytest
from click.testing import CliRunner

from tutorial_vids.cli import main
from tutorial_vids.project import resolve_project_dir

ONE_SCENE_SOP = """# SOP-PTH-001 :: Path regression
@meta aspect=16:9 fps=24 output=both language=en presenter=none

## S01 :: Intro :: Only scene
@script This is the only scene in the path regression project.
@caption 0.0-2.0 | The **only scene**.
"""


@pytest.fixture
def proj(tmp_path, monkeypatch):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "sop.md").write_text(ONE_SCENE_SOP, encoding="utf-8")
    return root


def test_double_join_repaired_from_inside(proj, monkeypatch):
    monkeypatch.chdir(proj)
    assert resolve_project_dir("proj") == proj          # cd proj && --project proj
    assert resolve_project_dir(".") == proj             # cd proj && --project .
    assert resolve_project_dir(None) == proj            # cd proj (no arg)


def test_explicit_absolute_dir_wins_even_inside(proj, monkeypatch):
    fresh = proj.parent / "fresh"
    fresh.mkdir()
    monkeypatch.chdir(proj)                             # cwd holds sop.md!
    assert resolve_project_dir(str(fresh)) == fresh     # explicit target respected


def test_from_parent_dir(proj, monkeypatch):
    monkeypatch.chdir(proj.parent)
    assert resolve_project_dir("proj") == proj
    assert resolve_project_dir(str(proj)) == proj


def test_sop_parent_used_when_no_project_arg(proj, monkeypatch):
    monkeypatch.chdir(proj.parent)
    assert resolve_project_dir(None, proj / "sop.md") == proj


def test_legacy_nested_artifact_dir_collapses(proj):
    nested = proj / "build" / "out" / "build" / "out"
    (nested.parent / nested.name).mkdir(parents=True)   # build/out/build/out
    (nested / "timeline.json").write_text("{}", encoding="utf-8")
    resolved = resolve_project_dir(str(proj / "build" / "out"))
    assert resolved == proj / "build" / "out"


def _run_build(runner, cwd, args, monkeypatch, proj):
    monkeypatch.chdir(cwd)
    result = runner.invoke(main, ["build", "--sop", *args[:1], "--project",
                                  *args[1:], "--engine", "tone",
                                  "--format", "both", "--skip-qa"],
                           catch_exceptions=False)
    return result


def test_build_identical_out_paths_from_root_and_inside(proj, monkeypatch):
    runner = CliRunner()
    out_mp4 = proj / "build" / "out" / "sop-pth-001_16x9.mp4"
    out_html = proj / "build" / "out" / "sop-pth-001_player.html"

    # from repo-root-like parent
    _run_build(runner, proj.parent, ["proj/sop.md", "proj"], monkeypatch, proj)
    assert out_mp4.exists(), "mp4 under proj/build/out"
    assert out_html.exists()

    # from inside the project dir
    _run_build(runner, proj, ["sop.md", "."], monkeypatch, proj)
    assert out_mp4.exists()

    # the double-join case that used to nest: cd proj && --project proj
    _run_build(runner, proj, ["sop.md", "proj"], monkeypatch, proj)
    assert out_mp4.exists()

    # no nested duplicates anywhere
    strays = [p for p in proj.rglob("*")
              if p.is_dir() and p.name == "proj" and p != proj]
    assert strays == [], f"nested project dirs leaked: {strays}"
    assert not (proj / "proj").exists()
    # exactly one build/out
    outs = list(proj.rglob("sop-pth-001_16x9.mp4"))
    assert outs == [out_mp4], f"duplicated outputs: {outs}"
