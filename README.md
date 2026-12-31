# tutorial-vids

Turn human SOP steps, live Playwright captures, and voiceovers into zero-overlap 1080p MP4 videos or self-contained ~1 MB interactive HTML players, built for the agentic AI era.

MIT-licensed and deterministic from script to final frame. Every run compiles your SOP into a validated `timeline.json`, checks layout bounds and caption wrapping in a pre-render QA gate, and outputs either a standard H.264/AAC MP4 or a single HTML file you can drop into docs, Slack, or a GitHub release.

## Visual modes

| No-Tasweer Character Mode (`--presenter atlas`) | UI-Only Mode (`--presenter none`) |
| :---: | :---: |
| ![No-Tasweer Character Mode](docs/images/preview-with-character.png) | ![UI-Only Mode](docs/images/preview-no-character.png) |
| Faceless 2D turnaround character from `assets/character-atlas-8view.svg`, locked to a 2 px crown-alignment tolerance across poses. | Full-width centered UI viewport and caption pill with no presenter card. |

Atlas crown alignment is verified automatically during QA (`docs/images/presenter-atlas-check.png`).

## Quick start (CLI)

Requirements: Python 3.10+, `ffmpeg` and `ffprobe` on `PATH`, and Chromium via Playwright.

```bash
git clone https://github.com/your-org/tutorial-vids.git
cd tutorial-vids
pip install -e .
playwright install chromium
```

Build the included demo with the No-Tasweer character:

```bash
tutorial-vids build \
  --sop demo/sop.md \
  --project demo \
  --presenter atlas \
  --engine edge \
  --format both
```

Build UI-only output without a presenter card (use `--engine tone` for completely offline runs):

```bash
tutorial-vids build \
  --sop demo/sop.md \
  --project demo \
  --presenter none \
  --engine tone \
  --format both
```

Outputs land in `demo/build/out/` (`sop-demo-001_16x9.mp4` and `sop-demo-001_player.html`, plus `qa_report.json` and contact sheets under `demo/build/qa/`).

## Install as an Agent Skill

`skills/tutorial-vids/` ships as a progressive-disclosure skill (`SKILL.md` router + focused `recipes/*.md` files) for coding agents.

```bash
# Claude Code (user-level)
cp -r skills/tutorial-vids ~/.claude/skills/tutorial-vids

# Codex CLI
cp -r skills/tutorial-vids ~/.codex/skills/tutorial-vids

# Cursor (project-level)
mkdir -p .cursor/skills
cp -r skills/tutorial-vids .cursor/skills/tutorial-vids

# OpenCode
mkdir -p ~/.config/opencode/skills
cp -r skills/tutorial-vids ~/.config/opencode/skills/tutorial-vids
```

## How the pipeline works

```text
sop.md -> compile -> timeline.json -> visuals (shots | playwright | mockup)
                                   -> voiceover (ssml ingest | python-tts)
                                   -> qa (overlap, Thai/CJK diacritics, assets)
                                   -> render (1080p MP4 | ~1 MB HTML player)
```

Three user gates control each build:
- Visuals: supply your own screenshots (`shots/SXX.png` + optional bbox JSON), capture a live app with Playwright (real DOM bounding boxes, `storageState` auth, PII masking), or render clean HTML/CSS mockups with a `MOCKUP_CHECKLIST.md`.
- Voiceover: export `tts_script.md` (Plain Text + SSML) for external studio recording and run `ingest-audio`, or synthesize directly with `edge-tts` (falling back to `pyttsx3` or offline `tone`). Silence detection (`silencedetect=noise=-32dB:d=0.22`) snaps caption swaps and scene cuts to natural breath pauses.
- Output: render a self-contained HTML player (~0.8 to 1.0 MB with WebP frames and AAC audio inlined), a plate-first 1080p MP4 (`yuv420p`, H.264, 48 kHz stereo AAC, A/V drift under 0.25 s), or both.

## Commands

| Command | Purpose |
| --- | --- |
| `tutorial-vids compile sop.md --project dir` | Compile SOP spec into `timeline.json` and `tts_script.md` |
| `tutorial-vids export-tts --project dir` | Re-export Plain Text + SSML beat sheet |
| `tutorial-vids tts --engine auto\|edge\|pyttsx3\|tone` | Synthesize voiceover, valley-snap timing, and master audio |
| `tutorial-vids ingest-audio --audio f.mp3 [--srt s.srt]` | Import external TTS or recorded voiceover (`--raw-mic` cleans untreated audio) |
| `tutorial-vids capture --project dir` | Capture headless Chromium screenshots and real DOM bounding boxes |
| `tutorial-vids mockup --project dir` | Render UI mockup plates and write `MOCKUP_CHECKLIST.md` |
| `tutorial-vids visuals --project dir` | Apply the visual sourcing gate (`shots` > `playwright` > `mockup`) |
| `tutorial-vids qa --project dir --presenter atlas\|none` | Run contact sheet, keyframe, overlap, and caption checks |
| `tutorial-vids render --format mp4\|html\|both` | Render MP4 video and/or single-file HTML player |
| `tutorial-vids build --sop sop.md --project dir` | Run the full pipeline end to end |
| `tutorial-vids validate timeline.json` | Validate a timeline file against the Pydantic schema |

## Layout and bilingual caption safety

Fixed 16:9 zones are shared by the player, renderer, and QA gate so elements never collide:
- With `--presenter atlas`: top bar `y0..64`, viewport `x296..1876 y72..960`, presenter card `x14..282 y482..958`, caption pill `y966..1068`.
- With `--presenter none`: viewport `x110..1810 y72..960`, caption pill `x110..1810 y966..1068`.

Captions enforce max 2 lines, `line-height: 1.45` (>= 1.35), and `letter-spacing: 0` so multi-level Thai vowels and tone marks never clip or stack on top of each other. PIL/Cairo drawing paths use vector shapes instead of raw Unicode emojis to avoid tofu boxes.

## Repository layout

```text
tutorial_vids/        Python engine and CLI (compile, audio, visual, player, qa, render)
skills/tutorial-vids/ Agent Skill router (SKILL.md) and recipes/
assets/               8-view No-Tasweer SVG character turnaround atlas
scripts/              Atlas pose renderer (render_atlas_poses.cjs)
demo/                 Golden demo SOP, fixtures, screenshots, and atlas sprites
docs/                 Architecture decisions (ADR.md) and visual previews (images/)
tests/                Offline pytest suite (CLI paths, atlas alignment, Thai captions, QA)
GLOSSARY.md           Canonical domain vocabulary
```

## License

MIT. See [LICENSE](LICENSE).
