"""ffmpeg/ffprobe execution helpers. All media math goes through here."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path


class MediaError(RuntimeError):
    pass


def run_ffmpeg(args: list[str], quiet: bool = True) -> subprocess.CompletedProcess:
    cmd = ["ffmpeg", "-y", *args]
    if quiet:
        return subprocess.run(cmd, capture_output=True, text=True)
    return subprocess.run(cmd)


def run_ffprobe(path: str | Path, show: str = "format,streams") -> dict:
    cmd = [
        "ffprobe", "-v", "error", "-print_format", "json",
        "-show_format", *(() if show == "format" else ("-show_streams",)),
        str(path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise MediaError(f"ffprobe failed for {path}: {proc.stderr[-400:]}")
    return json.loads(proc.stdout)


def audio_info(path: str | Path) -> dict:
    meta = run_ffprobe(path)
    fmt = meta.get("format", {})
    streams = meta.get("streams", [])
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if a is None:
        raise MediaError(f"no audio stream in {path}")
    return {
        "duration": float(fmt.get("duration", a.get("duration", 0)) or 0),
        "sample_rate": int(a.get("sample_rate", 0)),
        "channels": int(a.get("channels", 0)),
        "codec": a.get("codec_name"),
    }


def av_sync_check(path: str | Path, tolerance: float = 0.25) -> dict:
    """Acceptance check: resolution/fps/pix_fmt/stereo + |video_dur - audio_dur|."""
    info = video_info(path)
    meta = run_ffprobe(path)
    v = next((s for s in meta.get("streams", [])
              if s.get("codec_type") == "video"), None)
    a = next((s for s in meta.get("streams", [])
              if s.get("codec_type") == "audio"), None)
    v_dur = float(v.get("duration", 0) or 0)
    a_dur = float(a.get("duration", 0) or 0)
    delta = abs(v_dur - a_dur)
    checks = {
        "resolution_ok": (info["width"], info["height"]) in
        {(1920, 1080), (1080, 1920)},
        "fps_ok": round(info["fps"], 3) in (24.0, 30.0, 23.976, 29.97),
        "pix_fmt_ok": info["pix_fmt"] == "yuv420p",
        "stereo_ok": info["audio_channels"] == 2,
        "av_delta_ok": delta < tolerance,
    }
    return {"video": v_dur, "audio": a_dur, "delta": round(delta, 4),
            "info": info, **checks, "pass": all(checks.values())}


def video_info(path: str | Path) -> dict:
    meta = run_ffprobe(path)
    fmt = meta.get("format", {})
    streams = meta.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if v is None:
        raise MediaError(f"no video stream in {path}")
    rate = v.get("avg_frame_rate") or v.get("r_frame_rate") or "0/1"
    num, _, den = rate.partition("/")
    fps = float(num) / float(den or 1) if den else float(num or 0)
    return {
        "width": int(v.get("width", 0)),
        "height": int(v.get("height", 0)),
        "fps": round(fps, 4),
        "pix_fmt": v.get("pix_fmt"),
        "codec": v.get("codec_name"),
        "duration": float(v.get("duration", 0) or 0),
        "audio_codec": a.get("codec_name") if a else None,
        "audio_channels": int(a.get("channels", 0)) if a else 0,
        "audio_sample_rate": int(a.get("sample_rate", 0)) if a else 0,
        "audio_bitrate": int(a.get("bit_rate", 0)) if a else 0,
        "container_duration": float(fmt.get("duration", 0) or 0),
    }
