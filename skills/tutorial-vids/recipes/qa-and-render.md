# Recipe — QA Gate, Render, and Troubleshooting

Load when QA failed, or when producing/publishing outputs.

## The gate (mandatory before MP4)

```bash
tutorial-vids qa --project <dir>
```

Produces `build/qa/qa_report.json` + `contact_sheet.png` + 5 keyframe PNGs +
`presenter_check.png`. Checks:

1. `assets_exist` — every scene shot/audio/master on disk.
2. `layout_audit` — zero zone overlap (top bar / viewport / presenter / caption), tags &
   rings inside the viewport, **every caption ≤ 2 lines** (audits all caption midpoints),
   no broken images. Audits run through the deterministic player (`window.auditAt(t)`).
3. `contact_sheet` — one plate per scene with vector labels (never emoji).
4. `presenter_alignment` — presenter card crop has real content (photo mode).

Read failures from `checks[].detail` — they name the scene and time.

## Outputs

```bash
tutorial-vids render --project <dir> --format both   # mp4 + single-file html
```

- **MP4**: 1920×1080 / 1080×1920, `libx264 -preset veryfast -crf 20 -pix_fmt yuv420p`,
  AAC 192k 48 kHz stereo, `+faststart`. Verify:
  ```bash
  ffprobe -v error -select_streams v -show_entries stream=width,height,avg_frame_rate,pix_fmt -of csv=p=0 out.mp4
  ```
  Acceptance: correct resolution/fps/pix_fmt, stereo audio, |video − audio| < 0.25 s.
- **HTML player**: single self-contained file (base64 WebP plates, AAC audio, timeline
  data), interactive scrubber, keyboard (space/←/→/home/end), ~1–5 MB. Open in any
  browser — no server, no build step.

## Troubleshooting table

| QA failure | Cause → fix |
|---|---|
| `assets_exist` false | missing `shots/SXX.png` or audio → run `mockup`/`capture`/`tts` |
| caption > 2 lines | shorten caption text or split into two segments (≤ 34 chars/line) |
| tag outside viewport | callout bbox near an edge in Shot Space → adjust bbox or crop |
| presenter check fail (photo) | missing `presenter/pose_<pose>.png` for a scene's `@pose` |
| presenter check fail (atlas) | crown spread > 2 px → re-render sprites `tutorial-vids presenter --project <dir> --force` |
| MP4 vs audio drift | regenerate master (`tts`/`ingest-audio`), never hand-edit durations |
| HTML > 5 MB | long audio → raise compression or split scenes; plates are WebP q82 |
| nested `proj/build/out/proj/` | fixed by `resolve_project_dir`; delete the stray dir once |

Publishing checklist: QA report passed · ffprobe numbers verified · MOCKUP_CHECKLIST
empty or disclosed to the user · captions proofread · presenter poses present for every
`@pose` used.
