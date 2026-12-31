"""Pre-Render QA Gate (US-006): contact sheet + presenter alignment check +
5 keyframe composite audits + programmatic zero-overlap/bounds/asset audit.

Everything audits the SAME deterministic player that later feeds MP4 plates.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from . import domain as D
from .player import generate_player
from .schema import Timeline


def _audit_marks(tl: Timeline) -> list[float]:
    """5 canonical keyframes + every caption midpoint (per-caption audit)."""
    marks = [0.0, tl.duration * 0.25, tl.duration * 0.5,
             tl.duration * 0.75, max(0.0, tl.duration - 0.05)]
    for sc in tl.scenes:
        for c in sc.captions:
            mid = (c.start_sec + c.end_sec) / 2.0
            if 0.0 <= mid <= tl.duration:
                marks.append(round(mid, 3))
    return sorted({round(m, 3) for m in marks})


def _audit_frames(tl: Timeline, player_path: Path,
                  qa_dir: Path) -> list[dict]:
    from playwright.sync_api import sync_playwright
    W, H = tl.resolution
    keyframe_marks = {round(m, 3) for m in [
        0.0, tl.duration * 0.25, tl.duration * 0.5,
        tl.duration * 0.75, max(0.0, tl.duration - 0.05)]}
    out: list[dict] = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": W, "height": H},
                                device_scale_factor=1)
        page.goto(player_path.as_uri() + "?render=1", wait_until="load")
        page.wait_for_function("window.__ready === true", timeout=30000)
        page.wait_for_timeout(400)
        for t in _audit_marks(tl):
            out.append(page.evaluate(f"window.auditAt({t:.3f})"))
            if round(t, 3) in keyframe_marks:
                page.screenshot(
                    path=str(qa_dir / f"keyframe_{t:05.2f}s.png"),
                    animations="disabled")
        browser.close()
    return out


def _check_zone_overlaps(audit: dict) -> list[str]:
    """Zero bounding-box overlap between HUD zones (top/viewport/presenter/caption)."""
    z = audit["zones"]
    names = [k for k in ("top_bar", "viewport", "presenter", "caption")
             if z.get(k)]
    problems = []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            a, b = z[names[i]], z[names[j]]
            area = D.intersection_area(tuple(a), tuple(b))
            if area > 1.0:
                problems.append(
                    f"t={audit['t']:.2f}: {names[i]} overlaps {names[j]} "
                    f"(area {area:.0f}px^2)")
    return problems


def _check_tags_and_rings(audit: dict) -> list[str]:
    """Visible tags/rings must sit inside the viewport (8px slack)."""
    z = audit["zones"]
    vp = tuple(z["viewport"])
    problems = []
    for kind in ("rings", "tags"):
        for item in audit[kind]:
            if item["opacity"] <= 0.02:
                continue
            r = item.get("rect")
            if not r:
                problems.append(f"t={audit['t']:.2f}: {item['scene']} {kind[:-1]} "
                                f"'{item.get('text', '')}' has no rect")
                continue
            if not D.contains(vp, tuple(r), slack=8.0):
                problems.append(
                    f"t={audit['t']:.2f}: {item['scene']} {kind[:-1]} "
                    f"'{item.get('text', '')}' rect {r} outside viewport")
    return problems


def _check_captions(audit: dict, tl: Timeline) -> list[str]:
    problems = []
    if audit["captionLines"] > D.CAPTION_MAX_LINES:
        problems.append(
            f"t={audit['t']:.2f}: caption has {audit['captionLines']} lines "
            f"(max {D.CAPTION_MAX_LINES}): {audit['captionText'][:60]!r}")
    lh_ratio = audit.get("captionLineHeightRatio")
    if lh_ratio is not None and lh_ratio < 1.35:
        problems.append(
            f"t={audit['t']:.2f}: caption line-height ratio {lh_ratio} < 1.35")
    ls = audit.get("captionLetterSpacing")
    if ls is not None and abs(float(ls)) > 1e-6:
        problems.append(
            f"t={audit['t']:.2f}: caption letter-spacing {ls} != 0")
    cap_pill = audit.get("zones", {}).get("caption")
    cap_rect = audit.get("captionTextRect")
    if cap_pill and cap_rect and not D.contains(tuple(cap_pill), tuple(cap_rect), slack=2.0):
        problems.append(
            f"t={audit['t']:.2f}: caption text {cap_rect} overflows pill {cap_pill}")
    if audit["imgsBroken"] > 0:
        problems.append(f"t={audit['t']:.2f}: {audit['imgsBroken']} broken images")
    return problems


def _contact_sheet(project, tl: Timeline, player_path: Path,
                   qa_dir: Path) -> Path:
    """Grid of one plate per scene, vector labels, zero emoji (ADR-007)."""
    from PIL import Image, ImageDraw
    from playwright.sync_api import sync_playwright
    W, H = tl.resolution
    shots = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": W, "height": H},
                                device_scale_factor=1)
        page.goto(player_path.as_uri() + "?render=1", wait_until="load")
        page.wait_for_function("window.__ready === true", timeout=30000)
        for sc in tl.scenes:
            t = min(sc.start_sec + (sc.end_sec - sc.start_sec) * 0.45,
                    tl.duration - 0.05)
            page.evaluate(f"window.renderAt({t:.3f})")
            fp = qa_dir / f"plate_{sc.id}.png"
            page.screenshot(path=str(fp), animations="disabled")
            shots.append((sc, fp))
        browser.close()

    cols = min(3, len(shots))
    rows = (len(shots) + cols - 1) // cols
    tw, th = 640, int(640 * H / W)
    pad, label_h = 18, 44
    sheet = Image.new("RGB", (cols * tw + pad * (cols + 1),
                              rows * (th + label_h) + pad * (rows + 1) + 60),
                      "#0B1624")
    draw = ImageDraw.Draw(sheet)
    title = f"{tl.sop_id} - PLATE CONTACT SHEET - {len(shots)} scenes - " \
            f"{tl.aspect_ratio} {tl.fps}fps"
    draw.rectangle([pad, pad, pad + 16, pad + 16], fill="#17B9A8")
    draw.text((pad + 26, pad - 2), title, fill="#FFB43D")
    for i, (sc, fp) in enumerate(shots):
        r, col = divmod(i, cols)
        x = pad + col * (tw + pad)
        y = 60 + r * (th + label_h + pad)
        img = Image.open(fp).resize((tw, th))
        sheet.paste(img, (x, y))
        # vector label chip (no emoji)
        draw.rectangle([x, y + th, x + 132, y + th + label_h - 6], fill="#10233A")
        draw.rectangle([x, y + th, x + 132, y + th + label_h - 6],
                       outline="#17B9A8", width=2)
        draw.text((x + 10, y + th + 8), f"{sc.id} {sc.chapter}",
                  fill="#FFFFFF")
        draw.text((x + 10, y + th + 26), (sc.title or "")[:34],
                  fill="#9FB2C6")
    out = qa_dir / "contact_sheet.png"
    sheet.save(out)
    return out


def _presenter_strip(project, tl: Timeline, qa_dir: Path) -> dict:
    """Atlas mode: alignment strip of the used poses + crown-spread check."""
    from PIL import Image, ImageDraw
    from .visual.presenter import atlas_alignment_report, resolve_presenter_dir
    poses = []
    seen = set()
    for sc in tl.scenes:
        if sc.presenter_pose not in seen:
            seen.add(sc.presenter_pose)
            poses.append(sc.presenter_pose)
    rep = atlas_alignment_report(project, poses)
    sprites = []
    for pose in poses:
        f = resolve_presenter_dir(project, "atlas") / f"pose_{pose}.png"
        if f.exists():
            sprites.append((pose, Image.open(f).convert("RGBA")))
    if sprites:
        pad = 14
        canvas = Image.new("RGB", (len(sprites) * (268 + pad) + pad,
                                   476 + 70), "#0B1624")
        draw = ImageDraw.Draw(canvas)
        draw.text((pad, 10),
                  f"No-Tasweer presenter alignment - crown spread "
                  f"{rep['crown_spread_px']}px (tol {rep['tolerance_px']}px)",
                  fill="#FFB43D")
        for i, (pose, im) in enumerate(sprites):
            x = pad + i * (268 + pad)
            canvas.paste(im, (x, 46), im)
            draw.text((x, 476 + 52), pose, fill="#9FB2C6")
        # crown line (teal) at min observed crown y
        ys = [r["crown_y"] for r in rep["rows"]]
        if ys:
            y0 = 46 + min(ys)
            draw.line([(pad, y0), (canvas.width - pad, y0)],
                      fill="#17B9A8", width=2)
        out = qa_dir / "presenter_check.png"
        canvas.save(out)
    return {"ok": rep["aligned"] and not rep["missing"],
            "crown_spread_px": rep["crown_spread_px"],
            "tolerance_px": rep["tolerance_px"],
            "missing": rep["missing"],
            "path": str(qa_dir / "presenter_check.png")}


def _presenter_check(project, tl: Timeline, player_path: Path,
                     qa_dir: Path, presenter: str) -> dict:
    """photo/mascot: crop presenter zone from a keyframe, verify real content.
    atlas: crown-aligned No-Tasweer sprite strip (delta <= 2px)."""
    from PIL import Image, ImageDraw
    import numpy as np
    layout = D.layout_for(tl.aspect_ratio, presenter == "none")
    if presenter == "atlas":
        return _presenter_strip(project, tl, qa_dir)
    pres = layout["presenter"]
    kf = sorted(qa_dir.glob("keyframe_*.png"))
    if not kf:
        return {"ok": False, "reason": "no keyframes"}
    src_kf = Image.open(kf[len(kf) // 2])
    crop = src_kf.crop((pres[0], pres[1], pres[0] + pres[2], pres[1] + pres[3]))
    out = qa_dir / "presenter_check.png"
    canvas = Image.new("RGB", (pres[2] * 2 + 30, pres[3] + 60), "#0B1624")
    canvas.paste(crop, (10, 40))
    draw = ImageDraw.Draw(canvas)
    draw.text((10, 10), "presenter alignment check (crop)", fill="#FFB43D")
    canvas.save(out)
    arr = np.asarray(crop.convert("L"), dtype=np.float32)
    std = float(arr.std())
    return {"ok": std > 8.0, "std": round(std, 2), "path": str(out)}


def run_qa(project, tl: Timeline, presenter: str | None = None,
           qa_dir: Path | None = None) -> dict:
    """Full gate. Writes qa_report.json; returns it. Raises SystemExit on fail
    only from the CLI layer."""
    pres_mode = presenter or tl.presenter
    qa_dir = Path(qa_dir) if qa_dir else project.qa_dir
    if not qa_dir.is_absolute():
        qa_dir = (Path.cwd() / qa_dir).resolve()
    report: dict = {
        "sop_id": tl.sop_id, "aspect_ratio": tl.aspect_ratio,
        "resolution": list(tl.resolution), "fps": tl.fps,
        "duration": tl.duration, "scenes": len(tl.scenes),
        "presenter": pres_mode,
        "generated": datetime.now(timezone.utc).isoformat(),
        "checks": [], "passed": False,
    }

    qa_dir.mkdir(parents=True, exist_ok=True)
    # purge stale audit artifacts (keyframes/plates carry no run stamp)
    for old in qa_dir.glob("keyframe_*.png"):
        old.unlink()
    for old in qa_dir.glob("plate_*.png"):
        old.unlink()

    # 0) asset existence audit
    missing = []
    for sc in tl.scenes:
        if sc.shot_path:
            f = project.resolve(sc.shot_path)
            if not (f and f.exists()):
                missing.append(f"{sc.id} shot {sc.shot_path}")
        if tl.audio_master and not project.resolve(tl.audio_master).exists():
            missing.append(f"audio master {tl.audio_master}")
        if sc.audio_path and not project.resolve(sc.audio_path).exists():
            missing.append(f"{sc.id} audio {sc.audio_path}")
    report["assets_missing"] = missing
    report["checks"].append({"name": "assets_exist", "ok": not missing,
                             "detail": missing})

    # 1) deterministic player audits
    player_path = generate_player(project, tl, project.build_dir / "player_dev.html",
                                  mode="dev", presenter=pres_mode)
    try:
        audits = _audit_frames(tl, player_path, qa_dir)
    except Exception as exc:
        report["checks"].append({"name": "player_audit", "ok": False,
                                 "detail": f"playwright failed: {exc}"})
        (qa_dir / "qa_report.json").write_text(
            json.dumps(report, indent=2), encoding="utf-8")
        return report

    problems = []
    for a in audits:
        problems += _check_zone_overlaps(a)
        problems += _check_tags_and_rings(a)
        problems += _check_captions(a, tl)
    report["audits"] = [
        {"t": a["t"], "captionLines": a["captionLines"],
         "captionText": a["captionText"][:80], "imgsBroken": a["imgsBroken"],
         "fontStatus": a["fontStatus"], "zones": a["zones"]} for a in audits]
    report["checks"].append({"name": "layout_audit", "ok": not problems,
                             "detail": problems[:20]})

    # 2) contact sheet
    sheet = _contact_sheet(project, tl, player_path, qa_dir)
    report["contact_sheet"] = str(sheet.relative_to(project.root))
    report["checks"].append({"name": "contact_sheet", "ok": sheet.exists(),
                             "detail": str(sheet)})

    # 3) presenter alignment
    if pres_mode != "none":
        pc = _presenter_check(project, tl, player_path, qa_dir, pres_mode)
        report["presenter_check"] = pc
        report["checks"].append({"name": "presenter_alignment",
                                 "ok": pc.get("ok", False), "detail": pc})

    report["passed"] = all(c["ok"] for c in report["checks"])
    (qa_dir / "qa_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report
