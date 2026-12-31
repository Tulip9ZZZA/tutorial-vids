"""Deterministic HTML Player generator (ADR-005, US-005).

One generator, two pack modes:
  * dev  — asset src paths relative to project (used by QA gate + MP4 plates)
  * pack — all assets base64-inlined into one self-contained player.html

Render contract: window.DEMO + window.renderAt(t) pure function of t,
zero Math.random / Date.now / CSS transitions; ?render=1 hides the HUD;
window.auditAt(t) feeds the QA gate.
"""
from __future__ import annotations

import base64
import json
import mimetypes
import subprocess
from pathlib import Path

from . import domain as D
from .schema import Timeline


# ------------------------------------------------------------------ geometry

def contain_fit(box: tuple[float, float, float, float], iw: int, ih: int
                ) -> tuple[float, float, float, float]:
    """object-fit: contain mapping of an image into a box -> display rect."""
    bx, by, bw, bh = box
    if iw <= 0 or ih <= 0:
        return box
    scale = min(bw / iw, bh / ih)
    w, h = iw * scale, ih * scale
    return (bx + (bw - w) / 2.0, by + (bh - h) / 2.0, w, h)


def _display_rects(project, tl: Timeline) -> dict:
    """Precompute Display Space geometry for every scene (ADR: Shot Space)."""
    from PIL import Image
    layout = D.layout_for(tl.aspect_ratio, tl.no_presenter)
    view = layout["viewport"]
    out = {}
    for sc in tl.scenes:
        disp = None
        if sc.shot_path:
            shot_file = project.resolve(sc.shot_path)
            if shot_file and shot_file.exists():
                try:
                    with Image.open(shot_file) as im:
                        iw, ih = im.size
                    disp = contain_fit(view, iw, ih)
                except Exception:
                    disp = None
        out[sc.id] = disp or tuple(float(v) for v in view)
    return out


def scene_view_data(project, tl: Timeline) -> dict:
    """Data passed to the player JS: display rects + ring/tag rects per scene."""
    from PIL import Image
    disp_rects = _display_rects(project, tl)
    layout = D.layout_for(tl.aspect_ratio, tl.no_presenter)
    view = layout["viewport"]
    vx, vy = view[0], view[1]
    scenes = []
    for sc in tl.scenes:
        dx, dy, dw, dh = disp_rects[sc.id]
        # Shot Space -> Display Space scale: use shot native width if known
        scale = 1.0
        if sc.shot_path:
            f = project.resolve(sc.shot_path)
            if f and f.exists():
                try:
                    with Image.open(f) as im:
                        iw, _ = im.size
                    scale = dw / float(iw)
                except Exception:
                    scale = 1.0
        ox = dx - (view[2] - dw) / 2.0  # image top-left in view space
        oy = dy - (view[3] - dh) / 2.0

        rings, tags = [], []
        for co in sc.callouts:
            if co.suppressed:
                continue
            bx, by, bw2, bh2 = co.bbox
            rx = ox + bx * scale
            ry = oy + by * scale
            rw = bw2 * scale
            rh = bh2 * scale
            rings.append({"x": round(rx, 1), "y": round(ry, 1),
                          "w": round(rw, 1), "h": round(rh, 1),
                          "t0": co.start_sec, "t1": co.end_sec, "tone": co.tone})
            tag_w = min(max(9.0 * len(co.label) + 44, 120), view[2] - 40)
            tag_x = min(max(rx + rw / 2 - tag_w / 2, view[0] - vx + 12),
                        view[2] - tag_w - 12)
            tag_y = ry + rh + 10
            if tag_y + 52 > view[3]:  # flip above when it would overflow
                tag_y = max(ry - 62, 8)
            tags.append({"x": round(tag_x, 1), "y": round(tag_y, 1),
                         "text": co.label, "tone": co.tone,
                         "t0": co.start_sec, "t1": co.end_sec})

        captions = [{"t0": c.start_sec, "t1": c.end_sec,
                     "html": caption_html(c.text, c.highlight_words)}
                    for c in sc.captions]
        scenes.append({
            "id": sc.id, "chapter": sc.chapter,
            "title": sc.title or sc.chapter,
            "start": sc.start_sec, "end": sc.end_sec,
            "pose": sc.presenter_pose, "shot": sc.shot_path,
            "rings": rings, "tags": tags, "captions": captions,
            "visemes": [[v.t0, v.t1, v.viseme] for v in sc.viseme_track],
        })
    chapters: list[str] = []
    for s in scenes:
        if s["chapter"] not in chapters:
            chapters.append(s["chapter"])
    return {"scenes": scenes, "chapters": chapters}


def caption_html(text: str, highlights: list[str]) -> str:
    """Escape + wrap Highlight Words in .hl spans (deterministic, no JS regex)."""
    import html as _html
    safe = _html.escape(text)
    spans = []
    for h in sorted({h for h in highlights if h}, key=len, reverse=True):
        esc = _html.escape(h)
        if esc in safe and esc not in spans:
            spans.append(esc)
    for esc in spans:
        safe = safe.replace(esc, f'<span class="hl">{esc}</span>')
    return safe


# ------------------------------------------------------------------ assets

def _data_uri(path: Path) -> str:
    mime = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode()


def _webp_uri(src: Path, quality: int = 82) -> str:
    from PIL import Image
    import io
    with Image.open(src) as im:
        buf = io.BytesIO()
        im.convert("RGB" if im.mode not in ("RGBA",) else "RGBA").save(
            buf, "WEBP", quality=quality, method=5)
    return "data:image/webp;base64," + base64.b64encode(buf.getvalue()).decode()


def _audio_uri(wav_path: Path) -> str:
    """WAV master -> AAC 128k m4a data URI (ADR-008)."""
    out_m4a = wav_path.with_suffix(".pack.m4a")
    subprocess.run(["ffmpeg", "-y", "-i", str(wav_path), "-c:a", "aac",
                    "-b:a", "128k", str(out_m4a)],
                   capture_output=True, check=True)
    uri = _data_uri(out_m4a)
    out_m4a.unlink(missing_ok=True)
    return uri


def pose_images(project, presenter: str = "photo") -> dict[str, str]:
    """presenter/pose_<name>.png -> data URI (or {} when absent).

    `presenter="atlas"` reads the No-Tasweer sprites from presenter/atlas/.
    """
    from .visual.presenter import resolve_presenter_dir
    base = resolve_presenter_dir(project, presenter)
    out = {}
    for pose in D.PRESENTER_POSES:
        for ext in (".png", ".jpg", ".jpeg", ".webp"):
            f = base / f"pose_{pose}{ext}"
            if f.exists():
                out[pose] = _webp_uri(f, quality=85)
                break
    return out


# ------------------------------------------------------------------ template

CSS_TMPL = """
* { box-sizing: border-box; margin:0; padding:0; transition:none !important;
    animation:none !important; }
html, body { width:100%%; height:100%%; overflow:hidden; background:%(bg)s;
  font-family:'DejaVu Sans','Noto Sans Thai','Loma','Noto Sans SC',sans-serif; letter-spacing:0; }
#stage-wrap { position:relative; width:%(W)dpx; height:%(H)dpx; background:%(stage)s;
  overflow:hidden; transform-origin:center center;
  box-shadow:0 24px 80px rgba(0,0,0,.55); }
.bg-grid { position:absolute; inset:0; pointer-events:none;
  background-image:linear-gradient(rgba(16,35,58,.045) 1px, transparent 1px),
    linear-gradient(90deg, rgba(16,35,58,.045) 1px, transparent 1px);
  background-size:48px 48px; }
#top-bar { position:absolute; left:0; top:0; width:%(W)dpx; height:%(TBH)dpx;
  background:%(navy)s; border-bottom:4px solid %(teal)s; display:flex;
  align-items:center; justify-content:space-between; padding:0 %(W2)dpx; z-index:30; }
.brand-left { display:flex; align-items:center; gap:14px; min-width:0; }
.brand-dot { width:15px; height:15px; border-radius:50%%; background:%(teal)s;
  box-shadow:0 0 14px rgba(23,185,168,.7); flex:none; }
.brand-title { color:#FFF; font-size:%(BTSZ)dpx; font-weight:700; line-height:1.25;
  white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.step-pills { display:flex; gap:10px; align-items:center; }
.step-pill { padding:6px 16px; border-radius:999px; font-size:%(PSZ)dpx;
  font-weight:700; color:%(muted)s; background:%(navy_soft)s;
  border:2px solid transparent; white-space:nowrap; }
.step-pill.active { background:%(teal)s; color:%(navy)s; border-color:#FFF; }
.step-pill.done { background:%(navy_deep)s; color:#7EE5D8;
  border-color:%(teal)s; }
.prog-track { position:absolute; bottom:-4px; left:0; right:0; height:4px;
  background:rgba(255,255,255,.12); }
#prog-fill { height:100%%; width:0%%; background:%(amber)s; }
#viewport { position:absolute; left:%(VX)dpx; top:%(VY)dpx;
  width:%(VW)dpx; height:%(VH)dpx; }
.mac-win { position:absolute; inset:0; background:#141B24; border-radius:18px;
  border:3px solid %(navy)s; box-shadow:0 18px 46px rgba(16,35,58,.22);
  overflow:hidden; display:flex; flex-direction:column; }
.mac-bar { height:36px; background:#1F2A38; display:flex; align-items:center;
  gap:9px; padding:0 16px; flex:none; }
.mac-dot { width:12px; height:12px; border-radius:50%%; flex:none; }
.mac-label { margin-left:10px; color:#C5D3E0; font-size:16px; font-weight:600;
  white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.mac-body { flex:1; position:relative; overflow:hidden; background:#0F141B; }
.scene-group { position:absolute; inset:0; opacity:0; }
.scene-shot { position:absolute; inset:0; width:100%%; height:100%%;
  object-fit:contain; transform-origin:center center; }
.scene-fallback { position:absolute; inset:0; display:flex; align-items:center;
  justify-content:center; color:%(muted)s; font-size:26px; font-weight:600; }
.spotlight-ring { position:absolute; border:5px solid %(amber)s;
  border-radius:14px; box-shadow:0 0 0 6px rgba(255,180,61,.25),
  0 0 28px rgba(255,180,61,.55); pointer-events:none; z-index:12; opacity:0; }
.spotlight-ring.teal { border-color:%(teal)s;
  box-shadow:0 0 0 6px rgba(23,185,168,.25), 0 0 28px rgba(23,185,168,.55); }
.callout-tag { position:absolute; background:%(amber)s; color:%(navy)s;
  font-size:24px; font-weight:800; padding:10px 22px; border-radius:12px;
  border:3px solid %(navy)s; box-shadow:0 10px 26px rgba(0,0,0,.32);
  z-index:15; white-space:nowrap; opacity:0; }
.callout-tag.teal { background:%(teal)s; color:%(navy)s; }
#presenter-card { position:absolute; left:%(PX)dpx; top:%(PY)dpx;
  width:%(PW)dpx; height:%(PH)dpx; border-radius:16px; overflow:hidden;
  border:3px solid %(navy)s; box-shadow:0 14px 34px rgba(16,35,58,.28);
  background:%(navy)s; z-index:35; }
.pose-img { position:absolute; inset:0; width:100%%; height:100%%;
  object-fit:cover; opacity:0; }
#mascot-svg { position:absolute; inset:0; width:100%%; height:100%%; }
#caption-zone { position:absolute; left:%(CX)dpx; top:%(CY)dpx;
  width:%(CW)dpx; height:%(CH)dpx; display:flex; align-items:center;
  justify-content:center; z-index:40; pointer-events:none; }
#caption-pill { background:rgba(16,35,58,.94); color:#FFF; border-radius:16px;
  border:2px solid %(teal)s; box-shadow:0 10px 30px rgba(16,35,58,.35);
  width:100%%; max-height:100%%; display:flex; align-items:center;
  justify-content:center; padding:10px 38px; }
#caption-text { font-size:%(CSZ)dpx; font-weight:700; line-height:%(CLH)s;
  letter-spacing:0; text-align:center; max-width:100%%;
  overflow-wrap:break-word; word-break:normal; }
#caption-text .hl { color:%(amber)s; }
#hud { position:fixed; bottom:14px; left:50%%; transform:translateX(-50%%);
  background:rgba(16,35,58,.92); color:#FFF; padding:8px 18px;
  border-radius:999px; display:flex; align-items:center; gap:14px;
  z-index:999; font-size:14px; border:1px solid %(teal)s; }
#hud button { background:%(amber)s; color:%(navy)s; border:none;
  font-weight:700; padding:5px 14px; border-radius:999px; cursor:pointer; }
#hud input[type=range] { width:280px; accent-color:%(teal)s; }
#hud .kbd { color:%(muted)s; font-size:12px; }
"""

JS_TMPL = r"""
window.DEMO = { width: %(W)d, height: %(H)d, fps: %(FPS)d, duration: %(DUR).3f };
window.TIMELINE = %(TIMELINE)s;
window.POSE_URIS = %(POSES)s;
window.PRESENTER_MODE = %(PRESENTER)s;

(function(){
  const TL = window.TIMELINE, DUR = window.DEMO.duration;
  const clamp = (v,a,b)=>Math.max(a,Math.min(b,v));
  const easeOut = x => 1 - Math.pow(1 - clamp(x,0,1), 3);
  const S = TL.scenes, CH = TL.chapters;
  const $ = id => document.getElementById(id);
  const NOBARS = new URLSearchParams(window.location.search).get('nobars') === '1';
  const capEl = $('caption-text'), progEl = $('prog-fill'),
        titleEl = $('scene-title'), pillWrap = $('step-pills');
  const groups = S.map(s => $('sg-' + s.id));
  const shotImgs = S.map(s => $('shot-' + s.id));
  // pills
  const pillEls = CH.map((c,i)=>{
    const el = document.createElement('div');
    el.className='step-pill'; el.textContent = (i+1)+'. '+c;
    pillWrap.appendChild(el); return el; });
  // presenter photo layers
  const poseKeys = Object.keys(window.POSE_URIS || {});
  const poseEls = {};
  if (window.PRESENTER_MODE === 'photo') {
    const card = $('presenter-card');
    poseKeys.forEach(p=>{
      const im = document.createElement('img');
      im.className='pose-img'; im.src = window.POSE_URIS[p];
      im.id = 'pose-'+p; card.appendChild(im); poseEls[p]=im; });
  }
  function sceneIndexAt(t){
    for (let i=0;i<S.length;i++){
      if (t >= S[i].start && (t < S[i].end || i===S.length-1)) return i;
    }
    return 0;
  }
  function visemeAt(t){
    const sc = S[sceneIndexAt(t)];
    let cur='sil';
    for (const v of sc.visemes){ if (t>=v[0] && t<v[1]) { cur=v[2]; break; } }
    return cur;
  }
  function blinkClosed(t){
    const ph = t %% 3.2; return ph >= 3.06 && ph <= 3.20;
  }
  const MOUTH = { sil:[16,4], ai:[34,26], e:[40,16], o:[24,26], mbp:[36,4], fv:[30,9] };
  function renderMascot(t){
    const svg = $('mascot-svg'); if (!svg) return;
    const v = visemeAt(t), mw = MOUTH[v][0], mh = MOUTH[v][1];
    svg.querySelector('#mmouth').setAttribute('rx', String(mw/2));
    svg.querySelector('#mmouth').setAttribute('ry', String(mh/2));
    svg.querySelector('#mmouth').setAttribute('cy', String(190 + mh/2));
    const closed = blinkClosed(t);
    ['mleye','mreye'].forEach(id=>{
      const e = svg.querySelector('#'+id);
      e.setAttribute('ry', closed ? '3' : '14');
      e.setAttribute('cy', closed ? '120' : '112');
    });
  }
  window.renderAt = function(t){
    t = clamp(t, 0, DUR);
    if (!NOBARS) progEl.style.width = ((t/DUR)*100).toFixed(2)+'%%';
    const si = sceneIndexAt(t), sc = S[si];
    // pills: done / active / upcoming
    const ci = CH.indexOf(sc.chapter);
    pillEls.forEach((el,i)=>{
      el.className = 'step-pill' + (i<ci?' done':(i===ci?' active':'')); });
    titleEl.textContent = sc.id + ' · ' + sc.title;
    // scene groups + shots + ring/tag state
    for (let i=0;i<S.length;i++){
      const g = groups[i];
      if (i===si){
        const localT = t - S[i].start;
        g.style.opacity = String(easeOut(localT / %(SCENE_FADE).3f));
        const zoom = 1 + 0.05 * clamp(localT / Math.max(S[i].end - S[i].start, 0.1), 0, 1);
        const im = shotImgs[i];
        if (im) im.style.transform = 'scale('+zoom.toFixed(4)+')';
        const setCT = (el, r)=>{ el.style.opacity =
          (t>=r.t0 && t<r.t1) ? String(easeOut((t-r.t0)/%(TAG_FADE).3f)) : '0'; };
        S[i]._rings = S[i]._rings || Array.from(g.querySelectorAll('.spotlight-ring'));
        S[i]._tags = S[i]._tags || Array.from(g.querySelectorAll('.callout-tag'));
        S[i].rings.forEach((r,k)=>setCT(S[i]._rings[k], r));
        S[i].tags.forEach((r,k)=>setCT(S[i]._tags[k], r));
      } else {
        g.style.opacity = '0';
      }
    }
    // captions: last caption whose t0 <= t (breath tails keep previous line)
    let cap = '';
    for (const c of sc.captions){ if (t >= c.t0) cap = c.html; }
    if (capEl._html !== cap){ capEl.innerHTML = cap; capEl._html = cap; }
    // presenter
    if (window.PRESENTER_MODE === 'photo'){
      const cur = sc.pose, prev = si>0 ? S[si-1].pose : null;
      const f = clamp((t - sc.start)/0.333, 0, 1);
      const apply = (p, op)=>{ if (poseEls[p]) poseEls[p].style.opacity = String(op); };
      poseKeys.forEach(p=>{
        if (p===cur) apply(p, si===0 ? 1 : Math.max(f, prev===p?1-f:0));
        else if (p===prev && prev!==cur) apply(p, 1-f);
        else apply(p, 0);
      });
      if (cur && !poseEls[cur] && prev && poseEls[prev]) {} // pose without photo: keep prev
    } else if (window.PRESENTER_MODE === 'mascot'){
      renderMascot(t);
    }
  };
  window.auditAt = function(t){
    window.renderAt(t);
    const rect = el => { if (!el) return null; const r = el.getBoundingClientRect();
      return [Math.round(r.x*10)/10, Math.round(r.y*10)/10,
              Math.round(r.width*10)/10, Math.round(r.height*10)/10]; };
    const cap = $('caption-text');
    const cs = getComputedStyle(cap);
    const lh = parseFloat(cs.lineHeight);
    return {
      t: t,
      zones: { top_bar: rect($('top-bar')), viewport: rect($('viewport')),
               presenter: rect($('presenter-card')), caption: rect($('caption-pill')) },
      rings: S.flatMap((s,i)=> s.rings.map((r,k)=>({scene:s.id, ...r,
        rect: rect(groups[i].querySelectorAll('.spotlight-ring')[k]),
        opacity: parseFloat(groups[i].querySelectorAll('.spotlight-ring')[k].style.opacity||'0')}))),
      tags: S.flatMap((s,i)=> s.tags.map((r,k)=>({scene:s.id, ...r,
        rect: rect(groups[i].querySelectorAll('.callout-tag')[k]),
        opacity: parseFloat(groups[i].querySelectorAll('.callout-tag')[k].style.opacity||'0')}))),
      captionLines: Math.round(cap.clientHeight / lh),
      captionText: cap.textContent,
      captionHeight: cap.clientHeight,
      captionLineHeightRatio: Math.round((lh / parseFloat(cs.fontSize)) * 1000) / 1000,
      captionLetterSpacing: cs.letterSpacing === 'normal' ? 0 : parseFloat(cs.letterSpacing || '0'),
      captionTextRect: rect(cap),
      imgsBroken: Array.from(document.images).filter(im =>
        im.src && im.complete && im.naturalWidth === 0).length,
      fontStatus: document.fonts ? document.fonts.status : 'n/a'
    };
  };
  // ---------------- interactive preview (hidden under ?render=1) -------------
  const params = new URLSearchParams(window.location.search);
  if (params.get('render') === '1'){ const h = $('hud'); if (h) h.style.display='none'; }
  else {
    const audio = $('voice'), scrub = $('scrub'), lbl = $('time-lbl'),
          btn = $('play-btn');
    let playing = false, raf = 0;
    const fmt = t => { const m=Math.floor(t/60), s=t-m*60;
      return String(m).padStart(2,'0')+':'+s.toFixed(1).padStart(4,'0'); };
    function setT(t){ window.renderAt(t); scrub.value = t;
      lbl.textContent = fmt(t)+' / '+fmt(DUR); }
    function loop(){ if (!playing) return;
      setT(audio.currentTime);
      if (audio.currentTime >= DUR - 0.02){ toggle(); return; }
      raf = requestAnimationFrame(loop); }
    function toggle(){ playing = !playing;
      btn.textContent = playing ? 'Pause' : 'Play';
      if (playing){ if (audio.currentTime >= DUR - 0.05) audio.currentTime = 0;
        audio.play(); raf = requestAnimationFrame(loop); }
      else { audio.pause(); cancelAnimationFrame(raf); } }
    btn.onclick = toggle;
    audio.addEventListener('ended', ()=>{ playing=false;
      btn.textContent='Play'; });
    scrub.oninput = e => { const t = parseFloat(e.target.value);
      audio.currentTime = t; setT(t); };
    document.addEventListener('keydown', e=>{
      if (e.code==='Space'){ e.preventDefault(); toggle(); }
      else if (e.code==='ArrowRight'){ audio.currentTime =
        Math.min(DUR, audio.currentTime + 5); setT(audio.currentTime); }
      else if (e.code==='ArrowLeft'){ audio.currentTime =
        Math.max(0, audio.currentTime - 5); setT(audio.currentTime); }
      else if (e.code==='Home'){ audio.currentTime = 0; setT(0); }
      else if (e.code==='End'){ audio.currentTime = DUR; setT(DUR); }
    });
    window.renderAt(0); scrub.max = DUR; setT(0);
  }
  window.__ready = true;
})();
"""

MASCOT_SVG = """
<svg id="mascot-svg" viewBox="0 0 240 420" xmlns="http://www.w3.org/2000/svg">
  <defs><clipPath id="mclip"><rect x="0" y="0" width="240" height="420"/></clipPath></defs>
  <rect x="0" y="0" width="240" height="420" fill="#10233A"/>
  <circle cx="120" cy="470" r="230" fill="#17B9A8"/>
  <circle cx="120" cy="470" r="180" fill="#0F8F82"/>
  <circle cx="120" cy="112" r="86" fill="#F7E7D3"/>
  <path d="M 34 112 Q 40 22 120 22 Q 200 22 206 112 Q 206 60 190 52 Q 150 30 120 34 Q 60 30 44 66 Q 36 78 34 112 Z" fill="#10233A"/>
  <ellipse id="mleye" cx="92" cy="112" rx="13" ry="14" fill="#10233A"/>
  <ellipse id="mreye" cx="148" cy="112" rx="13" ry="14" fill="#10233A"/>
  <ellipse id="mmouth" cx="120" cy="190" rx="17" ry="11" fill="#8C3A2B"/>
  <ellipse cx="120" cy="345" rx="120" ry="160" fill="#F7F5F0"/>
</svg>
"""

HTML_TMPL = """<!DOCTYPE html>
<html lang="%(LANG)s">
<head>
<meta charset="UTF-8">
<title>%(SOP_ID)s · %(TITLE)s</title>
<style>%(CSS)s</style>
</head>
<body>
<div id="stage-wrap">
  <div class="bg-grid"></div>
  <div id="top-bar">
    <div class="brand-left">
      <div class="brand-dot"></div>
      <div class="brand-title">%(SOP_ID)s · %(TITLE)s</div>
    </div>
    <div class="step-pills" id="step-pills"></div>
    <div class="prog-track"><div id="prog-fill"></div></div>
  </div>
  <div id="viewport">
    <div class="mac-win">
      <div class="mac-bar">
        <div class="mac-dot r" style="background:#FF5F56"></div>
        <div class="mac-dot" style="background:#FFBD2E"></div>
        <div class="mac-dot" style="background:#27C93F"></div>
        <div class="mac-label" id="scene-title"></div>
      </div>
      <div class="mac-body">
%(SCENE_GROUPS)s
      </div>
    </div>
  </div>
%(PRESENTER)s
  <div id="caption-zone"><div id="caption-pill"><div id="caption-text"></div></div></div>
</div>
%(AUDIO)s
<div id="hud">
  <button id="play-btn">Play</button>
  <input id="scrub" type="range" min="0" max="1" step="0.04" value="0">
  <span id="time-lbl">00:00.0</span>
  <span class="kbd">space · ← → · home end</span>
</div>
<script>%(JS)s</script>
</body>
</html>
"""


def _scene_groups_html(project, tl: Timeline, mode: str) -> str:
    """Per-scene: shot img + rings + tags, stacked inside mac-body."""
    from PIL import Image
    disp = _display_rects(project, tl)
    layout = D.layout_for(tl.aspect_ratio, tl.no_presenter)
    view = layout["viewport"]
    vx, vy = view[0], view[1]
    blocks = []
    for sc in tl.scenes:
        dx, dy, dw, dh = disp[sc.id]
        img_src = ""
        if sc.shot_path:
            f = project.resolve(sc.shot_path)
            if f and f.exists():
                img_src = ("../" + f.relative_to(project.root).as_posix()
                           if mode == "dev" else _webp_uri(f))
        inner = (f'<img class="scene-shot" id="shot-{sc.id}" src="{img_src}" alt="">'
                 if img_src else
                 f'<div class="scene-fallback">missing visual — {sc.id}</div>')
        # rings/tags positioned relative to mac-body origin (vx, vy)
        rings = ""
        tags = ""
        scale = 1.0
        ox = dx - vx
        oy = dy - vy
        if sc.shot_path:
            f = project.resolve(sc.shot_path)
            if f and f.exists():
                try:
                    with Image.open(f) as im:
                        scale = dw / float(im.size[0])
                except Exception:
                    scale = 1.0
        for co in sc.callouts:
            if co.suppressed:
                continue
            bx, by, bw, bh = co.bbox
            rx, ry = ox + bx * scale, oy + by * scale
            rings += (f'<div class="spotlight-ring {"teal" if co.tone=="teal" else ""}" '
                      f'style="left:{rx:.1f}px;top:{ry:.1f}px;'
                      f'width:{bw*scale:.1f}px;height:{bh*scale:.1f}px"></div>')
            tag_w = min(max(9.0 * len(co.label) + 44, 120), view[2] - 40)
            tag_x = min(max(rx + bw * scale / 2 - tag_w / 2, 12),
                        view[2] - tag_w - 12)
            tag_y = ry + bh * scale + 10
            if tag_y + 52 > view[3]:
                tag_y = max(ry - 62, 8)
            tags += (f'<div class="callout-tag {"teal" if co.tone=="teal" else ""}" '
                     f'style="left:{tag_x:.1f}px;top:{tag_y:.1f}px">{co.label}</div>')
        blocks.append(
            f'<div class="scene-group" id="sg-{sc.id}">{inner}{rings}{tags}</div>')
    return "\n".join(blocks)


def generate_player(project, tl: Timeline, out_path: Path,
                    mode: str = "dev", audio_uri: str | None = None,
                    presenter: str | None = None) -> Path:
    """Write player HTML. mode='dev' uses relative paths; mode='pack' inlines.

    presenter: effective Presenter mode (photo|mascot|atlas|none); defaults to
    tl.presenter. `atlas` renders like `photo` using the No-Tasweer sprites in
    presenter/atlas/; `none` hides the card and centers the layout zones.
    """
    pres_mode = presenter or tl.presenter
    no_presenter = pres_mode == "none"
    W, H = tl.resolution
    layout = D.layout_for(tl.aspect_ratio, no_presenter)
    tb, view, cap = layout["top_bar"], layout["viewport"], layout["caption"]
    pres = layout.get("presenter", (0, 0, 0, 0))
    c = D.COLORS
    vertical = tl.aspect_ratio == "9:16"
    css_kwargs = dict(
        W=W, H=H, TBH=tb[3], W2=max(24, W // 64), BTSZ=22 if not vertical else 20,
        PSZ=17 if not vertical else 15,
        VX=view[0], VY=view[1], VW=view[2], VH=view[3],
        PX=pres[0], PY=pres[1], PW=pres[2], PH=pres[3],
        CX=cap[0], CY=cap[1], CW=cap[2], CH=cap[3],
        CSZ=36 if not vertical else 28, CLH="1.45",
        muted=c["text_muted"], **c)
    css = CSS_TMPL % css_kwargs

    if mode == "pack":
        poses = pose_images(project, pres_mode)
        if audio_uri is None:
            audio_uri = _audio_uri(project.resolve(tl.audio_master)) if tl.audio_master else ""
    else:
        poses = {}
        from .visual.presenter import resolve_presenter_dir
        base = resolve_presenter_dir(project, pres_mode)
        for pose in D.PRESENTER_POSES:
            for ext in (".png", ".jpg", ".jpeg", ".webp"):
                f = base / f"pose_{pose}{ext}"
                if f.exists():
                    poses[pose] = ("../" + f.relative_to(project.root).as_posix())
                    break
        audio_uri = ("../" + tl.audio_master) if tl.audio_master else ""

    view_data = scene_view_data(project, tl)
    timeline_json = json.dumps(view_data, ensure_ascii=False)

    scene_groups = _scene_groups_html(project, tl, mode)

    if pres_mode == "none":
        presenter_html = ""
        presenter_mode = "none"
    elif pres_mode == "mascot":
        presenter_html = f'<div id="presenter-card">{MASCOT_SVG}</div>'
        presenter_mode = "mascot"
    else:  # photo | atlas -> same rendering path
        presenter_html = '<div id="presenter-card"></div>'
        presenter_mode = "photo"

    audio_html = (f'<audio id="voice" src="{audio_uri}" preload="auto"></audio>'
                  if audio_uri else '<audio id="voice" preload="auto"></audio>')

    js_kwargs = dict(
        W=W, H=H, FPS=tl.fps, DUR=tl.duration, TIMELINE=timeline_json,
        POSES=json.dumps(poses, ensure_ascii=False),
        PRESENTER=json.dumps(presenter_mode),
        SCENE_FADE=D.SCENE_FADE_S, TAG_FADE=D.TAG_FADE_S)
    js = JS_TMPL % js_kwargs

    html_kwargs = dict(
        LANG=tl.language, SOP_ID=tl.sop_id, TITLE=tl.title, CSS=css,
        SCENE_GROUPS=scene_groups, PRESENTER=presenter_html,
        AUDIO=audio_html, JS=js)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(HTML_TMPL % html_kwargs, encoding="utf-8")
    return out_path
