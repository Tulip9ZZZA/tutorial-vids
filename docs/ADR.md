# ADR — `tutorial-vids` Architecture Decision Records

Format: one decision per entry. Status is current for the whole build unless amended.

## ADR-001 — Python 3.12 single-package CLI; Playwright Python drives all Chromium
**Decision:** One Python package `tutorial_vids` (click CLI, pydantic v2 schema, Pillow,
Jinja2). All headless-browser work via Playwright Python (Chromium already provisioned in
the sandbox). No Node runtime dependency for the engine.
**Why:** One language end-to-end, the venv already carries every heavy dep, and Playwright
Python exposes `animations="disabled"` screenshots + `locator.boundingBox()` natively.
**Consequence:** The `capture` command is the only internet/networked component besides
`edge-tts`.

## ADR-002 — Plate-first MP4 compositing (not per-frame browser screenshots)
**Decision:** The MP4 renderer derives a segment list from the Timeline (constant visual
state = one **Plate**), screenshots each plate ONCE via the HTML Player in headless
Chromium (`?render=1`), then feeds frames to ffmpeg via `image2pipe` (mjpeg, plates
repeated for their frame count). Cross-dissolves (8 frames on Presenter Beats / scene
cuts, 4 frames on callout state changes) are pre-blended PNGs. The Progress Fill is drawn
per-frame by an ffmpeg `drawbox` expression — zero extra screenshots.
**Why:** The reference renderer (`mirror_sop`) screenshots every frame through Selenium
(~0.35 s/frame). Plate-first cuts browser time by ~10× while staying visually equivalent,
and frame counts are exact by construction (no concat drift).
**Consequence:** Continuous effects (ken-burns) are Player-only; MP4 animates states, not
continuous zooms.

## ADR-003 — Single absolute Time Base
**Decision:** `timeline.json` stores ALL times (`start_sec`/`end_sec` for scenes, caption
segments, callouts) as absolute seconds from video start. The SOP Spec may author
scene-relative caption/callout times; the compiler converts once. Valley snapping rewrites
absolute times only.
**Why:** One time base kills a whole class of off-by-gap bugs between player, renderer,
audio, and QA.

## ADR-004 — Silence-Valley snapping with conservative tolerances
**Decision:** Scene audio is analyzed with `ffmpeg -af silencedetect=noise=-32dB:d=0.22`.
Each planned caption boundary snaps to the nearest valley midpoint within ±0.9 s; snapped
boundaries stay monotonic with ≥ 0.6 s caption duration; unsnappable boundaries keep their
planned (proportional) time. Scene visual duration = scene audio duration + 0.32 s Breath
Gap (last scene: audio only).
**Why:** Cuts land in breaths, never mid-word; behavior is deterministic and testable
offline.

## ADR-005 — Render Contract: pure `renderAt(t)`, `?render=1`, `auditAt(t)`
**Decision:** The generated HTML Player exposes `window.DEMO`, `window.renderAt(t)` (pure
function of `t`; all DOM state assigned directly, `transition: none` everywhere, zero
`Math.random()`/`Date.now()`), hides the scrubber HUD under `?render=1`, and exposes
`window.auditAt(t)` returning zone/tag/ring rects + caption line count + broken-image
count for the QA gate.
**Why:** One deterministic visual truth serves Player preview, plate screenshots, and
programmatic QA alike.
**Consequence:** Blink schedules are pure functions of `t`; viseme lookup uses the
precomputed Viseme Track (from the audio envelope, computed offline in Python).

## ADR-006 — Pure-voice mastering chain (no synthetic ambience)
**Decision:** Default audio path: per-scene synth/ingest → concat with 0.32 s Breath Gaps
→ single `loudnorm=I=-14:TP=-1.2:LRA=9` pass → 48 kHz stereo WAV. No denoise, no hum, no
music bed. `--raw-mic` prepends `highpass=85`, `afftdn`, presence EQ
`equalizer=f=2800:w=1:g=2.5` per input before concat.
**Why:** Clean TTS needs mastering, not cleaning; aggressive DSP on clean voice creates
artifacts.

## ADR-007 — Zero-emoji rule for PIL/Cairo surfaces; Thai/CJK-safe captions
**Decision:** No Unicode emoji anywhere in generated pixels: badges/checks/steps are SVG
(vector) in the Player and PIL-drawn vector shapes in QA sheets. Caption Pill uses zero
`letter-spacing`, `line-height: 1.45`, explicit Thai-capable font stack, `overflow-wrap`
safe wrapping, max 2 lines — QA asserts pill height ≤ 2 lines and non-clipping.
**Why:** NotoSans renders emoji-less fonts as `□` tofu in headless rendering; tone-mark
clipping is the classic Thai caption bug.

## ADR-008 — Base64 single-file HTML Player pack
**Decision:** `render --format html` inlines: WebP plates (quality 82), presenter images
(WebP 85), Viseme Track, Timeline JSON, and the AAC 128k audio as data URIs in one
`player.html`. Target 1–5 MB.
**Why:** Storage-conscious teams get a shareable artifact with zero video encoding; file
is portable and offline-viewable.

## ADR-009 — TTS engine chain with deterministic offline fallback
**Decision:** `tts` resolves engines: `edge` (edge-tts, live network) → `pyttsx3`
(offline, if importable + espeak present) → `tone` (deterministic per-word tone bed from
numpy, always available). `--engine auto|edge|pyttsx3|tone`. Tests default to `tone`
unless explicitly told otherwise.
**Why:** CI/overnight runs must never fail on network flakiness; the tone bed keeps the
whole pipeline (sync, master, render, QA) exercisable offline.

## ADR-010 — Mockup fallback emits `MOCKUP_CHECKLIST.md`
**Decision:** Scenes with `visual_source: ui_mockup` get deterministic clean HTML/CSS
plates (rendered once via Playwright into `shots/SXX.png`) and a generated
`MOCKUP_CHECKLIST.md` entry describing the real capture to swap in later.
**Why:** Offline/OS-restricted environments still produce a polished video, with an honest
audit trail of what is synthetic.

## ADR-011 — Visual sourcing gate (Mode A > B > C)
**Decision:** Scene resolution order at build: explicit `shot_path` with existing file →
`user_shot`; `capture` plan present → `playwright_capture`; else `ui_mockup`. When a User
Shot exists and has no matching `shots/SXX.json` bbox, hardcoded/mockup callouts for that
scene are suppressed (accuracy guard).
**Why:** Real pixels beat synthetic ones; silent mockup overlays on real screenshots are
the #1 slop source.

## ADR-012 — 9:16 support is a layout table, not a fork
**Decision:** `ASPECT_LAYOUTS` maps `16:9` and `9:16` to fixed zone rects (same field
names). Player, renderer, QA, and compiler are layout-agnostic consumers.
**Why:** Aspect is data, not code paths.
