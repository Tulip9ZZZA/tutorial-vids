"""Visual sourcing gate (ADR-011): Mode A user shots > Mode B capture > Mode C mockup."""
from __future__ import annotations

import json
from pathlib import Path

from ..schema import Callout, Timeline, dump_timeline


def _load_bbox_json(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        data = data.get("callouts", [])
    out = []
    for c in data:
        if isinstance(c, dict) and "bbox" in c and len(c["bbox"]) == 4:
            out.append({"label": str(c.get("label", "")),
                        "bbox": [float(x) for x in c["bbox"]],
                        "tone": c.get("tone", "amber")})
    return out


def _auto_times(scene, i: int, n: int) -> tuple[float, float]:
    """Stagger callouts across the middle 60% of the scene window."""
    span = (scene.end_sec - scene.start_sec) * 0.6
    t0 = scene.start_sec + (scene.end_sec - scene.start_sec) * 0.2 + span * i / max(n, 1)
    t1 = t0 + span / max(n, 1) * 0.8
    return round(t0, 3), round(round(t1, 3), 3)


def resolve_visuals(project, tl: Timeline, write_checklist: bool = True) -> dict:
    """Apply the sourcing gate to every scene; rewrites timeline.json.

    Returns summary {'user_shot': [...], 'playwright_capture': [...],
                     'ui_mockup': [...], 'suppressed': [...]}
    """
    summary = {"user_shot": [], "playwright_capture": [], "ui_mockup": [],
               "suppressed": []}
    for sc in tl.scenes:
        shot_file = project.resolve(sc.shot_path)
        # auto-wire plates produced by capture/mockup when the SOP has no @shot
        if not (sc.shot_path and shot_file and shot_file.exists()):
            auto = project.shots_dir / f"{sc.id}.png"
            if auto.exists():
                sc.shot_path = f"shots/{sc.id}.png"
                shot_file = auto
        bbox_file = project.shots_dir / f"{sc.id}.json"
        json_boxes = _load_bbox_json(bbox_file) if bbox_file.exists() else []

        if sc.shot_path and shot_file and shot_file.exists():
            sc.visual_source = "user_shot"
            if json_boxes:
                _replace_callouts(sc, json_boxes)
            else:
                # Accuracy guard: never overlay synthetic callouts on real pixels
                if sc.callouts:
                    summary["suppressed"].append(sc.id)
                for co in sc.callouts:
                    co.suppressed = True
            summary["user_shot"].append(sc.id)
        elif sc.capture is not None:
            sc.visual_source = "playwright_capture"
            if json_boxes:
                _replace_callouts(sc, json_boxes)
            summary["playwright_capture"].append(sc.id)
        else:
            sc.visual_source = "ui_mockup"
            if json_boxes:
                _replace_callouts(sc, json_boxes)
            summary["ui_mockup"].append(sc.id)

    dump_timeline(tl, project.timeline_path)
    if write_checklist:
        _write_checklist(project, tl)
    return summary


def _replace_callouts(scene, boxes: list[dict]) -> None:
    """Merge real bboxes into scene callouts, matching compiled labels."""
    by_label = {c.label.lower(): c for c in scene.callouts}
    used = set()
    for i, box in enumerate(boxes):
        label = box["label"]
        match = by_label.get(label.lower())
        if match is not None:
            match.bbox = tuple(box["bbox"])
            match.suppressed = False
            used.add(match.label.lower())
        elif scene.callouts and i < len(scene.callouts):
            co = scene.callouts[i]
            co.bbox = tuple(box["bbox"])
            co.label = label or co.label
            co.suppressed = False
        else:
            t0, t1 = _auto_times(scene, len(scene.callouts), max(len(boxes), 1))
            scene.callouts.append(Callout(
                bbox=tuple(box["bbox"]), label=label, start_sec=t0, end_sec=t1,
                tone=box.get("tone", "amber")))
    for label_lower, co in by_label.items():
        if label_lower not in used and not any(
                b["label"].lower() == label_lower for b in boxes):
            co.suppressed = True


def _write_checklist(project, tl: Timeline) -> None:
    lines = ["# MOCKUP_CHECKLIST", "",
             f"Scenes still on `ui_mockup` visuals for **{tl.sop_id}** — swap with",
             "real screenshots (`shots/SXX.png`) or `tutorial-vids capture` before",
             "final publish.", ""]
    n = 0
    for sc in tl.scenes:
        if sc.visual_source == "ui_mockup":
            n += 1
            lines.append(f"- [ ] **{sc.id}** · {sc.chapter} · {sc.title}")
            lines.append(f"      capture step: {sc.script_plain[:110] or sc.title}")
    if n == 0:
        lines.append("_All scenes use real pixels. Nothing to swap._ :none:")
        lines[-1] = "_All scenes use real pixels. Nothing to swap._"
    project.checklist_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
