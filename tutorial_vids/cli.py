"""tutorial-vids CLI — Human-Facing SOP Video Engine."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import click

from . import __version__, domain as D
from .project import Project, resolve_project_dir


def _load_tl(project: Project):
    from .schema import load_timeline
    if not project.has_timeline():
        raise click.ClickException(
            f"no timeline.json in {project.root}; run `tutorial-vids compile` first")
    return load_timeline(project.timeline_path)


def _save_options(project: Project, **opts) -> None:
    project.options_path.parent.mkdir(parents=True, exist_ok=True)
    current = {}
    if project.options_path.exists():
        current = json.loads(project.options_path.read_text())
    current.update({k: v for k, v in opts.items() if v is not None})
    project.options_path.write_text(json.dumps(current, indent=2))


def _load_options(project: Project) -> dict:
    if project.options_path.exists():
        return json.loads(project.options_path.read_text())
    return {}


def _effective_presenter(project: Project, tl, flag: str | None) -> str:
    """--presenter flag > build options > timeline meta (upgrade D-3)."""
    mode = flag or _load_options(project).get("presenter") or tl.presenter or "atlas"
    if flag == "none":
        return "none"
    return mode


def _ensure_atlas_sprites(project: Project) -> None:
    """Generate No-Tasweer pose sprites when absent (default when presenter/
    atlas exists is to reuse them)."""
    from .visual.presenter import atlas_svg_path, generate_atlas_poses
    if not atlas_svg_path(project).exists():
        raise click.ClickException(
            "character atlas not found (assets/character-atlas-8view.svg)")
    generate_atlas_poses(project, force=False)


@click.group(context_settings={"help_option_names": ["-h", "--help"]})
@click.version_option(__version__, prog_name="tutorial-vids")
def main():
    """Compile SOP steps + visuals + voiceover into MP4 or a single-file HTML player."""


@main.command()
@click.argument("sop_path", type=click.Path(exists=True, path_type=Path))
@click.option("--project", "project_root", type=click.Path(path_type=Path),
              default=".", show_default=True, help="Project directory")
def compile(sop_path, project_root):
    """SOP Spec (sop.md / sop.json) -> timeline.json + tts_script.md beat sheet."""
    from .compiler import run_compile
    project = Project(resolve_project_dir(project_root, sop_path)).ensure_dirs()
    tl = run_compile(sop_path, project.root)
    click.echo(f"compiled {tl.sop_id}: {len(tl.scenes)} scenes, "
               f"{tl.duration:.1f}s est, {tl.aspect_ratio} @ {tl.fps}fps")
    click.echo(f"  timeline: {project.timeline_path}")
    click.echo(f"  beat sheet: {project.tts_script_path}")


@main.command("export-tts")
@click.option("--project", "project_root", type=click.Path(path_type=Path), default=None)
def export_tts(project_root):
    """Re-export the TTS beat sheet (Plain Text + SSML) from timeline.json."""
    from .compiler import export_tts_script
    project = Project(resolve_project_dir(project_root))
    tl = _load_tl(project)
    out = export_tts_script(tl, project.tts_script_path)
    click.echo(f"beat sheet written: {out}")


@main.command()
@click.option("--project", "project_root", type=click.Path(path_type=Path), default=None)
@click.option("--engine", type=click.Choice(D.TTS_ENGINES), default="auto",
              help="edge (online) / pyttsx3 / tone (offline test bed)")
@click.option("--voice", default=None, help="TTS voice id, e.g. en-US-AriaNeural")
@click.option("--raw-mic", is_flag=True, help="input is untreated mic audio")
def tts(project_root, engine, voice, raw_mic):
    """Zero-Touch TTS: synthesize per-scene voiceover, valley-snap, master."""
    from .audio.tts_pass import tts_pass
    project = Project(resolve_project_dir(project_root)).ensure_dirs()
    tl = _load_tl(project)
    tl = tts_pass(project, tl, engine=engine, voice=voice, raw_mic=raw_mic)
    click.echo(f"tts done ({engine}): master={tl.audio_master} "
               f"duration={tl.duration:.2f}s")


@main.command("ingest-audio")
@click.option("--project", "project_root", type=click.Path(path_type=Path), default=None)
@click.option("--audio", "audio_files", required=True, multiple=True,
              type=click.Path(exists=True, path_type=Path),
              help="one file per scene (repeat), or one combined file")
@click.option("--srt", type=click.Path(exists=True, path_type=Path), default=None,
              help="optional .srt for combined-file caption cues")
@click.option("--raw-mic", is_flag=True)
def ingest_audio(project_root, audio_files, srt, raw_mic):
    """Human-in-the-Loop Mode 1: ingest exported TTS / recorded audio."""
    from .audio.ingest import ingest
    project = Project(resolve_project_dir(project_root)).ensure_dirs()
    tl = _load_tl(project)
    tl = ingest(project, tl, list(audio_files), srt_path=srt, raw_mic=raw_mic)
    click.echo(f"ingested: master={tl.audio_master} duration={tl.duration:.2f}s")


@main.command("capture")
@click.option("--project", "project_root", type=click.Path(path_type=Path), default=None)
@click.option("--plan", "plan_path", type=click.Path(path_type=Path), default=None,
              help="capture.json (defaults to per-scene @capture blocks)")
def capture(project_root, plan_path):
    """Mode B: headless Chromium screenshots + real DOM bounding boxes."""
    from .visual.capture import run_capture
    from .visual.shots import resolve_visuals
    project = Project(resolve_project_dir(project_root)).ensure_dirs()
    tl = _load_tl(project)
    if plan_path:
        plan = json.loads(Path(plan_path).read_text(encoding="utf-8"))
        by_id = {sc.id: sc for sc in tl.scenes}
        for entry in plan:
            sc = by_id.get(entry.get("scene"))
            if not sc:
                continue
            from .schema import CaptureAction, CapturePlan
            sc.capture = CapturePlan(
                url=entry["url"], state=entry.get("state"),
                wait=float(entry.get("wait", 0.8)),
                actions=[CaptureAction(**a) for a in entry.get("actions", [])],
                mask=list(entry.get("mask", [])),
                spot=list(entry.get("spot", [])))
    captured = run_capture(project, tl)
    resolve_visuals(project, tl, write_checklist=True)
    click.echo(f"captured {len(captured)} scenes: {', '.join(captured) or '(none)'}")


@main.command()
@click.option("--project", "project_root", type=click.Path(path_type=Path), default=None)
def mockup(project_root):
    """Mode C: render clean UI mockup plates + MOCKUP_CHECKLIST.md."""
    from .visual.mockup import run_mockup
    project = Project(resolve_project_dir(project_root)).ensure_dirs()
    tl = _load_tl(project)
    made = run_mockup(project, tl)
    click.echo(f"mockup plates: {', '.join(made) or '(none needed)'}")
    click.echo(f"checklist: {project.checklist_path}")


@main.command()
@click.option("--project", "project_root", type=click.Path(path_type=Path), default=None)
def visuals(project_root):
    """Apply the visual sourcing gate (Mode A > B > C) + MOCKUP_CHECKLIST.md."""
    from .visual.shots import resolve_visuals
    project = Project(resolve_project_dir(project_root))
    tl = _load_tl(project)
    summary = resolve_visuals(project, tl, write_checklist=True)
    click.echo(json.dumps(summary, indent=2))


@main.command()
@click.option("--project", "project_root", type=click.Path(path_type=Path), default=None)
@click.option("--presenter", type=click.Choice(["photo", "mascot", "atlas", "none"]),
              default=None, help="override presenter mode for this audit")
@click.option("--out-dir", "qa_dir", type=click.Path(path_type=Path), default=None,
              help="QA artifact directory (default build/qa)")
def qa(project_root, presenter, qa_dir):
    """Pre-Render QA gate: contact sheet + keyframe audits + overlap checks."""
    from .qa import run_qa
    project = Project(resolve_project_dir(project_root)).ensure_dirs()
    tl = _load_tl(project)
    pres_mode = _effective_presenter(project, tl, presenter)
    if pres_mode == "atlas":
        _ensure_atlas_sprites(project)
    report = run_qa(project, tl, presenter=pres_mode, qa_dir=qa_dir)
    click.echo(json.dumps({k: report[k] for k in
                           ("passed", "checks", "assets_missing")}, indent=2,
                          ensure_ascii=False))
    report_dir = Path(qa_dir) if qa_dir else project.qa_dir
    if not report["passed"]:
        raise click.ClickException(
            f"QA FAILED — report: {report_dir / 'qa_report.json'}")
    click.echo(f"QA PASSED — {report_dir / 'qa_report.json'}")


@main.command()
@click.option("--project", "project_root", type=click.Path(path_type=Path), default=None)
@click.option("--format", "fmt", type=click.Choice(["mp4", "html", "both"]),
              default=None, help="overrides timeline output_mode")
@click.option("--out", "out_path", type=click.Path(path_type=Path), default=None)
@click.option("--presenter", type=click.Choice(["photo", "mascot", "atlas", "none"]),
              default=None, help="presenter mode (atlas = No-Tasweer character)")
@click.option("--no-presenter", is_flag=True, hidden=True,
              help="deprecated alias of --presenter none")
def render(project_root, fmt, out_path, presenter, no_presenter):
    """Render outputs: lightweight HTML player and/or full MP4."""
    from .player import generate_player
    from .render import render_mp4
    project = Project(resolve_project_dir(project_root)).ensure_dirs()
    tl = _load_tl(project)
    pres_mode = _effective_presenter(project, tl,
                                     "none" if no_presenter else presenter)
    if pres_mode == "atlas":
        _ensure_atlas_sprites(project)
    mode = fmt or tl.output_mode
    no_pres = pres_mode == "none"
    stem = tl.sop_id.lower()
    if mode in ("html", "both"):
        out = out_path or (project.out_dir / f"{stem}_player.html")
        generate_player(project, tl, out, mode="pack", presenter=pres_mode)
        size = Path(out).stat().st_size / 1e6
        click.echo(f"player: {out} ({size:.2f} MB)")
    if mode in ("mp4", "both"):
        out = out_path or (project.out_dir / f"{stem}_{tl.aspect_ratio.replace(':', 'x')}.mp4")
        render_mp4(project, tl, out, no_presenter=no_pres, presenter=pres_mode)
        from .probe import av_sync_check
        check = av_sync_check(out)
        click.echo(f"mp4: {out}")
        click.echo(f"  {check['info']['width']}x{check['info']['height']} @ "
                   f"{check['info']['fps']}fps {check['info']['pix_fmt']} "
                   f"audio={check['info']['audio_codec']}/"
                   f"{check['info']['audio_channels']}ch")
        click.echo(f"  A/V delta {check['delta']}s (< 0.25s: {check['av_delta_ok']})")
        if not check["pass"]:
            raise click.ClickException(f"MP4 failed ffprobe acceptance: {check}")


@main.command()
@click.option("--sop", "sop_path", type=click.Path(exists=True, path_type=Path),
              required=True)
@click.option("--project", "project_root", type=click.Path(path_type=Path), default=None)
@click.option("--engine", type=click.Choice(D.TTS_ENGINES), default="auto")
@click.option("--voice", default=None)
@click.option("--format", "fmt", type=click.Choice(["mp4", "html", "both"]), default=None)
@click.option("--presenter", type=click.Choice(["photo", "mascot", "atlas", "none"]),
              default=None, help="presenter mode (atlas = No-Tasweer character)")
@click.option("--no-presenter", is_flag=True, hidden=True,
              help="deprecated alias of --presenter none")
@click.option("--skip-qa", is_flag=True, help="not recommended; QA gate is mandatory by default")
def build(sop_path, project_root, engine, voice, fmt, presenter, no_presenter, skip_qa):
    """Full pipeline: compile -> visuals -> tts -> qa -> render."""
    from .compiler import run_compile
    from .visual.shots import resolve_visuals
    project = Project(resolve_project_dir(project_root, sop_path)).ensure_dirs()
    pres_mode = presenter or ("none" if no_presenter else None)
    _save_options(project, presenter=pres_mode, engine=engine)
    if pres_mode == "atlas":
        _ensure_atlas_sprites(project)
        click.echo("[0/5] presenter: No-Tasweer atlas sprites ready")

    tl = run_compile(sop_path, project.root)
    pres_mode = _effective_presenter(project, tl, pres_mode)
    click.echo(f"[1/5] compiled {tl.sop_id} ({len(tl.scenes)} scenes) "
               f"presenter={pres_mode}")

    summary = resolve_visuals(project, tl, write_checklist=True)
    if summary["ui_mockup"]:
        from .visual.mockup import run_mockup
        run_mockup(project, tl)
        click.echo(f"[2/5] visuals: mockup plates for {summary['ui_mockup']}")
    else:
        click.echo(f"[2/5] visuals: user shots for {summary['user_shot']}")

    from .audio.tts_pass import tts_pass
    tl = tts_pass(project, tl, engine=engine, voice=voice)
    click.echo(f"[3/5] audio: master={tl.audio_master} dur={tl.duration:.2f}s")

    if skip_qa:
        click.echo("[4/5] qa: SKIPPED (--skip-qa)")
    else:
        from .qa import run_qa
        report = run_qa(project, tl, presenter=pres_mode)
        if not report["passed"]:
            raise click.ClickException(
                f"[4/5] QA FAILED: {project.qa_dir / 'qa_report.json'}")
        click.echo("[4/5] qa: PASSED")

    from .player import generate_player
    from .render import render_mp4
    mode = fmt or tl.output_mode
    stem = tl.sop_id.lower()
    if mode in ("html", "both"):
        out = project.out_dir / f"{stem}_player.html"
        generate_player(project, tl, out, mode="pack", presenter=pres_mode)
        click.echo(f"[5/5] player: {out} ({out.stat().st_size/1e6:.2f} MB)")
    if mode in ("mp4", "both"):
        out = project.out_dir / f"{stem}_{tl.aspect_ratio.replace(':', 'x')}.mp4"
        render_mp4(project, tl, out, no_presenter=(pres_mode == "none"),
                   presenter=pres_mode)
        click.echo(f"[5/5] mp4: {out}")


@main.command()
@click.argument("timeline_path", type=click.Path(exists=True, path_type=Path))
def validate(timeline_path):
    """Validate a timeline.json against the schema (exit 1 on failure)."""
    from .schema import load_timeline
    try:
        tl = load_timeline(timeline_path)
        click.echo(f"OK: {tl.sop_id} — {len(tl.scenes)} scenes, "
                   f"{tl.duration:.2f}s, {tl.aspect_ratio}, {len(tl.scenes)} scenes valid")
    except Exception as exc:
        click.echo(f"INVALID: {exc}", err=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
