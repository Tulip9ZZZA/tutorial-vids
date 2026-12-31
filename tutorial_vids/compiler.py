"""SOP Compiler: sop.md (line DSL) or sop.json -> timeline.json + tts_script.md.

Markdown DSL (line grammar, see skills recipe recipe-sop-authoring.md):

    # SOP-DEMO-001 :: Deploy your first widget
    @meta aspect=16:9 fps=24 output=both language=en voice=en-US-AriaNeural presenter=photo

    ## S01 :: Hook :: Welcome to the console
    @pose greeting
    @duration 6.5
    @script Welcome to the Widget Console... Today we deploy a widget in three steps.
    @caption 0.0-4.0 | Welcome to the **Widget Console**.
    @callout 2.0-5.0 | bbox=1420,780,180,74 | The **Run** button
    @say SSO = "S S O"
    @capture url=https://app.example.com/deploy spot=#run-button:Run

`...` in script = Natural Pause (420 ms). `**bold**` in captions/callout labels
becomes Highlight Words. All caption/callout times are scene-relative and compile
to the absolute Time Base (ADR-003).
"""
from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

from . import domain as D
from . import __version__
from .schema import (Callout, CaptionSegment, CaptureAction, CapturePlan,
                     Scene, Timeline, dump_timeline)

META_RE = re.compile(r"@meta\s+(.+)")
SCENE_RE = re.compile(r"##\s*(S\d+)\s*::\s*(.+)$")
KV_RE = re.compile(r"(\w[\w-]*)\s*=\s*([^\s]+)")
TIME_RANGE_RE = re.compile(r"^\[?(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)\]?$")


class CompileError(ValueError):
    pass


# ---------------------------------------------------------------- text utils

def split_highlights(text: str) -> tuple[str, list[str]]:
    """'Welcome to the **Widget Console**.' -> ('Welcome to the Widget Console.',
    ['Widget Console']) — substitution adds no spaces (Thai/CJK safe)."""
    words = re.findall(r"\*\*(.+?)\*\*", text)
    plain = text.replace("**", "")
    plain = re.sub(r"\s{2,}", " ", plain).strip()
    return plain, words


def script_to_ssml(script_plain: str, say_hints: dict[str, str],
                   terms: list[str]) -> str:
    """Plain text with `...` pauses -> <speak> SSML (GLOSSARY: Natural Pause)."""
    out = script_plain.replace("...", f' <break time="{D.NATURAL_PAUSE_MS}ms"/> ')
    for term, alias in say_hints.items():
        pattern = re.compile(r"\b" + re.escape(term) + r"\b")
        out = pattern.sub(lambda m: f'<sub alias="{alias}">{m.group(0)}</sub>', out)
    for term in terms:
        if term in say_hints or term not in out:
            continue
        out = re.sub(r"\b" + re.escape(term) + r"\b",
                     lambda m: f'<emphasis level="moderate">{m.group(0)}</emphasis>', out,
                     count=0)
    return f"<speak>{out}</speak>"


def estimate_duration(script_plain: str) -> float:
    """Script-only scene duration estimate (words + pauses), >= MIN_SCENE_DUR."""
    body = script_plain.replace("...", " ")
    words = [w for w in re.split(r"\s+", body) if w]
    dur = len(words) / 2.7 + script_plain.count("...") * (D.NATURAL_PAUSE_MS / 1000)
    return max(D.MIN_SCENE_DUR, round(dur, 2))


def auto_captions(script_plain: str, scene_start: float, scene_dur: float
                  ) -> list[CaptionSegment]:
    """Sentence-split captions with proportional timing (tts pass re-snaps)."""
    parts = re.split(r"(?<=[.!?])\s+|\s*\.\.\.\s*", script_plain)
    parts = [p.strip() for p in parts if p.strip()]
    if not parts:
        return []
    weights = [max(len(p), 8) for p in parts]
    total = sum(weights)
    out, t = [], scene_start
    budget = scene_dur * 0.94  # leave a breath tail
    for i, part in enumerate(parts):
        text, hl = split_highlights(part)
        span = budget * weights[i] / total
        end = scene_start + budget if i == len(parts) - 1 else min(
            scene_start + budget, t + span)
        if end - t < D.MIN_CAPTION_DUR:
            end = min(scene_start + budget, t + D.MIN_CAPTION_DUR)
        out.append(CaptionSegment(text=text, highlight_words=hl,
                                  start_sec=round(t, 3), end_sec=round(end, 3)))
        t = end
    return out


CAPTURE_ACTIONS_RE = re.compile(r"actions=(\[.*?\])\s*")
CAPTURE_KV_RE = re.compile(r"(\w[\w-]*)=([^\s]+)")


def parse_capture_kv(body: str) -> dict:
    """@capture line grammar: url= wait= state= spot=sel:Label mask=.sel
    actions=[{...},...] — list keys accumulate; `spot`/`mask` repeat."""
    out: dict = {"spot": [], "mask": []}
    actions = []
    m = CAPTURE_ACTIONS_RE.search(body)
    if m:
        actions = [json.loads(m.group(1))]
        body = body.replace(m.group(0), " ")
    for k, v in CAPTURE_KV_RE.findall(body):
        k = k.lower()
        if k in ("spot", "mask"):
            out[k].append(v)
        elif k == "actions":
            actions.append(json.loads(v))
        else:
            out[k] = v
    if actions:
        merged: list = []
        for chunk in actions:
            merged += chunk if isinstance(chunk, list) else [chunk]
        out["actions"] = merged
    return out


# ---------------------------------------------------------------- md parsing

def parse_sop_md(path: Path) -> dict:
    lines = path.read_text(encoding="utf-8").splitlines()
    spec: dict = {"meta": {}, "scenes": []}
    scene: dict | None = None
    title_seen = False

    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("<!--"):
            continue
        if line.startswith("# ") and not line.startswith("## ") and not title_seen:
            m = re.match(r"#\s*(\S+)\s*::\s*(.+)$", line)
            if not m:
                raise CompileError(f"first heading must be '# SOP-ID :: Title': {line!r}")
            spec["sop_id"], spec["title"] = m.group(1), m.group(2).strip()
            title_seen = True
            continue
        if line.startswith("@meta"):
            for k, v in KV_RE.findall(META_RE.match(line).group(1)):
                spec["meta"][k.lower()] = v
            continue
        m = SCENE_RE.match(line)
        if m:
            scene = {"id": m.group(1), "parts": m.group(2).split("::"),
                     "captions": [], "callouts": [], "say": {}, "capture": {},
                     "script_lines": []}
            spec["scenes"].append(scene)
            continue
        if scene is None:
            continue
        if line.startswith("@script"):
            scene["script_lines"].append(line[len("@script"):].strip())
        elif line.startswith("@caption"):
            body = line[len("@caption"):].strip()
            m = TIME_RANGE_RE.match(body.split("|")[0].strip())
            if not m:
                raise CompileError(f"bad @caption time in: {line!r}")
            text = body.split("|", 1)[1].strip() if "|" in body else ""
            scene["captions"].append({
                "t": [float(m.group(1)), float(m.group(2))], "text": text})
        elif line.startswith("@callout"):
            body = line[len("@callout"):].strip()
            segs = [s.strip() for s in body.split("|")]
            m = TIME_RANGE_RE.match(segs[0])
            if not m:
                raise CompileError(f"bad @callout time in: {line!r}")
            bbox = None
            label = ""
            tone = "amber"
            for seg in segs[1:]:
                if seg.startswith("bbox="):
                    b = seg[5:].strip()
                    bbox = "auto" if b == "auto" else [float(x) for x in b.split(",")]
                elif seg.startswith("tone="):
                    tone = seg[5:]
                else:
                    label = seg
            scene["callouts"].append({
                "t": [float(m.group(1)), float(m.group(2))],
                "bbox": bbox, "label": label, "tone": tone})
        elif line.startswith("@pose"):
            scene["pose"] = line.split(None, 1)[1].strip()
        elif line.startswith("@duration"):
            scene["duration"] = float(line.split(None, 1)[1].strip())
        elif line.startswith("@shot"):
            scene["shot"] = line.split(None, 1)[1].strip()
        elif line.startswith("@source"):
            scene["source"] = line.split(None, 1)[1].strip()
        elif line.startswith("@terms"):
            scene["terms"] = [t.strip() for t in
                              line.split(None, 1)[1].split(",") if t.strip()]
        elif line.startswith("@say"):
            m = re.match(r'@say\s+(.+?)\s*=\s*"(.+?)"\s*$', line)
            if not m:
                raise CompileError(f'bad @say, want @say Term = "alias": {line!r}')
            scene["say"][m.group(1)] = m.group(2)
        elif line.startswith("@capture"):
            scene["capture"].update(
                parse_capture_kv(line[len("@capture"):]))
        elif line.startswith("@chapter"):
            scene["chapter"] = line.split(None, 1)[1].strip()
        else:
            raise CompileError(f"unrecognized line in scene {scene['id']}: {line!r}")

    if not title_seen:
        raise CompileError("missing '# SOP-ID :: Title' heading")
    return spec


def parse_sop_json(path: Path) -> dict:
    spec = json.loads(path.read_text(encoding="utf-8"))
    spec.setdefault("meta", {})
    return spec


# ---------------------------------------------------------------- compile

def compile_sop(sop_path: Path) -> Timeline:
    spec = (parse_sop_json(sop_path) if sop_path.suffix == ".json"
            else parse_sop_md(sop_path))
    meta = spec.get("meta", {})
    aspect = meta.get("aspect", meta.get("aspect_ratio", "16:9"))
    if aspect not in D.ASPECT_SIZES:
        raise CompileError(f"aspect must be one of {list(D.ASPECT_SIZES)}, got {aspect!r}")
    fps = int(meta.get("fps", D.FPS_DEFAULT))
    output_mode = meta.get("output", meta.get("output_mode", "both"))
    presenter = meta.get("presenter", "photo")
    no_presenter = meta.get("no_presenter", "false").lower() in ("1", "true", "yes")

    scenes_in = spec.get("scenes", [])
    if not scenes_in:
        raise CompileError("SOP has no scenes")

    # chapter fallback: inherit previous scene chapter
    prev_chapter = "Guide"
    built: list[Scene] = []
    t = 0.0
    for sc in scenes_in:
        parts = sc.get("parts") or []
        chapter = sc.get("chapter") or (parts[0].strip() if len(parts) >= 2 else prev_chapter)
        title = (sc.get("title") or (parts[-1].strip() if parts else "")).strip()
        prev_chapter = chapter

        script_plain = " ".join(sc.get("script_lines") or sc.get("script") or "").strip()
        say_hints = sc.get("say", {})
        terms = sc.get("terms", [])
        script_ssml = script_to_ssml(script_plain, say_hints, terms) if script_plain else ""

        dur = sc.get("duration")
        caps_in = sc.get("captions", [])
        if dur is None:
            dur = (max((c["t"][1] for c in caps_in), default=0.0) + 0.5
                   if caps_in else estimate_duration(script_plain))
        dur = max(D.MIN_SCENE_DUR, dur)

        captions: list[CaptionSegment] = []
        for c in caps_in:
            text, hl = split_highlights(c["text"])
            rel0, rel1 = c["t"]
            captions.append(CaptionSegment(
                text=text, highlight_words=hl,
                start_sec=round(t + rel0, 3), end_sec=round(t + rel1, 3)))
        if not captions and script_plain:
            captions = auto_captions(script_plain, round(t, 3), dur)

        callouts: list[Callout] = []
        for co in sc.get("callouts", []):
            rel0, rel1 = co["t"]
            bbox = co.get("bbox")
            if bbox == "auto":
                bbox = (0, 0, 10, 10)  # mockup generator resolves (ADR-010)
            callouts.append(Callout(
                bbox=tuple(bbox), label=split_highlights(co.get("label", ""))[0],
                start_sec=round(t + rel0, 3), end_sec=round(t + rel1, 3),
                tone=co.get("tone", "amber")))

        capture = None
        cap_in = sc.get("capture") or {}
        if cap_in.get("url"):
            raw_actions = cap_in.get("actions", [])
            if isinstance(raw_actions, str):
                raw_actions = json.loads(raw_actions)
            spots_raw = cap_in.get("spot", [])
            if isinstance(spots_raw, str):
                spots_raw = [spots_raw]
            mask_raw = cap_in.get("mask", [])
            if isinstance(mask_raw, str):
                mask_raw = [mask_raw]
            actions = [a if isinstance(a, CaptureAction) else CaptureAction(**a)
                       for a in raw_actions]
            capture = CapturePlan(
                url=cap_in["url"], state=cap_in.get("state"),
                wait=float(cap_in.get("wait", 0.8)),
                actions=actions, mask=list(mask_raw),
                spot=list(spots_raw))

        shot = sc.get("shot")
        visual_source = sc.get("source") or (
            "user_shot" if shot else ("playwright_capture" if capture else "ui_mockup"))

        built.append(Scene(
            id=sc["id"], chapter=chapter, title=title,
            script_plain=script_plain, script_ssml=script_ssml,
            start_sec=round(t, 3), end_sec=round(t + dur, 3),
            visual_source=visual_source, shot_path=shot, capture=capture,
            callouts=callouts, captions=captions,
            presenter_pose=sc.get("pose", "neutral")))
        t += dur

    tl = Timeline(
        sop_id=spec["sop_id"], title=spec["title"], aspect_ratio=aspect,
        resolution=D.ASPECT_SIZES[aspect], fps=fps, output_mode=output_mode,
        language=meta.get("language", "en"), voice=meta.get("voice"),
        presenter=presenter, no_presenter=no_presenter,
        duration=round(t, 3), scenes=built,
        generated_by=f"tutorial-vids {__version__}",
        created=str(date.today()))
    return tl


# ---------------------------------------------------------------- tts export

def export_tts_script(tl: Timeline, out_path: Path) -> Path:
    """Beat sheet: Plain Text + SSML per scene, ready for external TTS tools."""
    lines = [
        f"# TTS Beat Sheet — {tl.sop_id}",
        "",
        f"**{tl.title}** · {len(tl.scenes)} scenes · est total {tl.duration:.1f}s · "
        f"language `{tl.language}` · voice `{tl.voice or '(tool default)'}`",
        "",
        "**How to use (Human-in-the-Loop TTS):**",
        "1. Google AI Studio: paste the SSML block per scene into Gemini TTS and press Run.",
        "2. ElevenLabs / Speechma: paste the Plain Text (keep `...` for pauses).",
        "3. Download one file per scene as `S01.mp3` … `SNN.mp3` (or one combined file + .srt).",
        "4. Run `tutorial-vids ingest-audio --project . --audio audio/S01.mp3 ...`.",
        "",
        "---",
        "",
    ]
    for s in tl.scenes:
        est = s.end_sec - s.start_sec
        lines += [
            f"## {s.id} · {s.chapter} · {s.title}",
            f"- window: {s.start_sec:.2f}s → {s.end_sec:.2f}s (est {est:.1f}s)",
            "",
            "**Plain Text**",
            "```text",
            s.script_plain or "(no script)",
            "```",
            "",
            "**SSML**",
            "```xml",
            s.script_ssml or "<speak>(no script)</speak>",
            "```",
            "",
        ]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path


def run_compile(sop_path: Path, project_root: Path) -> Timeline:
    tl = compile_sop(sop_path)
    dump_timeline(tl, project_root / "timeline.json")
    export_tts_script(tl, project_root / "tts_script.md")
    return tl
