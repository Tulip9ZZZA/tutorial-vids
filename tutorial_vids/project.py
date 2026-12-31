"""Project directory layout. A Project holds every pipeline artifact."""
from __future__ import annotations

from pathlib import Path

MARKERS = ("timeline.json", "sop.md")


def _has_marker(directory: Path) -> bool:
    return any((directory / marker).exists() for marker in MARKERS)


def resolve_project_dir(project_arg: str | Path | None = None,
                        sop_path: str | Path | None = None) -> Path:
    """Resolve the Project root without ever double-joining it.

    Precedence:
      1. explicit --project resolved from cwd — when it already holds
         `timeline.json`/`sop.md` it is the project, period.
      2. `cd demo && --project demo` double-join repair: a bare name that
         resolves under the cwd with the same name as the cwd, while the cwd
         itself holds markers, means the caller meant the cwd.
      3. legacy nested artifact dir (`demo/build/out` containing a same-named
         subdirectory with markers) collapses one level down.
      4. otherwise the explicit dir (fresh project).
    With no --project: the SOP Spec's parent, else the cwd.
    """
    cwd = Path.cwd()
    if project_arg:
        arg = Path(str(project_arg)).expanduser()
        root = (arg if arg.is_absolute() else cwd / arg).resolve()
        if _has_marker(root):
            return root
        if (not arg.is_absolute() and arg.as_posix() == cwd.name
                and root != cwd and _has_marker(cwd)):
            return cwd
        nested = root / root.name
        if _has_marker(nested):
            return nested
        return root
    if sop_path:
        return Path(str(sop_path)).expanduser().resolve().parent
    return cwd


class Project:
    def __init__(self, root: str | Path):
        self.root = Path(root).resolve()

    # --- fixed paths (GLOSSARY: Project) ---
    @property
    def sop_path(self) -> Path: return self.root / "sop.md"
    @property
    def timeline_path(self) -> Path: return self.root / "timeline.json"
    @property
    def tts_script_path(self) -> Path: return self.root / "tts_script.md"
    @property
    def checklist_path(self) -> Path: return self.root / "MOCKUP_CHECKLIST.md"
    @property
    def capture_plan_path(self) -> Path: return self.root / "capture.json"
    @property
    def options_path(self) -> Path: return self.root / "build" / "options.json"
    @property
    def shots_dir(self) -> Path: return self.root / "shots"
    @property
    def audio_dir(self) -> Path: return self.root / "audio"
    @property
    def build_dir(self) -> Path: return self.root / "build"
    @property
    def qa_dir(self) -> Path: return self.root / "build" / "qa"
    @property
    def out_dir(self) -> Path: return self.root / "build" / "out"
    @property
    def presenter_dir(self) -> Path: return self.root / "presenter"

    def ensure_dirs(self) -> "Project":
        for d in (self.shots_dir, self.audio_dir, self.build_dir, self.qa_dir,
                  self.out_dir):
            d.mkdir(parents=True, exist_ok=True)
        return self

    def resolve(self, rel: str | None) -> Path | None:
        if rel is None:
            return None
        p = Path(rel)
        return p if p.is_absolute() else self.root / p

    def has_timeline(self) -> bool:
        return self.timeline_path.exists()
