---
name: tutorial-vids
description: |
  Turn SOP steps + screenshots + voiceover into a human-facing tutorial video:
  deterministic 1920x1080 / 1080x1920 MP4 or a single-file HTML player.
  Use when the user asks to "make a tutorial/SOP video", "turn these steps into a
  video", "create a walkthrough clip", "record an SOP demo", or wants TTS voiceover
  synced to annotated screenshots. Triggers: tutorial video, SOP video, walkthrough,
  screen-record demo, TTS tutorial, captioned steps video.
license: MIT
---

# tutorial-vids: Human-Facing SOP Video Engine

Compile a Human SOP into a validated `timeline.json`, attach visuals and voiceover,
pass the QA gate, and render an MP4 or a self-contained HTML player.

## When to use / not use

- Use: step-by-step procedures, product walkthroughs, SOP training clips, captioned screen demos.
- Not for: RAG/markdown indexing, generic slideshow export, or live streaming.

## Three user gates (confirm before building)

1. **Visuals (`shots` / `playwright` / `mockup`)**:
   - `shots`: user-provided screenshots in `shots/SXX.png` (+ optional bbox JSON).
   - `playwright`: live headless Chromium capture with real DOM bounding boxes and PII masking.
   - `mockup`: deterministic HTML/CSS UI plates + `MOCKUP_CHECKLIST.md` when live capture is unavailable.
2. **Voiceover (`ssml` / `python-tts`)**:
   - `ssml`: export `tts_script.md` (Plain Text + SSML) for human or studio TTS, then run `ingest-audio`.
   - `python-tts`: zero-touch synthesis via `tts --engine auto|edge|pyttsx3|tone` with silence-valley sync.
3. **Output (`html` / `mp4`)**:
   - `html`: single-file ~1 MB interactive player (`--format html`).
   - `mp4`: 1080p H.264 + stereo AAC video (`--format mp4`, or `--format both`).

## Presenter modes (`--presenter`, on `build`/`render`/`qa`)

- `atlas` (default): strict No-Tasweer character rendered from `assets/character-atlas-8view.svg`
  into 268x476 transparent sprites in `presenter/atlas/` (falls back to `presenter/` only if
  `atlas/` does not exist). Locked crown alignment (spread <= 2 px). Never draw eyes,
  eyebrows, nose, or mouth.
- `none`: UI-only mode with no presenter card and centered viewport/caption zones.
- `photo` / `mascot`: optional user portrait sprites (`presenter/pose_<pose>.png`) or built-in vector mascot.
- Precedence: CLI `--presenter` flag > `build/options.json` > `timeline.json` meta > `atlas`.

## Command map (`tutorial-vids`, installed via `pip install -e .`)

| Command | Purpose |
|---|---|
| `compile` | SOP Spec (`sop.md`/`sop.json`) -> `timeline.json` + `tts_script.md` |
| `export-tts` | Re-export Plain Text + SSML beat sheet |
| `tts` | Zero-touch TTS (`--engine auto\|edge\|pyttsx3\|tone`) + mastering |
| `ingest-audio` | Human-in-the-loop audio (+ optional `.srt`) back-port |
| `capture` | Headless Chromium screenshots + real DOM bounding boxes |
| `mockup` | Clean UI mockup plates + `MOCKUP_CHECKLIST.md` |
| `visuals` | Apply visual sourcing gate (`shots` > `playwright` > `mockup`) |
| `qa` | Mandatory pre-render gate (contact sheet, keyframes, overlap & caption audit) |
| `render` | Render `--format mp4\|html\|both` with `--presenter atlas\|none` |
| `build` | Full pipeline: compile -> visuals -> tts -> qa -> render |
| `validate` | Validate `timeline.json` against schema (exit 1 on failure) |

## Routing recipes

1. End-to-end build from SOP steps: read `recipes/full-build.md`, then run `build`.
2. Human-in-the-loop voiceover (`ssml`): `recipes/audio-human-in-the-loop.md`.
3. Zero-touch voiceover (`python-tts`): `recipes/audio-zero-touch.md`.
4. Live app capture (`playwright`): `recipes/capture-playwright.md`.
5. Authoring or editing the SOP DSL: `recipes/author-sop.md`.
6. QA failures or MP4/HTML issues: `recipes/qa-and-render.md`.

## Hard rules

- Run `qa` before `render --format mp4`; never pass `--skip-qa` on release builds.
- Zero raw Unicode emoji in PIL/Cairo pixels (use vector/SVG badges only).
- Captions: max 2 lines, <= 34 chars/line target, `line-height >= 1.35`, `letter-spacing: 0` (Thai/CJK diacritic safe).
- Real pixels beat synthetic ones: user shots without bbox JSON suppress mockup callouts by design.
- Times in `timeline.json` are absolute seconds; scene-relative times belong only in the SOP Spec.
- Use exact domain terms from `GLOSSARY.md` in flags, prompts, and JSON keys.

## Layout contract (16:9)

- With `--presenter atlas`: top bar `y0..64`, viewport `x296..1876 y72..960`, presenter card `x14..282 y482..958`, caption pill `y966..1068`.
- With `--presenter none`: no presenter card, centered viewport `x110..1810 y72..960`, centered caption pill `x110..1810 y966..1068`.

## Install

```bash
pip install -e .
playwright install chromium
# requires ffmpeg and ffprobe on PATH
```
