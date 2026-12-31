"""CLI facade for the No-Tasweer pose engine (used by scripts/render_atlas_poses.cjs)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tutorial_vids.project import Project, resolve_project_dir  # noqa: E402
from tutorial_vids.visual.presenter import (  # noqa: E402
    atlas_alignment_report, generate_atlas_poses)


def main() -> int:
    ap = argparse.ArgumentParser(
        prog="render_atlas_poses",
        description="Rasterize the No-Tasweer character atlas into "
                    "presenter pose sprites with locked crown alignment.")
    ap.add_argument("--project", default=".")
    ap.add_argument("--poses", default=None,
                    help="comma-separated Presenter Poses (default: all 7)")
    ap.add_argument("--atlas", default=None, help="path to the atlas SVG")
    ap.add_argument("--force", action="store_true", help="re-render even if cached")
    args = ap.parse_args()

    project = Project(resolve_project_dir(args.project)).ensure_dirs()
    poses = args.poses.split(",") if args.poses else None
    out = generate_atlas_poses(project, poses=poses, svg_override=args.atlas,
                               force=args.force)
    for pose, path in sorted(out.items()):
        print(f"sprite: {pose:14s} -> {path}")
    report = atlas_alignment_report(project, poses)
    print(json.dumps({"crown_spread_px": report["crown_spread_px"],
                      "aligned": report["aligned"],
                      "missing": report["missing"]}, indent=2))
    return 0 if report["aligned"] else 1


if __name__ == "__main__":
    sys.exit(main())
