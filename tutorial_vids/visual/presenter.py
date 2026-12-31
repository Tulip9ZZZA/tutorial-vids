"""No-Tasweer Character Pose Engine (upgrade D-2).

Canonical source: `assets/character-view-atlas` `#character-view-atlas-8view` —
an 8-view 360° turnaround (45° intervals) of a faceless character (strictly no
eyes / eyebrows / nose / mouth drawn). This engine rasterizes the atlas views
into upper-body 268x476 transparent PNG sprites with LOCKED crown/chin
alignment: the CROWN and CHIN guides of the atlas (row-1 cells, origin y=66)
map to fixed sprite rows, so the head never jumps between Presenter Beats.

Semantic beat mapping (GLOSSARY: Presenter Pose -> atlas view):
  greeting      -> view-000 (Front, centered welcoming stance)
  open_reveal   -> view-045 (Front 3/4 Right, angled toward the UI viewport)
  framing       -> view-045 (Front 3/4 Right, slightly zoomed upper torso)
  count_3       -> view-315 (Front 3/4 Left, structured beat stance)
  count_5       -> view-000 (Front, full overview stance)
  pinch_warning -> view-090 (Right Profile, sharp focus toward the UI)
  neutral       -> view-000 (Front, baseline stance)
"""
from __future__ import annotations

import re
from pathlib import Path

from .. import domain as D

# --- atlas geometry (row-1 cells: group origin y=66) ---
CROWN_LOCAL_Y = 11.0    # CROWN guide: 77 - 66
CHIN_LOCAL_Y = 79.5     # CHIN guide: 145.5 - 66
FIGURE_CENTER_LOCAL_X = 100.0

# --- sprite contract (Presenter Card 268x476) ---
SPRITE_W, SPRITE_H = D.ASPECT_LAYOUTS["16:9"]["presenter"][2], \
    D.ASPECT_LAYOUTS["16:9"]["presenter"][3]
CROWN_TARGET_Y = 24.0
CHIN_TARGET_Y = 236.0
BASE_SCALE = (CHIN_TARGET_Y - CROWN_TARGET_Y) / (CHIN_LOCAL_Y - CROWN_LOCAL_Y)
CROWN_ALIGN_TOLERANCE_PX = 2

POSE_VIEW_MAP: dict[str, tuple[str, float]] = {
    "greeting": ("view-000", 1.00),
    "open_reveal": ("view-045", 1.00),
    "framing": ("view-045", 1.12),      # zoom anchored at crown
    "count_3": ("view-315", 1.00),
    "count_5": ("view-000", 1.00),
    "pinch_warning": ("view-090", 1.00),
    "neutral": ("view-000", 1.00),
}

VIEW_GROUP_RE = re.compile(r'translate\(\s*([\d.]+)\s*,\s*([\d.]+)\s*\)')

DEFAULT_ATLAS = Path(__file__).resolve().parents[2] / "assets" / \
    "character-atlas-8view.svg"


def resolve_presenter_dir(project, presenter: str = "atlas") -> Path:
    """Resolve sprite directory: atlas prefers presenter/atlas/, falling back to presenter/."""
    if presenter == "atlas":
        atlas_dir = project.presenter_dir / "atlas"
        return atlas_dir if atlas_dir.exists() else project.presenter_dir
    return project.presenter_dir


def atlas_svg_path(project=None, override: str | None = None) -> Path:
    if override:
        return Path(override).resolve()
    if project is not None:
        local = project.root / "assets" / "character-atlas-8view.svg"
        if local.exists():
            return local
    return DEFAULT_ATLAS


def _view_transforms(svg_text: str) -> dict[str, tuple[float, float]]:
    """view id -> (tx, ty) from its translate(...) group transform."""
    out: dict[str, tuple[float, float]] = {}
    for m in re.finditer(
            r'<g id="(view-\d+)"[^>]*transform="translate\(\s*([\d.]+)\s*,\s*([\d.]+)\s*\)"',
            svg_text):
        out[m.group(1)] = (float(m.group(2)), float(m.group(3)))
    return out


def _atlas_page_html(svg_text: str, view_id: str) -> str:
    """Full atlas with everything except the target view hidden + transparent bg."""
    hide_others = "\n".join(
        f"    g#{vid} {{ display:none !important; }}"
        for vid in _view_transforms(svg_text) if vid != view_id)
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
      html, body {{ margin:0; padding:0; background:transparent; }}
      svg {{ display:block; }}
      #sheet-header, #sheet-footer, g[id^="guides-"] {{ display:none; }}
      rect.cell-bg, text {{ display:none; }}
{hide_others}
    </style></head><body>{svg_text}</body></html>"""


def _rasterize_view(svg_path: Path, view_id: str) -> "object":
    """Full-page RGBA screenshot of one atlas view at DSF=4 (deterministic)."""
    import numpy as np
    from playwright.sync_api import sync_playwright
    svg_text = svg_path.read_text(encoding="utf-8")
    dsf = 4
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": 980, "height": 680},
                                device_scale_factor=dsf)
        page.set_content(_atlas_page_html(svg_text, view_id), wait_until="load")
        page.wait_for_timeout(120)
        png = page.screenshot(omit_background=True, animations="disabled")
        browser.close()
    import io
    from PIL import Image
    return np.asarray(Image.open(io.BytesIO(png)).convert("RGBA"), dtype=np.uint8)


def _crop_sprite(arr, center_x: float, zoom: float,
                 crown_global_y: float) -> "object":
    """Crop/scale to SPRITE_W x SPRITE_H with crown anchored at CROWN_TARGET_Y."""
    from PIL import Image
    dsf = 4.0
    eff = BASE_SCALE * zoom
    x0 = center_x - (SPRITE_W / 2.0) / eff
    y0 = crown_global_y - CROWN_TARGET_Y / eff
    w = SPRITE_W / eff
    h = SPRITE_H / eff
    px = (int(round(x0 * dsf)), int(round(y0 * dsf)),
          int(round((x0 + w) * dsf)), int(round((y0 + h) * dsf)))
    img = Image.fromarray(arr)
    sprite = img.crop(px).resize((SPRITE_W, SPRITE_H), Image.LANCZOS)
    return sprite


def generate_atlas_poses(project, poses: list[str] | None = None,
                         svg_override: str | None = None,
                         force: bool = False) -> dict[str, Path]:
    """Render Presenter Pose sprites -> presenter/atlas/pose_<pose>.png."""
    svg_path = atlas_svg_path(project, svg_override)
    if not svg_path.exists():
        raise FileNotFoundError(f"character atlas not found: {svg_path}")
    svg_text = svg_path.read_text(encoding="utf-8")
    transforms = _view_transforms(svg_text)
    poses = list(poses or POSE_VIEW_MAP.keys())
    out_dir = project.presenter_dir / "atlas"
    out_dir.mkdir(parents=True, exist_ok=True)

    rendered: dict[str, Path] = {}
    cache: dict[str, object] = {}
    for pose in poses:
        if pose not in POSE_VIEW_MAP:
            raise ValueError(f"unknown Presenter Pose {pose!r}; "
                             f"known: {sorted(POSE_VIEW_MAP)}")
        out = out_dir / f"pose_{pose}.png"
        if out.exists() and not force:
            rendered[pose] = out
            continue
        view_id, zoom = POSE_VIEW_MAP[pose]
        if view_id not in transforms:
            raise ValueError(f"atlas {svg_path.name} has no {view_id}")
        if view_id not in cache:
            cache[view_id] = _rasterize_view(svg_path, view_id)
        tx, ty = transforms[view_id]
        sprite = _crop_sprite(cache[view_id], tx + FIGURE_CENTER_LOCAL_X,
                              zoom, ty + CROWN_LOCAL_Y)
        sprite.save(out)
        rendered[pose] = out
    return rendered


def atlas_alignment_report(project, poses: list[str] | None = None) -> dict:
    """Crown (top-of-hair) Y per pose sprite; locked alignment means deltas
    stay within CROWN_ALIGN_TOLERANCE_PX across all poses."""
    import numpy as np
    out_dir = resolve_presenter_dir(project, "atlas")
    poses = list(poses or POSE_VIEW_MAP.keys())
    rows, deltas, missing = [], {}, []
    for pose in poses:
        f = out_dir / f"pose_{pose}.png"
        if not f.exists():
            missing.append(pose)
            continue
        alpha = np.asarray(Image_open_alpha(f))
        opaque = alpha > 16
        rows_ = np.where(opaque.any(axis=1))[0]
        crown = int(rows_[0]) if len(rows_) else -1
        rows.append({"pose": pose, "crown_y": crown, "path": str(f)})
        deltas[pose] = crown
    if deltas:
        ys = list(deltas.values())
        spread = max(ys) - min(ys)
    else:
        spread = None
    return {"rows": rows, "crown_spread_px": spread,
            "tolerance_px": CROWN_ALIGN_TOLERANCE_PX,
            "aligned": spread is not None and spread <= CROWN_ALIGN_TOLERANCE_PX,
            "missing": missing}


def Image_open_alpha(path):
    from PIL import Image
    return Image.open(path).convert("RGBA").split()[-1]
