"""Fast MP4 Renderer (US-007): plate-first compositing (ADR-002).

Pipeline:
  1. Planner derives constant-visual-state Segments from the Timeline.
  2. Each unique state -> ONE plate (headless Chromium screenshot of the
     deterministic player at the segment's representative time).
  3. Frame plan: plates repeated for their frame count; scene cuts & presenter
     beats get 8-frame cross-dissolves; callout state changes get 4.
  4. ffmpeg: image2pipe mjpeg -> libx264 veryfast crf20 yuv420p; Progress Fill
     drawn per-frame via a drawbox expression; master.wav -> AAC 192k; faststart.
"""
from __future__ import annotations

import base64
import io
import json
import shutil
import tempfile
from pathlib import Path

from . import domain as D
from .player import generate_player
from .schema import Timeline


# ------------------------------------------------------------------ planning

def build_segments(tl: Timeline, no_presenter: bool, presenter: str | None = None) -> list[dict]:
    """-> [{t0,t1,scene_idx,caption_idx,callout_key,pose,dissolve}]"""
    events: list[float] = []
    for sc in tl.scenes:
        events.append(sc.start_sec)
        events.append(sc.end_sec)
        for c in sc.captions:
            events.append(c.start_sec)
            events.append(c.end_sec)
        for co in sc.callouts:
            if co.suppressed:
                continue
            events += [co.start_sec, co.end_sec]
    events = sorted({round(e, 3) for e in events
                     if 0.0 <= e <= tl.duration + 1e-9})
    if not events or events[0] > 0:
        events = [0.0] + events

    def scene_at(t: float) -> int:
        for i, sc in enumerate(tl.scenes):
            if t >= sc.start_sec and (t < sc.end_sec or i == len(tl.scenes) - 1):
                return i
        return 0

    def caption_idx(sc, t: float) -> int:
        n = -1
        for k, c in enumerate(sc.captions):
            if t >= c.start_sec:
                n = k
        return n  # -1 = breath tail (last caption holds)

    def callout_key(sc, t: float) -> tuple:
        return tuple(k for k, co in enumerate(sc.callouts)
                     if not co.suppressed and co.start_sec <= t < co.end_sec)

    segments = []
    for k in range(len(events) - 1):
        t0, t1 = events[k], events[k + 1]
        if t1 - t0 < 1.0 / tl.fps:
            continue
        si = scene_at(t0)
        sc = tl.scenes[si]
        prev_si = scene_at(max(0.0, t0 - 0.011))
        dissolve = 0
        if si != prev_si or t0 == 0.0:
            dissolve = D.DISSOLVE_FRAMES
        else:
            prev_sc = tl.scenes[prev_si]
            if callout_key(prev_sc, t0 - 0.011) != callout_key(sc, t0):
                dissolve = D.TAG_DISSOLVE_FRAMES
            elif caption_idx(prev_sc, t0 - 0.011) != caption_idx(sc, t0):
                dissolve = D.TAG_DISSOLVE_FRAMES
        segments.append({
            "t0": round(t0, 3), "t1": round(t1, 3), "scene_idx": si,
            "caption_idx": caption_idx(sc, t0),
            "callout_key": callout_key(sc, t0),
            "pose": sc.presenter_pose if ((presenter or tl.presenter) in ("photo", "atlas")
                                          and not no_presenter) else None,
            "dissolve": dissolve,
        })
    return segments


def representative_t(seg: dict) -> float:
    """Time to screenshot: past ease-ins, near segment middle."""
    span = seg["t1"] - seg["t0"]
    if span > 1.6:
        return seg["t0"] + 0.8
    return seg["t0"] + span / 2.0


# ------------------------------------------------------------------ plates

def _screenshot_plates(project, tl: Timeline, player_path: Path,
                       segments: list[dict], no_presenter: bool
                       ) -> dict[tuple, Path]:
    """One PNG per unique visual state."""
    from PIL import Image
    from playwright.sync_api import sync_playwright
    W, H = tl.resolution
    plates_dir = project.build_dir / "plates"
    plates_dir.mkdir(parents=True, exist_ok=True)

    state_of = lambda seg: (  # noqa: E731
        seg["scene_idx"], seg["caption_idx"], seg["callout_key"], seg["pose"])
    unique: dict[tuple, dict] = {}
    for seg in segments:
        unique.setdefault(state_of(seg), seg)

    plates: dict[tuple, Path] = {}
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": W, "height": H},
                                device_scale_factor=1)
        page.goto(player_path.as_uri() + "?render=1&nobars=1", wait_until="load")
        page.wait_for_function("window.__ready === true", timeout=30000)
        page.wait_for_timeout(350)
        for key, seg in unique.items():
            t = representative_t(seg)
            page.evaluate(f"window.renderAt({t:.4f})")
            fp = plates_dir / (f"p_s{key[0]}_c{key[1]}_k{abs(hash(key[2])) % 10000:04d}"
                               f"_{'none' if key[3] is None else key[3]}.png")
            page.screenshot(path=str(fp), animations="disabled")
            plates[key] = fp
        browser.close()
    return plates


def _blend(a_path: Path, b_path: Path, alpha: float) -> bytes:
    from PIL import Image
    a = Image.open(a_path).convert("RGB")
    b = Image.open(b_path).convert("RGB")
    out = Image.blend(a, b, alpha)
    buf = io.BytesIO()
    out.save(buf, "JPEG", quality=92)
    return buf.getvalue()


def _jpeg(path: Path) -> bytes:
    from PIL import Image
    buf = io.BytesIO()
    Image.open(path).convert("RGB").save(buf, "JPEG", quality=92)
    return buf.getvalue()


def _mascot_overlay(tl: Timeline, t: float, frame: "Image.Image") -> None:
    """Draw mascot mouth + blink on the plate for the MP4 (player draws SVG;
    renderer overlays at the same coordinates)."""
    from PIL import ImageDraw
    layout = D.layout_for(tl.aspect_ratio, tl.no_presenter)
    px, py, pw, ph = layout["presenter"]
    sc_i = 0
    for i, sc in enumerate(tl.scenes):
        if t >= sc.start_sec and (t < sc.end_sec or i == len(tl.scenes) - 1):
            sc_i = i
            break
    sc = tl.scenes[sc_i]
    viseme = "sil"
    for v in sc.viseme_track:
        if v.t0 <= t < v.t1:
            viseme = v.viseme
            break
    blink = (t % 3.2) >= 3.06 and (t % 3.2) <= 3.20
    # SVG viewBox 0 0 240 420 mapped onto presenter card
    def mx(x): return px + x / 240.0 * pw
    def my(y): return py + y / 420.0 * ph
    d = ImageDraw.Draw(frame)
    mouth = {"sil": (16, 4), "ai": (34, 26), "e": (40, 16), "o": (24, 26),
             "mbp": (36, 4), "fv": (30, 9)}[viseme]
    mw, mh = mouth
    cx, cy = mx(120), my(190 + mh / 2)
    # redraw mouth region over card bg, then draw mouth ellipse
    d.rectangle([cx - 46, cy - 46, cx + 46, cy + 46], fill=(16, 35, 58))
    d.ellipse([cx - mw / 2, cy - mh / 2, cx + mw / 2, cy + mh / 2],
              fill=(140, 58, 43))
    for ex in (mx(92), mx(148)):
        if blink:
            d.ellipse([ex - 13, my(120) - 3, ex + 13, my(120) + 3],
                      fill=(16, 35, 58))
        else:
            d.ellipse([ex - 13, my(112) - 14, ex + 13, my(112) + 14],
                      fill=(16, 35, 58))


# ------------------------------------------------------------------ encode

def render_mp4(project, tl: Timeline, out_path: Path, no_presenter: bool = False,
               presenter: str | None = None,
               on_progress=None) -> Path:
    fps = tl.fps
    W, H = tl.resolution
    player_path = generate_player(project, tl, project.build_dir / "player_dev.html",
                                  mode="dev", presenter=presenter)
    segments = build_segments(tl, no_presenter, presenter=presenter)
    plates = _screenshot_plates(project, tl, player_path, segments, no_presenter)

    if not tl.audio_master:
        raise RuntimeError("no audio master; run tts or ingest-audio first")
    master = project.resolve(tl.audio_master)
    if not master.exists():
        raise RuntimeError(f"audio master missing on disk: {master}")
    from .probe import audio_info
    audio_dur = audio_info(master)["duration"]

    state_of = lambda seg: (  # noqa: E731
        seg["scene_idx"], seg["caption_idx"], seg["callout_key"], seg["pose"])
    mascot = (presenter or tl.presenter) == "mascot" and not no_presenter
    prog_y, prog_h = D.PROGRESS_BAR_Y, D.PROGRESS_BAR_H
    amber = "#FFB43D"
    dur_expr = f"{tl.duration:.6f}"
    prog_w = tl.resolution[0]

    tmp = Path(tempfile.mkdtemp(prefix="tv_render_"))
    silent_mp4 = tmp / "silent.mp4"
    try:
        filter_complex = (
            f"[2:v]scale=w='max(2,{prog_w}*t/{dur_expr})':h={prog_h}:eval=frame[bar];"
            f"[0:v][bar]overlay=x=0:y={prog_y},scale=out_range=limited,"
            f"format=yuv420p[v]")
        cmd = [
            "ffmpeg", "-y",
            "-f", "image2pipe", "-vcodec", "mjpeg", "-framerate", str(fps), "-i", "-",
            "-i", str(master),
            "-f", "lavfi", "-i",
            f"color=c={amber}:s={prog_w}x{prog_h}:r={fps}",
            "-filter_complex", filter_complex,
            "-map", "[v]", "-map", "1:a",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
            "-movflags", "+faststart", "-shortest",
            # deterministic A/V end: -shortest alone can overshoot by the
            # muxer interleave queue depth (observed 2..13 frames); an explicit
            # output duration pins the video to the audio length.
            "-t", f"{audio_dur:.6f}", str(silent_mp4),
        ]
        import subprocess
        proc = subprocess.Popen(
            cmd, stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE)
        total_frames = 0
        n_segments = len(segments)
        # frame-exact lengths: cumulative rounding of boundaries (zero drift),
        # so total frames == round(duration * fps) exactly
        frame_ends = [round(seg["t1"] * fps) for seg in segments]
        frame_starts = [round(seg["t0"] * fps) for seg in segments]
        try:
            for i, seg in enumerate(segments):
                n = max(1, frame_ends[i] - frame_starts[i])
                plate = plates[state_of(seg)]
                dissolve = min(seg["dissolve"], n) if i > 0 else 0
                prev_plate = plates[state_of(segments[i - 1])] if i > 0 else None
                frame_bytes = _jpeg(plate)
                for f in range(n):
                    if dissolve and f < dissolve and prev_plate is not None:
                        alpha = (f + 0.5) / dissolve
                        data = _blend(prev_plate, plate, alpha)
                    else:
                        data = frame_bytes
                    if mascot:
                        from PIL import Image
                        im = Image.open(io.BytesIO(data))
                        t_frame = (total_frames + f) / fps
                        _mascot_overlay(tl, t_frame, im)
                        buf = io.BytesIO()
                        im.save(buf, "JPEG", quality=92)
                        data = buf.getvalue()
                    proc.stdin.write(data)
                total_frames += n
                if on_progress:
                    on_progress(i + 1, n_segments)
            proc.stdin.close()
        except BrokenPipeError:
            err = proc.stderr.read().decode(errors="replace")
            raise RuntimeError(f"ffmpeg died mid-encode: {err[-600:]}")
        stderr = proc.stderr.read().decode(errors="replace")
        rc = proc.wait()
        if rc != 0:
            raise RuntimeError(f"ffmpeg encode failed ({rc}): {stderr[-600:]}")

        out_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(silent_mp4), str(out_path))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return out_path
