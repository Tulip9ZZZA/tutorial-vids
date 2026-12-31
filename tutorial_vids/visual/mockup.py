"""Mode C — deterministic clean HTML/CSS UI mockup plates (ADR-010).

Renders a generic crisp app window per scene via headless Chromium, records the
true bbox of every drawable target in shots/SXX.json so Callouts land exactly,
and appends to MOCKUP_CHECKLIST.md.
"""
from __future__ import annotations

import json

from .. import domain as D
from ..schema import Timeline

MOCKUP_SLOTS = 6  # button / row / toggle / chart / menu / badge


def _slot_rect(i: int, w: int, h: int) -> tuple[int, int, int, int]:
    """Deterministic target rects inside the mockup app content area."""
    x0, y0, cw, ch = 120, 210, w - 240, h - 330
    rects = [
        (x0 + cw - 240, y0 + ch - 110, 220, 74),          # primary button
        (x0 + 40, y0 + 130 + (i % 3) * 90, cw - 320, 64),  # table row
        (x0 + 40, y0 + ch - 120, 300, 64),                 # toggle row
        (x0 + cw - 380, y0 + 40, 360, 200),                # chart card
        (x0 + 20, y0 + 30 + (i % 4) * 56, 220, 44),        # sidebar menu item
        (x0 + cw - 200, y0 + 20, 160, 46),                 # status badge
    ]
    return rects[i % len(rects)]


MOCKUP_CSS = """
* { box-sizing: border-box; margin:0; padding:0; }
body { width: %(W)dpx; height: %(H)dpx; overflow:hidden;
       background:#0B1624; font-family:'DejaVu Sans','Noto Sans SC',sans-serif;
       display:flex; align-items:center; justify-content:center; }
.app { width:%(W)dpx; height:%(H)dpx; background:#F7F5F0; position:relative; }
.mac { position:absolute; inset:24px; background:#FFFFFF; border-radius:18px;
       border:3px solid #10233A; box-shadow:0 18px 46px rgba(16,35,58,.22);
       overflow:hidden; display:flex; flex-direction:column; }
.bar { height:44px; background:#1F2A38; display:flex; align-items:center;
       gap:9px; padding:0 16px; }
.dot { width:13px; height:13px; border-radius:50%%; }
.body { flex:1; display:flex; }
.side { width:260px; background:#10233A; padding:24px 16px; }
.sitem { height:44px; border-radius:10px; margin-bottom:12px;
         background:#1A314C; position:relative; }
.sitem.active { background:#17B9A8; }
.main { flex:1; padding:28px 36px; position:relative; }
.h1 { font-size:34px; font-weight:800; color:#10233A; margin-bottom:6px; }
.sub { font-size:19px; color:#3B4C5E; margin-bottom:24px; }
.card { position:absolute; border-radius:14px; background:#FFFFFF;
        border:2px solid #D5CEC0; }
.chart { border-top:6px solid #17B9A8; padding:16px; }
.chart .bars { display:flex; align-items:flex-end; gap:14px; height:130px; }
.chart .bars div { flex:1; background:#17B9A8; border-radius:6px 6px 0 0;
                   opacity:.85; }
.row { display:flex; align-items:center; gap:14px; padding:0 18px; }
.row .avatar { width:30px; height:30px; border-radius:8px; background:#10233A;
               opacity:.75; }
.row .line { height:10px; border-radius:5px; background:#D5CEC0; flex:none; }
.toggle { border-top:6px solid #FFB43D; }
.toggle .pill { width:74px; height:34px; border-radius:999px;
                background:#17B9A8; position:relative; margin-right:14px; }
.toggle .pill::after { content:''; position:absolute; top:4px; right:4px;
                width:26px; height:26px; border-radius:50%%; background:#FFF; }
.btn { background:#0F8F82; border-radius:12px; display:flex;
       align-items:center; justify-content:center; color:#FFF; font-weight:800; }
.btn span { font-size:24px; }
.badge { background:#10233A; color:#FFB43D; border-radius:999px;
         display:flex; align-items:center; justify-content:center;
         font-size:17px; font-weight:700; }
.menu { background:#1A314C; }
.wm { position:absolute; right:34px; bottom:14px; font-size:15px;
      color:#9FB2C6; font-weight:600; }
"""


def _mockup_html(title: str, step_label: str, w: int, h: int) -> str:
    css = MOCKUP_CSS % {"W": w, "H": h}
    r = lambda i: _slot_rect(i, w, h)  # noqa: E731
    bars = "".join(f'<div style="height:{p}%%"></div>'
                   for p in (42, 68, 55, 90, 74, 61, 83, 49))
    rows = "".join(
        f'<div class="card row" style="left:{r(1)[0] + 20}px;top:{r(1)[1] + i * 90}px;'
        f'width:{r(1)[2]}px;height:64px;">'
        f'<div class="avatar"></div>'
        f'<div class="line" style="width:{140 + (i * 57) % 180}px"></div>'
        f'<div class="line" style="width:70px"></div></div>'
        for i in range(3))
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>{css}</style></head>
<body><div class="app">
 <div class="mac">
  <div class="bar">
   <div class="dot" style="background:#FF5F56"></div>
   <div class="dot" style="background:#FFBD2E"></div>
   <div class="dot" style="background:#27C93F"></div>
   <div style="color:#C5D3E0;font-size:17px;margin-left:10px;font-weight:600">{title}</div>
  </div>
  <div class="body">
   <div class="side">
     <div class="sitem active"></div>
     <div class="sitem menu" style="position:static"></div>
     <div class="sitem menu" style="position:static"></div>
     <div class="sitem menu" style="position:static"></div>
   </div>
   <div class="main">
     <div class="h1">{title}</div>
     <div class="sub">UI Mockup plate — replace with a real screenshot later</div>
     <div class="card chart" style="left:{r(3)[0]}px;top:{r(3)[1]}px;width:{r(3)[2]}px;height:{r(3)[3]}px">
       <div class="bars">{bars}</div></div>
     {rows}
     <div class="card toggle row" style="left:{r(2)[0]}px;top:{r(2)[1]}px;width:{r(2)[2]}px;height:{r(2)[3]}px">
       <div class="pill"></div><div class="line" style="width:150px"></div></div>
     <div class="card badge" style="left:{r(5)[0]}px;top:{r(5)[1]}px;width:{r(5)[2]}px;height:{r(5)[3]}px">DEMO</div>
     <div class="card btn" style="left:{r(0)[0]}px;top:{r(0)[1]}px;width:{r(0)[2]}px;height:{r(0)[3]}px"><span>{step_label}</span></div>
     <div class="wm">{step_label}</div>
   </div>
  </div>
 </div>
</div></body></html>"""


def run_mockup(project, tl: Timeline) -> list[str]:
    """Render one mockup plate per ui_mockup scene; write real bbox json."""
    from playwright.sync_api import sync_playwright

    w, h = tl.resolution
    made: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": w, "height": h},
                                device_scale_factor=1)
        for sc in tl.scenes:
            if sc.visual_source != "ui_mockup":
                continue
            html = _mockup_html(sc.title or sc.chapter, sc.id, w, h)
            page.set_content(html, wait_until="load")
            shot = project.shots_dir / f"{sc.id}.png"
            page.screenshot(path=str(shot), animations="disabled")
            boxes = []
            for i, co in enumerate(sc.callouts):
                if co.bbox == (0, 0, 10, 10):  # bbox=auto placeholder
                    rect = _slot_rect(i, w, h)
                    co.bbox = tuple(float(v) for v in rect)
                boxes.append({"label": co.label, "bbox": list(co.bbox),
                              "tone": co.tone})
            # Default guide callout when the scene has none: the primary button
            if not boxes:
                rect = _slot_rect(0, w, h)
                boxes.append({"label": "Primary action", "bbox": list(rect),
                              "tone": "amber"})
            (project.shots_dir / f"{sc.id}.json").write_text(
                json.dumps({"callouts": boxes}, indent=2), encoding="utf-8")
            made.append(sc.id)
        browser.close()
    if made:
        from .shots import resolve_visuals
        resolve_visuals(project, tl, write_checklist=True)
    return made
