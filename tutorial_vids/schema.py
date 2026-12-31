"""timeline.json schema — validated single source of truth (pydantic v2)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Literal, Optional

from pydantic import BaseModel, Field, model_validator

from . import domain as D

Time = float


class Callout(BaseModel):
    """Timed pointer on the visual. bbox is in Shot Space (source image px)."""
    bbox: tuple[float, float, float, float]
    label: str
    start_sec: Time
    end_sec: Time
    tone: Literal["amber", "teal"] = "amber"
    suppressed: bool = False  # visual sourcing gate may suppress mockup callouts

    @model_validator(mode="after")
    def _check(self) -> "Callout":
        x, y, w, h = self.bbox
        if w <= 0 or h <= 0:
            raise ValueError(f"callout bbox width/height must be > 0, got {self.bbox}")
        if self.end_sec < self.start_sec:
            raise ValueError("callout end_sec < start_sec")
        return self


class CaptionSegment(BaseModel):
    text: str
    highlight_words: list[str] = Field(default_factory=list)
    start_sec: Time
    end_sec: Time

    @model_validator(mode="after")
    def _check(self) -> "CaptionSegment":
        if self.end_sec - self.start_sec < D.MIN_CAPTION_DUR - 1e-6:
            raise ValueError(
                f"caption shorter than {D.MIN_CAPTION_DUR}s: [{self.start_sec}, {self.end_sec}]")
        if self.end_sec < self.start_sec:
            raise ValueError("caption end_sec < start_sec")
        return self


class VisemeRun(BaseModel):
    t0: Time
    t1: Time
    viseme: Literal["sil", "ai", "e", "o", "mbp", "fv"]


class CaptureAction(BaseModel):
    click: Optional[str] = None
    fill: Optional[str] = None        # "selector=value"
    wait: Optional[float] = None      # seconds
    press: Optional[str] = None


class CapturePlan(BaseModel):
    """Mode B plan for one scene (playwright capture)."""
    url: str
    state: Optional[str] = None       # storageState.json path (relative to project)
    wait: float = 0.8                 # settle wait after goto
    actions: list[CaptureAction] = Field(default_factory=list)
    mask: list[str] = Field(default_factory=list)      # PII selectors
    spot: list[str] = Field(default_factory=list)      # "selector=label" bbox extraction


class Scene(BaseModel):
    id: str
    chapter: str = "Guide"
    title: str = ""
    script_plain: str = ""
    script_ssml: str = ""
    start_sec: Time
    end_sec: Time
    visual_source: Literal["user_shot", "playwright_capture", "ui_mockup"] = "ui_mockup"
    shot_path: Optional[str] = None            # relative to project root
    capture: Optional[CapturePlan] = None
    callouts: list[Callout] = Field(default_factory=list)
    captions: list[CaptionSegment] = Field(default_factory=list)
    presenter_pose: Literal[
        "greeting", "count_3", "count_5", "pinch_warning",
        "framing", "open_reveal", "neutral",
    ] = "neutral"
    audio_path: Optional[str] = None           # relative to project root
    viseme_track: list[VisemeRun] = Field(default_factory=list)  # mascot mode only

    @model_validator(mode="after")
    def _check(self) -> "Scene":
        if not self.id.upper().startswith("S") or not self.id[1:].isdigit():
            raise ValueError(f"scene id must look like S01, got {self.id!r}")
        if self.end_sec <= self.start_sec:
            raise ValueError(f"scene {self.id}: end_sec must be > start_sec")
        for i, c in enumerate(self.captions):
            if c.start_sec < self.start_sec - 1e-6 or c.end_sec > self.end_sec + 1e-6:
                raise ValueError(
                    f"scene {self.id} caption {i} [{c.start_sec},{c.end_sec}] "
                    f"outside scene [{self.start_sec},{self.end_sec}]")
        prev = None
        for c in self.captions:
            if prev is not None and c.start_sec < prev.end_sec - 1e-6:
                raise ValueError(f"scene {self.id}: captions overlap")
            prev = c
        return self


class Timeline(BaseModel):
    sop_id: str
    title: str
    aspect_ratio: Literal["16:9", "9:16"]
    resolution: tuple[int, int]
    fps: int
    output_mode: Literal["mp4", "html", "both"]
    language: str = "en"
    voice: Optional[str] = None
    presenter: Literal["photo", "mascot", "atlas", "none"] = "photo"
    no_presenter: bool = False
    duration: Time
    scenes: list[Scene]
    audio_master: Optional[str] = None
    generated_by: str = "tutorial-vids"
    created: str = ""

    @model_validator(mode="after")
    def _check(self) -> "Timeline":
        if D.ASPECT_SIZES.get(self.aspect_ratio) != self.resolution:
            raise ValueError(
                f"resolution {self.resolution} does not match aspect {self.aspect_ratio}")
        if self.fps not in D.FPS_ALLOWED:
            raise ValueError(f"fps must be 24 or 30, got {self.fps}")
        if not self.scenes:
            raise ValueError("timeline needs at least one scene")
        ids = [s.id for s in self.scenes]
        if len(set(ids)) != len(ids):
            raise ValueError(f"duplicate scene ids: {ids}")
        prev = None
        for s in self.scenes:
            if prev is not None and s.start_sec < prev.end_sec - 1e-6:
                raise ValueError(
                    f"scene {s.id} starts before scene {prev.id} ends (gap/overlap)")
            prev = s
        last = self.scenes[-1]
        if abs(self.duration - last.end_sec) > 0.01:
            raise ValueError(
                f"duration {self.duration} != last scene end {last.end_sec}")
        return self


def validate_timeline(data: dict) -> Timeline:
    """Parse + validate a timeline dict; raises pydantic.ValidationError on failure."""
    return Timeline.model_validate(data)


def load_timeline(path: str | Path) -> Timeline:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_timeline(data)


def dump_timeline(tl: Timeline, path: str | Path) -> None:
    Path(path).write_text(
        json.dumps(tl.model_dump(), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8")
