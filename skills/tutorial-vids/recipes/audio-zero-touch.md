# Recipe — Zero-Touch TTS (Mode 2)

Load when the user wants fully automated voiceover.

## Command

```bash
tutorial-vids tts --project <dir> --engine edge            # online neural voices
tutorial-vids tts --project <dir> --engine auto            # edge → pyttsx3 → tone
tutorial-vids tts --project <dir> --engine tone            # offline deterministic bed (CI)
tutorial-vids tts --project <dir> --voice th-TH-PremwadeeNeural --engine edge
```

What happens: per-scene synthesis → scenes retimed to real audio durations (+0.32 s
Breath Gap tails) → captions/callouts remapped proportionally → caption swaps snapped to
Silence Valleys → Master (`concat` + gaps + `loudnorm=I=-14:TP=-1.2:LRA=9`, 48 kHz
stereo). `timeline.json` is rewritten with `audio_master` and scene `audio_path`s.

## Engine notes

- `edge`: pure-voice neural output; pure-voice mastering only — no denoise, no hum.
- `pyttsx3`: offline; needs espeak on Linux; may be unavailable.
- `tone`: deterministic per-word tone bed — for tests/CI only, never publish it.
- `--raw-mic` switches the ingest/master chain to mic cleanup (see Mode 1 recipe);
  not needed for clean TTS.

## Verification after tts

```bash
ffprobe -v error -show_entries format=duration,sample_rate -of csv=p=0 <dir>/audio/master.wav
python -I -m tutorial_vids validate <dir>/timeline.json
```
Master duration must equal `timeline.duration` within 0.05 s (gap tails included).
