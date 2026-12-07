"""Снятие скриншотов интерфейса VHS-Streamer для руководства."""
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://192.168.1.73:8100"
OUT = Path(r"C:\Users\user\Documents\deepseek-harness\default-workspace\VHS-Streamer\docs\screenshots")
OUT.mkdir(parents=True, exist_ok=True)

VIEWPORT = {"width": 1600, "height": 900}


def shot(page, url, name, wait=2500, full=False):
    page.goto(BASE + url, wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(wait)
    page.screenshot(path=str(OUT / name), full_page=full)
    print("saved", name)


with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome", headless=True, args=["--force-device-scale-factor=1"])
    context = browser.new_context(viewport=VIEWPORT, locale="ru-RU")
    page = context.new_page()

    # витрина для жителей — без входа
    shot(page, "/welcome", "01-welcome.png", wait=2000)

    # вход
    page.goto(BASE + "/login", wait_until="domcontentloaded", timeout=45000)
    page.fill("#username", "admin")
    page.fill("#password", "VhsServer!2026")
    page.click("button[type=submit]")
    page.wait_for_timeout(2500)
    print("login ->", page.url)

    shot(page, "/cameras", "02-mosaic-admin.png", wait=5000)
    shot(page, "/tv", "03-tv-admin.png", wait=2500)
    shot(page, "/settings/password", "04-password.png", wait=1500)
    shot(page, "/streams/diagnostics", "05-diagnostics.png", wait=2500)

    # мозаика оператора и модалка с PTZ
    page.goto(BASE + "/operator", wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(4000)
    page.screenshot(path=str(OUT / "06-operator.png"))
    print("saved 06-operator.png")
    try:
        page.click(".cam-card", timeout=8000)
        page.wait_for_timeout(5000)
        page.screenshot(path=str(OUT / "07-operator-ptz.png"))
        print("saved 07-operator-ptz.png")
    except Exception as error:  # noqa: BLE001
        print("modal skip:", error)

    browser.close()
