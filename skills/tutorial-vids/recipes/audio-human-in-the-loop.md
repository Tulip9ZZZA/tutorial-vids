# Recipe — Human-in-the-Loop Voiceover (Mode 1)

Load when the user must record the voice or use an external TTS studio
(Google AI Studio / ElevenLabs / Speechma).

## Flow

1. **Export the beat sheet**
   ```bash
   tutorial-vids compile sop.md --project <dir>
   tutorial-vids export-tts --project <dir>
   ```
   `tts_script.md` contains, per scene: window, est duration, **Plain Text**
   (`...` = natural pause) and **SSML** (`<speak>` + `<break time="420ms"/>`,
   `<sub alias>` phonetic hints, `<emphasis>` for `@terms`).

2. **User generates audio** — one file per scene (`S01.mp3`…`SNN.mp3`) is best;
   one combined file + `.srt` also works.

3. **Ingest**
   ```bash
   # per-scene files (order = scene order):
   tutorial-vids ingest-audio --project <dir> --audio audio/S01.mp3 audio/S02.mp3 ...
   # or one combined file + cues:
   tutorial-vids ingest-audio --project <dir> --audio narration.mp3 --srt narration.srt
   # untreated microphone audio: add --raw-mic (highpass=85 + afftdn + presence EQ
   # +2.5 dB @ 2.8 kHz, then loudnorm I=-14:TP=-1.2:LRA=9)
   ```

4. Ingest retimes every scene to the real audio, remaps captions/callouts, snaps
   caption swaps to Silence Valleys (`silencedetect=noise=-32dB:d=0.22`, ±0.9 s,
   min 0.6 s), masters to 48 kHz stereo, and rewrites `timeline.json`.

5. Render: `tutorial-vids qa --project <dir>` then `render --format both`.

## Rules

- Never chop audio to fit a caption — snap the caption, not the voice.
- Keep scene files in scene order; the tool refuses mismatched counts with a clear
  error (1-per-scene or exactly 1 combined file).
- If the combined file drifts from the compiled plan, valley snapping rescues scene
  cuts; check `timeline.json` scene windows afterwards.
