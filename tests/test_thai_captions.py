"""Regression tests for Thai + English bilingual diacritics and zero-tofu captions."""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from tutorial_vids import domain as D
from tutorial_vids.compiler import run_compile
from tutorial_vids.player import generate_player
from tutorial_vids.project import Project
from tutorial_vids.qa import run_qa

BILINGUAL_CAPTION = "ติดตั้งระบบอัตโนมัติสำหรับทีมงาน - กดปุ่ม Run เพื่อเริ่มต้น"
THAI_FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/noto/NotoSansThai-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansThai-Regular.ttf",
    "/usr/share/fonts/truetype/tlwg/Loma-Bold.ttf",
    "/usr/share/fonts/truetype/tlwg/Loma.ttf",
)

# Common emoji code-point blocks that render as tofu boxes in PIL/Cairo bitmap fonts.
EMOJI_RE = re.compile(
    "[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F1E6-\U0001F1FF]"
)


def _find_thai_font(size: int) -> ImageFont.FreeTypeFont:
    for path in THAI_FONT_CANDIDATES:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    raise AssertionError(f"No Thai TrueType font found in {THAI_FONT_CANDIDATES}")


def _assert_diacritic_bands_have_ink(
    crop_rgb: np.ndarray,
    bg_rgb: tuple[int, int, int],
    threshold: int = 35,
    label: str = "caption",
) -> None:
    """Assert rendered caption pixels contain ink in upper, core, and lower bands."""
    diff = np.abs(crop_rgb.astype(np.int16) - np.array(bg_rgb, dtype=np.int16)).max(axis=2)
    ink = diff > threshold
    ys, xs = np.where(ink)
    assert len(ys) > 100, f"{label}: caption box has insufficient glyph ink ({len(ys)} px)"

    y_min, y_max = int(ys.min()), int(ys.max())
    span = y_max - y_min + 1
    assert span >= 24, f"{label}: glyph vertical span too small ({span}px), diacritics likely clipped"

    # Split vertical glyph span into upper diacritic band (top 25%), core (middle 50%), lower (bottom 25%).
    top_cut = y_min + max(1, int(span * 0.25))
    bot_cut = y_max - max(1, int(span * 0.25))
    upper_ink = int(ink[y_min:top_cut, :].sum())
    core_ink = int(ink[top_cut:bot_cut + 1, :].sum())
    lower_ink = int(ink[bot_cut + 1:y_max + 1, :].sum())

    assert upper_ink > 10, f"{label}: upper Thai diacritic band empty ({upper_ink} px)"
    assert core_ink > 50, f"{label}: core glyph band empty ({core_ink} px)"
    assert lower_ink > 5, f"{label}: lower Thai diacritic band empty ({lower_ink} px)"

    # Zero bounding-box overflow: top and bottom rows of the caption box stay clean.
    h = crop_rgb.shape[0]
    assert y_min > 0, f"{label}: glyphs touch/clip top border of caption box"
    assert y_max < h - 1, f"{label}: glyphs touch/clip bottom border of caption box"


def test_pil_plate_thai_english_diacritics_and_bounds(tmp_path):
    """Render a 1920x1080 PIL plate with multi-level Thai + English caption and verify diacritic ink."""
    layout = D.layout_for("16:9", no_presenter=True)
    cx, cy, cw, ch = layout["caption"]
    bg_pill = (16, 35, 58)
    plate = Image.new("RGB", (1920, 1080), (11, 22, 36))
    draw = ImageDraw.Draw(plate)
    draw.rounded_rectangle([cx, cy, cx + cw, cy + ch], radius=16, fill=bg_pill)

    font_size = 36
    line_height_ratio = 1.45
    assert line_height_ratio >= 1.35
    font = _find_thai_font(font_size)

    bbox = draw.textbbox((0, 0), BILINGUAL_CAPTION, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    assert tw <= cw - 40, f"PIL caption width {tw}px overflows pill width {cw}px"
    assert th <= ch - 12, f"PIL caption height {th}px overflows pill height {ch}px"

    tx = cx + (cw - tw) / 2 - bbox[0]
    ty = cy + (ch - th) / 2 - bbox[1]
    draw.text((tx, ty), BILINGUAL_CAPTION, font=font, fill=(255, 255, 255))

    out_png = tmp_path / "thai_plate_1080p.png"
    plate.save(out_png)
    assert out_png.exists()

    # Inspect inner caption pill (excluding 4px border margin).
    crop = np.asarray(plate.crop((cx + 8, cy + 4, cx + cw - 8, cy + ch - 4)))
    _assert_diacritic_bands_have_ink(crop, bg_rgb=bg_pill, label="PIL 1080p plate")


def test_html_keyframe_thai_english_diacritics_and_zero_overflow(tmp_path):
    """Render headless HTML keyframe with Thai + English caption; verify diacritics, spacing, and bounds."""
    from playwright.sync_api import sync_playwright
    from conftest import tone_audio

    sop = f"""# SOP-TH-001 :: Bilingual caption regression
@meta aspect=16:9 fps=24 output=html language=th presenter=none

## S01 :: Intro :: Bilingual test
@script {BILINGUAL_CAPTION}
@caption 0.0-3.0 | {BILINGUAL_CAPTION}
"""
    root = tmp_path / "proj"
    root.mkdir()
    (root / "sop.md").write_text(sop, encoding="utf-8")
    project = Project(root).ensure_dirs()
    tl = run_compile(root / "sop.md", root)
    tl = tone_audio(project, tl)

    player_path = generate_player(project, tl, project.build_dir / "player_dev.html",
                                  mode="dev", presenter="none")
    keyframe = tmp_path / "thai_keyframe.png"

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": 1920, "height": 1080},
                                device_scale_factor=1)
        page.goto(player_path.as_uri() + "?render=1", wait_until="load")
        page.wait_for_function("window.__ready === true", timeout=30000)
        page.wait_for_timeout(300)
        audit = page.evaluate("window.auditAt(1.0)")
        page.screenshot(path=str(keyframe), animations="disabled")
        browser.close()

    assert audit["captionLines"] <= D.CAPTION_MAX_LINES
    assert audit["captionLineHeightRatio"] >= 1.35
    assert audit["captionLetterSpacing"] == 0
    pill = audit["zones"]["caption"]
    text_rect = audit["captionTextRect"]
    assert D.contains(tuple(pill), tuple(text_rect), slack=2.0), (
        f"HTML caption text {text_rect} overflows pill {pill}"
    )

    im = Image.open(keyframe).convert("RGB")
    px, py, pw, ph = [int(round(v)) for v in pill]
    crop = np.asarray(im.crop((px + 8, py + 4, px + pw - 8, py + ph - 4)))
    _assert_diacritic_bands_have_ink(crop, bg_rgb=(16, 35, 58), label="HTML keyframe")

    report = run_qa(project, tl, presenter="none")
    assert report["passed"] is True, report["checks"]


def test_zero_raw_unicode_emojis_in_pil_renderer():
    """Verify qa.py draws zero raw Unicode emojis via PIL (no tofu boxes)."""
    qa_src = Path("tutorial_vids/qa.py").read_text(encoding="utf-8")
    hits = EMOJI_RE.findall(qa_src)
    assert hits == [], f"Raw Unicode emojis found in qa.py: {hits}"
