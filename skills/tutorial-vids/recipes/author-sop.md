# Recipe — Authoring the SOP Spec

Load this when writing or editing `sop.md` / `sop.json`. Term definitions live in the
repo `GLOSSARY.md`; use those exact words.

## Markdown DSL (line grammar)

```markdown
# SOP-DEMO-001 :: Deploy your first widget
@meta aspect=16:9 fps=24 output=both language=en voice=en-US-AriaNeural presenter=photo

## S01 :: Setup :: Open the console          # id :: chapter :: title
@pose greeting            # Presenter Pose: greeting|count_3|count_5|pinch_warning|framing|open_reveal|neutral
@duration 8.5             # optional; else caption end + 0.5s, else script estimate
@source ui_mockup         # optional hint; the sourcing gate may override
@shot shots/S01.png       # optional Mode A User Shot (project-relative)
@script Open the console... The chip must read Production.
@caption 0.0-4.6 | Open the **deploy console**.       # scene-relative seconds
@caption 4.6-8.8 | The chip must read **Production**.
@callout 2.0-5.0 | bbox=1420,780,180,74 | The **Run** button
@callout 5.0-8.0 | bbox=auto | Pipeline progress     # mockup generator resolves
@say SSO = "S S O"        # SSML phonetic hint -> <sub alias="S S O">SSO</sub>
@terms Widget Console     # SSML <emphasis> for technical terms
@capture url=https://app.example.com wait=1.0 spot=#run-button:Run_button mask=.pii-email
```

Rules:
- `...` in `@script` = Natural Pause (420 ms; `<break time="420ms"/>` in SSML).
- `**bold**` in captions/labels becomes Highlight Words (`.hl` amber). No spaces are
  injected — Thai/CJK text stays intact.
- Caption/callout times are scene-relative in the Spec; the compiler emits the absolute
  Time Base in `timeline.json`.
- Captions may be omitted → auto captions split at sentence boundaries and get
  valley-snapped after TTS.
- `presenter=photo|mascot|none` global; per-scene `@pose` picks the Presenter Pose.
- JSON variant: same field names nested (`{"sop_id","title","meta":{...},"scenes":[...]}`).

## Chapter pills

`## S01 :: <chapter> :: <title>` — scenes inherit the previous chapter when omitted.
Pills render `done / active / upcoming` states automatically.

## Checklist before compiling

1. Every scene has a script or captions (otherwise the video is silent).
2. Long scripts (> ~120 words) → split scenes (poses are held 3.5–5.5 s on beats).
3. Thai lines: keep them in captions even for English voiceover (the player renders
   both; QA verifies no clipping).
4. Run `tutorial-vids compile` then `python -I -m tutorial_vids validate <project>/timeline.json`.
