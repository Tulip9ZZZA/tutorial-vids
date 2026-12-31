"""US-003: ingest-audio paths (per-scene files and combined + .srt)."""
from pathlib import Path

from tutorial_vids.audio.engines import synth_tone
from tutorial_vids.audio.ingest import ingest, parse_srt


def test_parse_srt_cues(tmp_path):
    srt = tmp_path / "s.srt"
    srt.write_text(
        "1\n00:00:00,000 --> 00:00:02,000\n<b>Hello</b> world\n\n"
        "2\n00:00:02,500 --> 00:00:04,000\nSecond cue\n",
        encoding="utf-8")
    cues = parse_srt(srt)
    assert len(cues) == 2
    assert cues[0]["start"] == 0.0 and cues[0]["end"] == 2.0
    assert cues[0]["text"] == "Hello world"  # markup stripped
    assert cues[1]["start"] == 2.5


def test_ingest_per_scene(tmp_path):
    from conftest import compile_project
    project, tl = compile_project(tmp_path)
    wavs = []
    for i, sc in enumerate(tl.scenes):
        w = tmp_path / f"in{i}.wav"
        synth_tone(sc.script_plain, w, None, "en")
        wavs.append(w)
    tl = ingest(project, tl, wavs)
    assert tl.audio_master and (project.root / tl.audio_master).exists()
    for sc in tl.scenes:
        assert sc.audio_path and Path(sc.audio_path).suffix == ".wav"
        assert sc.captions
    # monotonic absolute time base
    ends = [sc.end_sec for sc in tl.scenes]
    assert ends == sorted(ends)
    from tutorial_vids.probe import audio_info
    master_dur = audio_info(project.root / tl.audio_master)["duration"]
    assert abs(master_dur - tl.duration) < 0.05


def test_ingest_combined_with_srt(tmp_path):
    from conftest import compile_project
    project, tl = compile_project(tmp_path)
    # one combined track from both scene scripts
    combined = tmp_path / "all.wav"
    synth_tone(tl.scenes[0].script_plain + " " + tl.scenes[1].script_plain,
               combined, None, "en")
    srt = tmp_path / "s.srt"
    srt.write_text(
        "1\n00:00:00,000 --> 00:00:02,000\nFirst part\n\n"
        "2\n00:00:03,000 --> 00:00:05,000\nSecond part\n\n"
        "3\n00:00:06,000 --> 00:00:08,000\nThird part\n",
        encoding="utf-8")
    tl = ingest(project, tl, [combined], srt_path=srt)
    got = [c.text for sc in tl.scenes for c in sc.captions]
    assert "First part" in got and "Third part" in got
    assert tl.audio_master and (project.root / tl.audio_master).exists()
