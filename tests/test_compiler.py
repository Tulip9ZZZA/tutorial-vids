"""US-002: SOP compiler (md + json -> timeline + beat sheet)."""
from tutorial_vids.compiler import (auto_captions, compile_sop,
                                    estimate_duration, script_to_ssml,
                                    split_highlights)
from tutorial_vids.schema import dump_timeline, validate_timeline

SOP = """# SOP-X-01 :: Widget deployment guide
@meta aspect=16:9 fps=30 output=html language=th voice=th-TH-NiwatNeural

## S01 :: Setup :: Install the tool
@pose count_3
@duration 6.0
@script Install the CLI... Then run the doctor command.
@caption 0.0-3.0 | Install the **CLI** first.
@caption 3.0-5.6 | Then run the **doctor** command.
@callout 1.0-3.0 | bbox=100,200,300,80 | The **Run** button
@say CLI = "C L I"
@terms CLI

## S02 :: Deploy :: Ship it
@script Ship the build now.
"""


def test_parse_and_compile_md(tmp_path):
    p = tmp_path / "sop.md"
    p.write_text(SOP, encoding="utf-8")
    tl = compile_sop(p)
    assert tl.sop_id == "SOP-X-01"
    assert tl.title == "Widget deployment guide"
    assert tl.aspect_ratio == "16:9" and tl.fps == 30
    assert tl.output_mode == "html"
    assert tl.language == "th" and tl.voice == "th-TH-NiwatNeural"
    assert [s.id for s in tl.scenes] == ["S01", "S02"]
    assert tl.scenes[0].presenter_pose == "count_3"
    assert tl.scenes[0].end_sec == 6.0
    # absolute time base: S02 starts where S01 ends
    assert tl.scenes[1].start_sec == 6.0


def test_highlights_and_text_cleaning():
    text, hl = split_highlights("Install the **CLI** first.")
    assert text == "Install the CLI first."
    assert hl == ["CLI"]


def test_thai_highlight_no_injected_spaces():
    text, hl = split_highlights("ใครในทีมก็**ทำตามได้ทันที**ครับ")
    assert text == "ใครในทีมก็ทำตามได้ทันทีครับ"  # no stray spaces
    assert hl == ["ทำตามได้ทันที"]


def test_ssml_breaks_and_sub():
    ssml = script_to_ssml("Install the CLI... Then run.", {"CLI": "C L I"}, [])
    assert ssml.startswith("<speak>")
    assert '<break time="420ms"/>' in ssml
    assert '<sub alias="C L I">CLI</sub>' in ssml


def test_ssml_emphasis_terms():
    ssml = script_to_ssml("Run the CLI now.", {}, ["CLI"])
    assert "<emphasis" in ssml


def test_callouts_absolute(tmp_path):
    p = tmp_path / "sop.md"
    p.write_text(SOP, encoding="utf-8")
    tl = compile_sop(p)
    co = tl.scenes[0].callouts[0]
    assert co.bbox == (100.0, 200.0, 300.0, 80.0)
    assert co.start_sec == 1.0 and co.end_sec == 3.0


def test_auto_captions_split_sentences():
    caps = auto_captions("First sentence here. Second one follows.", 0.0, 8.0)
    assert len(caps) == 2
    assert caps[0].start_sec == 0.0
    assert caps[1].end_sec <= 8.0 * 0.94 + 0.01


def test_estimate_duration_minimum():
    assert estimate_duration("go") >= 3.0
    assert estimate_duration("word " * 40) > 10.0


def test_json_spec_compiles(tmp_path):
    import json
    spec = {
        "sop_id": "SOP-J-1", "title": "json spec",
        "meta": {"aspect": "9:16", "fps": 24},
        "scenes": [{"id": "S01", "chapter": "C", "title": "T",
                    "script": "Do it now.", "pose": "greeting"}],
    }
    p = tmp_path / "sop.json"
    p.write_text(json.dumps(spec), encoding="utf-8")
    tl = compile_sop(p)
    assert tl.aspect_ratio == "9:16"
    assert tl.resolution == (1080, 1920)
    assert tl.scenes[0].captions  # auto captions generated


def test_roundtrip_dump_validate(tmp_path):
    p = tmp_path / "sop.md"
    p.write_text(SOP, encoding="utf-8")
    tl = compile_sop(p)
    out = tmp_path / "timeline.json"
    dump_timeline(tl, out)
    import json
    data = json.loads(out.read_text())
    tl2 = validate_timeline(data)
    assert tl2.duration == tl.duration
