# Recipe — Full Build (one-shot + fallbacks)

Load this when the user wants the whole video from their steps.

## Standard path

```bash
tutorial-vids build --sop sop.md --project <dir> --engine edge --format both
```

Stages: compile → visuals gate → tts → **qa** → render (mp4 + html). Stops on QA failure
with `build/qa/qa_report.json` as the evidence — fix inputs, never skip the gate.

## Choose the audio mode first (ask or infer)

- User recorded / prefers their own voice or an external TTS studio →
  `recipes/audio-human-in-the-loop.md` (export beat sheet, then `ingest-audio`,
  then `tutorial-vids render`).
- Zero-touch → `--engine edge` (online, en-US-AriaNeural / th-TH-NiwatNeural default by
  language), `--engine tone` for offline CI (deterministic test bed, not for publishing).

## Visual sourcing order (the gate enforces this)

1. **Mode A — User Shots**: drop `shots/S01.png` (+ optional `shots/S01.json`
   `{"callouts":[{"label","bbox":[x,y,w,h]}]}`) into the project. Highest accuracy.
2. **Mode B — Playwright capture**: `@capture` blocks or `capture.json`;
   see `recipes/capture-playwright.md`.
3. **Mode C — UI Mockup**: automatic fallback; emits `MOCKUP_CHECKLIST.md` listing what
   to swap for real screenshots later. Honest, not slop: tell the user which scenes are
   still mockups.

Never overlay mockup callouts on real screenshots — the gate suppresses them unless a
matching bbox JSON exists. Report the suppression, don't bypass it.

## Presenter

Choose with `--presenter [atlas|photo|mascot|none]` on `build`/`render`/`qa`:

- `atlas` — **No-Tasweer character** (default choice for demos): faceless 2D operator
  rasterized from `assets/character-atlas-8view.svg`. Sprites live at
  `presenter/atlas/pose_<pose>.png` (268×476, transparent, crown alignment locked
  ≤ 2 px). Regenerate: `tutorial-vids presenter --project <dir>` or
  `node scripts/render_atlas_poses.cjs --project <dir> [--force]`.
  Never add facial features — QA and tests assert the atlas stays faceless.
- `photo` — face-aligned portraits at `presenter/pose_<pose>.png`
  (7 poses, portrait ≈ 768×1344). Poses cross-dissolve on Presenter Beats only.
- `mascot` — built-in vector Mascot (6 visemes × 2 blink states), zero assets.
- `none` — UI only: no presenter card; viewport centered `x=110..1810, y=72..960`,
  captions centered `x=110..1810, y=966..1068`.

Project paths resolve against the project dir (the one holding `sop.md` /
`timeline.json`) — running the CLI from inside the project never nests
`build/out` directories.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `no audio master` | run `tts` or `ingest-audio` first |
| QA `layout_audit` fail | read `qa_report.json` checks detail; usually a >2-line caption |
| mp4 duration ≠ timeline | re-run `tts`/`ingest-audio`; timeline retimes from real audio |
| capture "invalid URL" | SOP paths are project-relative; use `fixtures/page.html` |
| edge-tts offline | falls back pyttsx3→tone automatically with `--engine auto` |
