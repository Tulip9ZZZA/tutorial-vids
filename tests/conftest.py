"""Shared fixtures: tiny real projects built with the tone engine (offline)."""
import json
from pathlib import Path

import pytest

MINI_SOP = """# SOP-TST-001 :: Tiny test sop
@meta aspect=16:9 fps=24 output=both language=en presenter=none

## S01 :: Setup :: Do the first thing
@pose greeting
@script Do the first thing now. Then check the result twice.
@caption 0.0-2.4 | Do the **first thing** now.
@caption 2.4-4.6 | Then check the result twice.

## S02 :: Deploy :: Do the second thing
@pose neutral
@script Do the second thing carefully. Do not skip any step.
@caption 0.0-2.6 | Do the **second thing** carefully.
@caption 2.6-5.0 | Do not skip any step.
"""


def make_project(tmp_path: Path, sop_text: str = MINI_SOP) -> Path:
    root = tmp_path / "proj"
    root.mkdir()
    (root / "sop.md").write_text(sop_text, encoding="utf-8")
    return root


def compile_project(tmp_path: Path, sop_text: str = MINI_SOP):
    from tutorial_vids.compiler import run_compile
    from tutorial_vids.project import Project
    root = make_project(tmp_path, sop_text)
    project = Project(root).ensure_dirs()
    tl = run_compile(root / "sop.md", root)
    return project, tl


def tone_audio(project, tl):
    """Run the tone TTS pass (offline, deterministic)."""
    from tutorial_vids.audio.tts_pass import tts_pass
    return tts_pass(project, tl, engine="tone")


@pytest.fixture
def compiled(tmp_path):
    project, tl = compile_project(tmp_path)
    return project, tl


@pytest.fixture
def with_audio(tmp_path):
    project, tl = compile_project(tmp_path)
    tl = tone_audio(project, tl)
    return project, tl
