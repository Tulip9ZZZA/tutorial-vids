"""Mode B — Playwright MCP-style live capture (headless Chromium).

Per scene CapturePlan: navigate (optionally with storageState auth), run actions,
mask PII selectors, screenshot (animations disabled), and extract real DOM
boundingBox() coordinates for Spotlight Rings into shots/SXX.json.
"""
from __future__ import annotations

import json
from pathlib import Path

from ..schema import Timeline


def run_capture(project, tl: Timeline) -> list[str]:
    from playwright.sync_api import sync_playwright

    w, h = tl.resolution
    captured: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
        ctx_kwargs: dict = {"viewport": {"width": w, "height": h},
                            "device_scale_factor": 1}
        states = {}
        for sc in tl.scenes:
            plan = sc.capture
            if not plan or not plan.url:
                continue
            if plan.state:
                state_path = project.resolve(plan.state)
                if state_path and state_path.exists() and plan.state not in states:
                    states[plan.state] = str(state_path)
                if plan.state in states:
                    ctx_kwargs["storage_state"] = states[plan.state]
            ctx = browser.new_context(**ctx_kwargs)
            page = ctx.new_page()
            url = plan.url
            if "://" not in url:
                local = project.resolve(url)
                url = local.as_uri() if local and local.exists() else url
            page.goto(url, wait_until="networkidle" if "://" in url else "load",
                      timeout=30000)
            page.wait_for_timeout(int(plan.wait * 1000))
            for act in plan.actions:
                if act.click:
                    page.click(act.click, timeout=10000)
                elif act.fill:
                    sel, _, value = act.fill.partition("=")
                    page.fill(sel.strip(), value.strip(), timeout=10000)
                elif act.press:
                    page.keyboard.press(act.press)
                if act.wait:
                    page.wait_for_timeout(int(act.wait * 1000))
            page.wait_for_timeout(int(plan.wait * 1000))

            spots = []
            for spot in plan.spot:
                selector, _, label = spot.partition(":")
                loc = page.locator(selector).first
                box = loc.bounding_box()
                if box:
                    spots.append({"label": (label or selector).replace("_", " "),
                                  "bbox": [round(box["x"], 1), round(box["y"], 1),
                                           round(box["width"], 1), round(box["height"], 1)],
                                  "tone": "amber"})
            masks = []
            for sel in plan.mask:
                for loc in page.locator(sel).all():
                    try:
                        if loc.is_visible():
                            masks.append(loc)
                    except Exception:
                        continue
            shot = project.shots_dir / f"{sc.id}.png"
            page.screenshot(path=str(shot), animations="disabled", caret="hide",
                            mask=masks if masks else None,
                            mask_color="#33465C" if masks else None)
            if spots:
                (project.shots_dir / f"{sc.id}.json").write_text(
                    json.dumps({"callouts": spots}, indent=2), encoding="utf-8")
            ctx.close()
            captured.append(sc.id)
        browser.close()
    return captured
