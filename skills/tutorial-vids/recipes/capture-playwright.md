# Recipe — Playwright Live Capture (Mode B)

Load when real app screenshots with anchored callouts are needed.

## Per-scene blocks in sop.md

```markdown
@capture url=fixtures/widget_console.html wait=1.0 \
  spot=#nav-deploy:Deploy_nav spot=#env-chip:Production_chip mask=.pii-email
@capture url=https://app.example.com/deploy state=storage/auth.json \
  actions=[{"click":"#deploy"},{"wait":0.6}] spot=#run:Run_button
```

- `url` — project-relative file or https URL. Viewport = timeline resolution,
  `device_scale_factor=1`, `animations="disabled"`, `caret="hide"`.
- `state` — Playwright `storageState.json` for authenticated apps.
- `actions` — JSON list: `{"click":sel}`, `{"fill":"sel=value"}`, `{"press":"Enter"}`,
  `{"wait":seconds}`.
- `spot=selector:Label_uses_underscores` — real DOM `locator.boundingBox()` →
  `shots/SXX.json` → Spotlight Rings land exactly on the element (Shot Space px).
- `mask=selector` — PII selectors are covered with a slate bar in the screenshot.

## Files produced

- `shots/SXX.png` (viewport-sized screenshot)
- `shots/SXX.json` `{"callouts":[{"label","bbox":[x,y,w,h],"tone"}]}`

## Rules

- Spot labels use `_` for spaces (line DSL has no quoting); they render as spaces.
- Masking is for real PII only — don't hide the UI the user must see.
- After capture run `tutorial-vids visuals` (or `build`) to re-apply the gate: captures
  win over mockups and their bbox JSONs replace compiled callouts.
- A capture without a matching shot file leaves the scene on the mockup fallback and on
  `MOCKUP_CHECKLIST.md` — surface that to the user.
