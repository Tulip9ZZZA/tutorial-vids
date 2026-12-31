"""US-005: deterministic render contract of the generated player."""
import json

from tutorial_vids.player import generate_player


def _open(project, tl):
    from playwright.sync_api import sync_playwright
    player = generate_player(project, tl, project.build_dir / "player_dev.html",
                             mode="dev")
    pw = sync_playwright().start()
    browser = pw.chromium.launch(headless=True, args=["--no-sandbox"])
    page = browser.new_page(viewport={"width": tl.resolution[0],
                                      "height": tl.resolution[1]},
                            device_scale_factor=1)
    page.goto(player.as_uri() + "?render=1", wait_until="load")
    page.wait_for_function("window.__ready === true", timeout=30000)
    return page, browser, pw


def test_render_contract_purity(with_audio):
    project, tl = with_audio
    page, browser, pw = _open(project, tl)
    try:
        a1 = page.evaluate("window.auditAt(3.0)")
        a2 = page.evaluate("window.auditAt(3.0)")
        a3 = page.evaluate("window.auditAt(3.0)")
        assert json.dumps(a1) == json.dumps(a2) == json.dumps(a3)
        assert a1["zones"]["top_bar"] and a1["zones"]["viewport"]
        assert a1["imgsBroken"] == 0
    finally:
        browser.close()
        pw.stop()


def test_no_randomness_in_player_source(with_audio):
    project, tl = with_audio
    player = generate_player(project, tl, project.build_dir / "player_dev.html",
                             mode="dev")
    src = player.read_text(encoding="utf-8")
    assert "Math.random" not in src
    assert "Date.now" not in src
    assert "transition:none" in src


def test_render_mode_hides_hud(with_audio):
    project, tl = with_audio
    page, browser, pw = _open(project, tl)
    try:
        display = page.evaluate(
            "getComputedStyle(document.getElementById('hud')).display")
        assert display == "none"
        demo = page.evaluate("({w: window.DEMO.width, h: window.DEMO.height,"
                             " fps: window.DEMO.fps, d: window.DEMO.duration})")
        assert demo == {"w": 1920, "h": 1080, "fps": 24, "d": tl.duration}
    finally:
        browser.close()
        pw.stop()


def test_caption_contract_two_lines_max(with_audio):
    project, tl = with_audio
    page, browser, pw = _open(project, tl)
    try:
        for frac in (0.1, 0.3, 0.5, 0.7, 0.9):
            audit = page.evaluate(f"window.auditAt({tl.duration * frac:.3f})")
            assert audit["captionLines"] <= 2, audit["captionText"]
            assert audit["captionText"].strip() != ""
    finally:
        browser.close()
        pw.stop()


def test_nobars_flag_pins_progress(with_audio):
    project, tl = with_audio
    from playwright.sync_api import sync_playwright
    player = generate_player(project, tl, project.build_dir / "player_dev.html",
                             mode="dev")
    pw = sync_playwright().start()
    browser = pw.chromium.launch(headless=True, args=["--no-sandbox"])
    page = browser.new_page(viewport={"width": 1920, "height": 1080},
                            device_scale_factor=1)
    page.goto(player.as_uri() + "?render=1&nobars=1", wait_until="load")
    page.wait_for_function("window.__ready === true", timeout=30000)
    try:
        page.evaluate(f"window.renderAt({tl.duration / 2:.3f})")
        w = page.evaluate(
            "document.getElementById('prog-fill').style.width")
        assert w in ("", "0%")
    finally:
        browser.close()
        pw.stop()
