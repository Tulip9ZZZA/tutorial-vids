# TTS Beat Sheet — SOP-DEMO-001

**Deploy your first widget** · 5 scenes · est total 42.3s · language `en` · voice `en-US-AriaNeural`

**How to use (Human-in-the-Loop TTS):**
1. Google AI Studio: paste the SSML block per scene into Gemini TTS and press Run.
2. ElevenLabs / Speechma: paste the Plain Text (keep `...` for pauses).
3. Download one file per scene as `S01.mp3` … `SNN.mp3` (or one combined file + .srt).
4. Run `tutorial-vids ingest-audio --project . --audio audio/S01.mp3 ...`.

---

## S01 · Intro · Meet the widget console
- window: 0.00s → 8.90s (est 8.9s)

**Plain Text**
```text
Welcome to the **Widget Console**... In the next ninety seconds you will ship your first widget, following this standard operating procedure step by step.
```

**SSML**
```xml
<speak>Welcome to the **Widget Console** <break time="420ms"/>  In the next ninety seconds you will ship your first widget, following this standard operating procedure step by step.</speak>
```

## S02 · Setup · Open the deploy console
- window: 8.90s → 18.20s (est 9.3s)

**Plain Text**
```text
Open the deploy console from the operations menu... The environment chip must read Production before you continue.
```

**SSML**
```xml
<speak>Open the deploy console from the operations menu <break time="420ms"/>  The environment chip must read Production before you continue.</speak>
```

## S03 · Deploy · Fill the deploy form
- window: 18.20s → 27.30s (est 9.1s)

**Plain Text**
```text
Fill the deploy form with the widget name and target region... Then press the Run deploy button once.
```

**SSML**
```xml
<speak>Fill the deploy form with the widget name and target region <break time="420ms"/>  Then press the Run deploy button once.</speak>
```

## S04 · Verify · Watch the pipeline finish
- window: 27.30s → 35.10s (est 7.8s)

**Plain Text**
```text
The pipeline streams build, test, and ship stages... Do not close the tab while the progress bar is moving.
```

**SSML**
```xml
<speak>The pipeline streams build, test, and ship stages <break time="420ms"/>  Do not close the tab while the progress bar is moving.</speak>
```

## S05 · Wrap · Your widget is live
- window: 35.10s → 42.30s (est 7.2s)

**Plain Text**
```text
Your widget is live and the audit log has your name on it... ขั้นตอนง่าย ๆ เพียงเท่านี้ ใครในทีมก็ทำตามได้ทันทีครับ
```

**SSML**
```xml
<speak>Your widget is live and the audit log has your name on it <break time="420ms"/>  ขั้นตอนง่าย ๆ เพียงเท่านี้ ใครในทีมก็ทำตามได้ทันทีครับ</speak>
```
