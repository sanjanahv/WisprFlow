from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import soundfile as sf
from playwright.sync_api import sync_playwright


BASE_URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:3000"
artifacts = Path("data/browser-smoke")
artifacts.mkdir(parents=True, exist_ok=True)
wav = artifacts / "english_find.wav"
samples, rate = sf.read("data/audio/english_find.mp3")
sf.write(wav, samples, rate, subtype="PCM_16")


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
    assert "Say what you need" in page.locator("h1").inner_text()
    voice_box = page.locator(".voicebar").bounding_box()
    assert voice_box and contained(voice_box, 1440, 900)

    started = time.perf_counter()
    page.locator("#mic").click()
    page.wait_for_timeout(4000)
    page.locator("#mic").click()
    page.locator(".result").first.wait_for(state="visible", timeout=120_000)
    voice_seconds = time.perf_counter() - started
    assert "attention" in page.locator("#text").input_value().lower()
    page.screenshot(path=artifacts / "desktop-results.png", full_page=True)

    page.locator("#text").fill("Move my transformer papers into Research except surveys")
    page.locator("#text").press("Enter")
    page.locator(".plan").wait_for(state="visible", timeout=30_000)
    assert page.locator(".plan p").inner_text().count("\n") + 1 == 3
    page.locator("#confirm").click()
    page.locator("#undo").wait_for(state="visible", timeout=30_000)
    page.locator("#undo").click()
    page.get_by_text("Restored 3 files.").wait_for(state="visible", timeout=30_000)

    mobile = browser.new_context(viewport={"width": 390, "height": 844}, base_url=BASE_URL)
    mobile_page = mobile.new_page()
    mobile_page.goto(BASE_URL, wait_until="networkidle")
    mobile_box = mobile_page.locator(".voicebar").bounding_box()
    assert mobile_box and contained(mobile_box, 390, 844)
    mobile_page.screenshot(path=artifacts / "mobile.png", full_page=True)
    browser.close()

print(json.dumps({"browser": "Playwright Chromium 141", "voice_browser_seconds": round(voice_seconds, 3), "desktop": "1440x900 passed", "mobile": "390x844 passed", "move_confirm_undo": "passed"}, indent=2))
