# GLOSSARY — `tutorial-vids` Ubiquitous Language

Locked before application code (MStack). Every file, function, CLI flag, and JSON key must
use these exact terms. Changes require an ADR entry.

## Domain

**SOP**:
A Standard Operating Procedure: the human-authored, step-by-step procedure a team wants to
teach. Input to the pipeline.
_Avoid_: docs, wiki article, runbook.

**SOP Spec**:
The authored source file (`sop.md` or `sop.json`) describing metadata + scenes.
Compiles into a **Timeline**.
_Avoid_: script file, config.

**Timeline**:
The single source of truth `timeline.json`: validated SOP metadata + ordered **Scenes** with
absolute times. Everything downstream (audio, player, MP4, QA) reads only the Timeline.
_Avoid_: storyboard, plan, schema file.

**Scene**:
One SOP step rendered on screen, id `S01..SN`, with `start_sec`/`end_sec` on the absolute
**Time Base**. Holds script, visual source, callouts, captions, presenter pose.
_Avoid_: slide, section, clip (a clip is rendered output).

**Chapter**:
A coarse grouping label for scenes, shown as **Step Pills** in the top bar.
_Avoid_: part, act.

**Script**:
Scene voiceover text. `script_plain` (with `...` natural pauses) and `script_ssml`
(`<speak>` + `<break>`).
_Avoid_: narration, voice line.

**Caption Segment**:
One timed caption line for a scene: `text`, `highlight_words`, `start_sec`, `end_sec`.
Captions never cross scene boundaries.
_Avoid_: subtitle file, cue (cue = SRT import only).

**Highlight Word**:
A term inside a Caption Segment rendered with the `.hl` accent style.
_Avoid_: bold, mark.

**Callout**:
A timed pointer on the visual: `bbox` (x, y, w, h in **Shot Space**), `label`,
`start_sec`, `end_sec`. Draws a Spotlight Ring + Callout Tag.
_Avoid_: annotation, arrow, tooltip.

**Shot Space**:
Pixel coordinates of the source screenshot image (native resolution). Converted to
**Display Space** by the player/renderer via `object-fit: contain` mapping.
_Avoid_: screen coords, page coords (ambiguous).

**Display Space**:
Pixel coordinates on the 1920×1080 (or 1080×1920) canvas where rings/tags are drawn.
_Avoid_: layout coords.

**Spotlight Ring**:
Timed glowing rectangle outlining a Callout bbox in Display Space.
_Avoid_: highlight box, marker.

**Callout Tag**:
Timed text badge attached to a Callout (amber or teal).
_Avoid_: label chip, badge.

**Presenter Pose**:
The presenter visual for one scene: `greeting | count_3 | count_5 | pinch_warning |
framing | open_reveal | neutral`. Poses change only on **Presenter Beats**.
_Avoid_: gesture, emotion, mood.

**Presenter Beat**:
A scene boundary where the presenter visual changes, held 3.5–5.5 s, transitioned with an
**8-frame cross-dissolve**. Never per-syllable switching.
_Avoid_: pose swap, animation frame.

**Viseme**:
Mouth shape class of the vector **Mascot** (`sil, ai, e, o, mbp, fv`); 6 visemes × 2 blink
states. Driven by a deterministic **Viseme Track** derived from the audio envelope.
_Avoid_: phoneme (linguistic), lipsync frame.

**Mascot**:
The built-in vector/SVG presenter (deterministic, zero photo assets). Alternative to
**Presenter Photos**.
_Avoid_: avatar, character, emoji.

**Presenter Photos**:
Face-aligned realistic portrait images, one per Presenter Pose, shown in the
**Presenter Card**.

**Presenter Card**:
Layout zone `x=14..282, y=482..958` (268×476) holding Presenter Photos, the Mascot, or
nothing under `--no-presenter`.

**Layout Zones**:
Fixed non-overlapping canvas regions: **Top Bar** (`y=0..64`), **Viewport**,
**Presenter Card**, **Caption Pill** (`y=966..1068`). The QA gate proves zero overlap.
_Avoid_: panels, frames.

**Top Bar**:
Persistent header: SOP id, Chapter Step Pills (`done`/`active`/`upcoming`), scene title,
linear **Progress Fill**.

**Viewport**:
Main UI window zone `x=296..1876, y=72..960` (1580×888, 16:9) or full-width
`x=60..1860` under `--no-presenter`. Wraps the visual in a macOS window wrapper
(**Mac Wrapper**) with `object-fit: contain`.

**Caption Pill**:
Bottom high-contrast zone `x=296..1876, y=966..1068`: max 2 lines, ≤ 34 chars/line, zero
`letter-spacing`, safe line-height so Thai/CJK tone marks never clip. Never raw Unicode
emoji — vector/SVG badges only.
_Avoid_: subtitle bar.

**Progress Fill**:
Amber linear bar in the Top Bar tracking absolute time.

## Visual Sourcing

**User Shot**:
User-provided screenshot `shots/SXX.png` (+ optional `shots/SXX.json` Callout bboxes).
Highest accuracy mode. Suppresses mockup callouts unless a matching bbox JSON exists.

**Playwright Capture**:
Headless Chromium (1920×1080, animations disabled) screenshot + real DOM
`locator.boundingBox()` extraction into `shots/SXX.json`.

**UI Mockup**:
Deterministic clean HTML/CSS plate rendered when real captures are unavailable; flagged in
**Mockup Checklist** for later swap.

**Mockup Checklist**:
`MOCKUP_CHECKLIST.md` listing scenes still on UI Mockup visuals, with the capture step to
replace them.

## Audio

**Voiceover**:
The scene audio. Mode 1: **Human-in-the-Loop TTS** (export beat sheet, paste into Google
AI Studio / ElevenLabs / Speechma, `ingest-audio` back). Mode 2: **Zero-Touch TTS**
(`tts` command).

**TTS Engine**:
Synthesis backend chain: `edge` (edge-tts, online) → `pyttsx3` (offline) → `tone`
(deterministic offline fallback bed for tests).

**Beat Sheet**:
Per-scene export: chapter, est. duration, plain text + SSML block, ready to paste.

**Natural Pause**:
`...` in `script_plain` → 420 ms breath in TTS and `<break time="420ms"/>` in SSML.

**Silence Valley**:
A detected breath pause in real audio (ffmpeg `silencedetect=noise=-32dB:d=0.22`).
Caption swaps and scene cuts **snap** to valleys — never chopping mid-word.

**Valley Snap**:
Moving a planned boundary to the nearest Silence Valley within tolerance (0.9 s),
keeping ≥ 0.6 s caption duration and monotonic order.

**Breath Gap**:
0.32 s silence inserted between scene audios when concatenating.

**Master**:
The final normalized voiceover: concat + Breath Gaps + `loudnorm=I=-14:TP=-1.2:LRA=9`,
48 kHz stereo, pure voice only (zero synthetic hum) unless `--raw-mic` adds
`highpass=85,afftdn` + presence EQ (+2.5 dB @ 2.8 kHz).

**Raw Mic**:
`--raw-mic` flag: input audio is untreated microphone recording → apply the cleanup chain.

## Output

**HTML Player**:
Single self-contained `player.html` (~1–5 MB): base64 WebP plates, presenter sprites,
Timeline data, interactive scrubber, keyboard shortcuts, `<audio>`-synced
`requestAnimationFrame` loop. Zero video encoding cost.

**Render Contract** (deterministic hyperframe):
`window.DEMO = {width, height, fps, duration}` + `window.renderAt(t)` — a pure function of
`t` (zero `Math.random()`, zero `Date.now()`, zero CSS transitions). `?render=1` hides the
scrubber/HUD for export. QA audits via `window.auditAt(t)`.

**Plate**:
One 1920×1080 (or 1080×1920) PNG screenshot of the HTML Player at a moment whose visual
state is constant. MP4 = plates + dissolves composited first, encoded second
(plate-first compositing).

**Contact Sheet**:
QA grid image of one plate per scene with vector labels (never emoji).

**Keyframe Audit**:
QA stills at `start / 25% / 50% / 75% / end` of total duration + programmatic overlap,
bounds, and asset checks → `qa_report.json`.

**QA Gate**:
`qa` command: Contact Sheet + Keyframe Audits + programmatic checks. Must pass before MP4
encode.

**MP4**:
1920×1080 H.264 (`libx264 -preset veryfast -crf 20 -pix_fmt yuv420p`), AAC 192k,
`-movflags +faststart`. Verified via `ffprobe`: resolution, fps, pixel format, stereo,
`|video_duration − audio_duration| < 0.25 s`.

## Project Layout Terms

**Project**:
A working directory holding `sop.md`, `timeline.json`, `tts_script.md`,
`MOCKUP_CHECKLIST.md`, `shots/`, `audio/`, `build/qa/`, `build/out/`.

**Story**:
One atomic, testable unit of the build (`US-001`…`US-008`) tracked in `prd.json` with
`passes: true|false`.

**Time Base**:
Absolute seconds from video start, shared by scenes, captions, callouts, viseme track, and
audio. Scene-relative times in the SOP Spec are compiled to absolute.
_Avoid_: local time, offset time.
