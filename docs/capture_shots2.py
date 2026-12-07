"""Досъёмка скриншотов: верх страницы /tv и раздел камер."""
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://192.168.1.73:8100"
OUT = Path(r"C:\Users\user\Documents\deepseek-harness\default-workspace\VHS-Streamer\docs\screenshots")

with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome", headless=True, args=["--force-device-scale-factor=1"])
    context = browser.new_context(viewport={"width": 1600, "height": 900}, locale="ru-RU")
    page = context.new_page()
    page.goto(BASE + "/login", wait_until="domcontentloaded", timeout=45000)
    page.fill("#username", "admin")
    page.fill("#password", "VhsServer!2026")
    page.click("button[type=submit]")
    page.wait_for_timeout(2500)

    page.goto(BASE + "/tv", wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(2000)
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(500)
    page.screenshot(path=str(OUT / "03-tv-admin.png"))

    section = page.locator("h2", has_text="Камеры: группа и тип").first
    section.scroll_into_view_if_needed()
    page.wait_for_timeout(800)
    page.screenshot(path=str(OUT / "08-tv-cameras.png"))

    page.goto(BASE + "/settings", wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(2500)
    page.evaluate("window.scrollTo(0, 0)")
    page.screenshot(path=str(OUT / "09-settings.png"))

    browser.close()
print("done")
