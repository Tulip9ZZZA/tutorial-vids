"""Domain constants: layout zones, palette, timing rules.

Single source of geometric truth (ADR-012). Consumers: player, renderer, QA,
mockup generator. All rects are (x, y, w, h) in canvas Display Space.
"""
from __future__ import annotations

FPS_DEFAULT = 24
FPS_ALLOWED = (24, 30)

ASPECT_SIZES: dict[str, tuple[int, int]] = {
    "16:9": (1920, 1080),
    "9:16": (1080, 1920),
}

ASPECT_LAYOUTS: dict[str, dict[str, tuple[int, int, int, int]]] = {
    "16:9": {
        "top_bar": (0, 0, 1920, 64),
        "viewport": (296, 72, 1580, 888),
        "viewport_full": (110, 72, 1700, 888),  # --presenter none (centered)
        "presenter": (14, 482, 268, 476),
        "caption": (296, 966, 1580, 102),
        "caption_full": (110, 966, 1700, 102),  # centered beneath full viewport
    },
    "9:16": {
        "top_bar": (0, 0, 1080, 64),
        "viewport": (40, 72, 1000, 1400),
        "viewport_full": (40, 72, 1000, 1400),
        "presenter": (40, 1488, 240, 240),
        "caption": (40, 1748, 1000, 120),
        "caption_full": (40, 1748, 1000, 120),
    },
}

PROGRESS_BAR_Y = 60
PROGRESS_BAR_H = 4

COLORS: dict[str, str] = {
    "bg": "#0B1624",
    "stage": "#F7F5F0",
    "navy": "#10233A",
    "navy_soft": "#1A314C",
    "navy_deep": "#1D3E4A",
    "teal": "#17B9A8",
    "deep_teal": "#0F8F82",
    "amber": "#FFB43D",
    "orange": "#E86F3A",
    "text_muted": "#9FB2C6",
    "cream_border": "#D5CEC0",
}

# --- Timing rules (ADR-004 / GLOSSARY) ---
BREATH_GAP = 0.32              # seconds between scene audios when concatenating
NATURAL_PAUSE_MS = 420         # `...` in script_plain
SILENCE_NOISE_DB = -32         # silencedetect noise floor
SILENCE_MIN_D = 0.22           # silencedetect min duration
SNAP_TOLERANCE = 0.9           # max seconds a boundary may move to a valley
MIN_CAPTION_DUR = 0.6          # seconds
MIN_SCENE_DUR = 3.0            # seconds
POSE_HOLD_RANGE = (3.5, 5.5)   # presenter pose hold on semantic beats
SCENE_FADE_S = 0.28            # player scene fade-in
TAG_FADE_S = 0.4               # callout tag/ring fade-in

# --- Motion rules ---
DISSOLVE_FRAMES = 8            # presenter beat / scene cut cross-dissolve
TAG_DISSOLVE_FRAMES = 4        # callout state change cross-dissolve
CAPTION_MAX_LINES = 2
CAPTION_MAX_CHARS_PER_LINE = 34
CAPTION_LINE_HEIGHT = 1.45
CAPTION_FONT_SIZE = 36         # px, 16:9; scaled for 9:16 by layout

LOUDNORM = "loudnorm=I=-14:TP=-1.2:LRA=9"
RAW_MIC_CHAIN = (
    "highpass=f=85,"
    "afftdn,"
    "equalizer=frequency=2800:width_type=q:width=1.0:gain=2.5"
)

PRESENTER_POSES = (
    "greeting",
    "count_3",
    "count_5",
    "pinch_warning",
    "framing",
    "open_reveal",
    "neutral",
)

VISUAL_SOURCES = ("user_shot", "playwright_capture", "ui_mockup")

VISEMES = ("sil", "ai", "e", "o", "mbp", "fv")

OUTPUT_MODES = ("mp4", "html", "both")

TTS_ENGINES = ("auto", "edge", "pyttsx3", "tone")


def layout_for(aspect_ratio: str, no_presenter: bool = False) -> dict[str, tuple[int, int, int, int]]:
    """Layout zones for an aspect; --presenter none widens the viewport and
    centers the captions, and removes the presenter card entirely (upgrade D-3)."""
    base = ASPECT_LAYOUTS[aspect_ratio]
    zones = dict(base)
    if no_presenter:
        zones["viewport"] = zones["viewport_full"]
        zones["caption"] = zones["caption_full"]
        zones.pop("presenter", None)
    zones.pop("viewport_full", None)
    zones.pop("caption_full", None)
    return zones


def contains(outer: tuple[float, float, float, float], inner: tuple[float, float, float, float], slack: float = 0.0) -> bool:
    ox, oy, ow, oh = outer
    ix, iy, iw, ih = inner
    return (ix >= ox - slack and iy >= oy - slack
            and ix + iw <= ox + ow + slack and iy + ih <= oy + oh + slack)


def intersection_area(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    w = min(ax + aw, bx + bw) - max(ax, bx)
    h = min(ay + ah, by + bh) - max(ay, by)
    return max(0.0, w) * max(0.0, h)
