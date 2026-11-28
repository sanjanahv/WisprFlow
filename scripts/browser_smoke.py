from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright


BASE_URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:3000"
artifacts = Path("docs/screenshots")
artifacts.mkdir(parents=True, exist_ok=True)
wav = artifacts / "english_find.wav"
if not wav.exists():
    raise SystemExit("Missing public synthetic audio fixture: docs/screenshots/english_find.wav")


def contained(box: dict, width: int, height: int) -> bool:
    return box["x"] >= 0 and box["y"] >= 0 and box["x"] + box["width"] <= width and box["y"] + box["height"] <= height


with sync_playwright() as playwright:
    browser = playwright.chromium.launch(
        headless=True,
        args=["--use-fake-device-for-media-stream", f"--use-file-for-fake-audio-capture={wav.resolve()}", "--use-fake-ui-for-media-stream"],
    )
    desktop = browser.new_context(viewport={"width": 1440, "height": 900}, permissions=["microphone"], base_url=BASE_URL)
    page = desktop.new_page()
    page.goto(BASE_URL, wait_until="networkidle")
    assert "Ask once" in page.locator("h1").inner_text()
    voice_box = page.locator(".voicebar").bounding_box()
    assert voice_box and contained(voice_box, 1440, 900)

    deadline = time.monotonic() + 180
    while "ready" not in (page.locator("#capability").get_attribute("class") or "").split():
        assert time.monotonic() < deadline, "index/voice readiness timed out"
        page.wait_for_timeout(500)
    page.locator("#text").fill("Find the red bicycle photo")
    page.locator("#text").press("Enter")
    page.locator(".result").first.wait_for(state="visible", timeout=30_000)
    assert page.locator(".result img").count() >= 1
    page.locator("#output").scroll_into_view_if_needed()
    page.screenshot(path=artifacts / "desktop-results.png")
    page.locator(".preview-action").first.click()
    assert page.locator("#preview").get_attribute("open") is not None
    page.keyboard.press("Escape")

    started = time.perf_counter()
    page.locator("#mic").click()
    page.wait_for_timeout(4000)
    page.locator("#mic").click()
    deadline = time.monotonic() + 120
    while "attention" not in page.locator("#text").input_value().lower():
        assert time.monotonic() < deadline, "voice transcription timed out"
        page.wait_for_timeout(250)
    assert "attention" in page.locator("#text").input_value().lower()
    deadline = time.monotonic() + 60
    while page.locator("#command").get_attribute("data-state") != "completed":
        assert time.monotonic() < deadline, "voice command execution timed out"
        page.wait_for_timeout(250)
    voice_seconds = time.perf_counter() - started
    page.locator("#text").fill("Move my transformer papers into Research except surveys")
    page.locator("#text").press("Enter")
    page.locator(".plan").wait_for(state="visible", timeout=30_000)
    assert page.locator(".plan li").count() == 3
    page.screenshot(path=artifacts / "desktop-confirmation.png")
    page.locator("#confirm").click()
    page.locator("#undo").wait_for(state="visible", timeout=30_000)
    page.locator("#undo").click()
    page.locator("#output").get_by_text("Restored 3 files.").wait_for(state="visible", timeout=30_000)

    mobile = browser.new_context(viewport={"width": 390, "height": 844}, base_url=BASE_URL)
    mobile_page = mobile.new_page()
    mobile_page.goto(BASE_URL, wait_until="networkidle")
    mobile_box = mobile_page.locator(".voicebar").bounding_box()
    assert mobile_box and contained(mobile_box, 390, 844)
    mobile_page.screenshot(path=artifacts / "mobile-workspace.png")
    medium = browser.new_context(viewport={"width": 1280, "height": 720}, base_url=BASE_URL)
    medium_page = medium.new_page()
    medium_page.goto(BASE_URL, wait_until="networkidle")
    medium_box = medium_page.locator(".voicebar").bounding_box()
    assert medium_box and contained(medium_box, 1280, 720)
    browser.close()

print(json.dumps({"browser": "Playwright Chromium", "voice_browser_seconds": round(voice_seconds, 3), "desktop": "1440x900 passed", "medium": "1280x720 passed", "mobile": "390x844 passed", "preview": "passed", "move_confirm_undo": "passed"}, indent=2))
