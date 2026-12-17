"""Drive the real Gradio UI with Playwright and capture screenshots."""
import subprocess, sys, time, os
from pathlib import Path

ROOT = Path(__file__).parent
SHOTS = ROOT / "screenshots"
SHOTS.mkdir(exist_ok=True)
env = dict(os.environ, NO_PROXY="localhost,127.0.0.1", no_proxy="localhost,127.0.0.1",
           PORT="7861")
proc = subprocess.Popen([sys.executable, "app.py"], cwd=ROOT, env=env,
                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
try:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1400, "height": 1000})
        for _ in range(60):
            try:
                page.goto("http://127.0.0.1:7861", timeout=3000)
                break
            except Exception:
                time.sleep(1)
        page.wait_for_selector("text=產生讀書計畫", timeout=30000)
        page.screenshot(path=SHOTS / "01_input.png")
        page.click("text=產生讀書計畫")
        page.wait_for_function("document.querySelectorAll('input[type=checkbox]').length>0", timeout=30000)
        time.sleep(2)
        page.screenshot(path=SHOTS / "02_generated_plan.png")
        # timetable area
        page.evaluate("window.scrollTo(0, 700)")
        time.sleep(1)
        page.screenshot(path=SHOTS / "03_timetable.png")
        # mark first 8 tasks done
        boxes = page.locator("input[type=checkbox]")
        n = min(8, boxes.count())
        for i in range(n):
            boxes.nth(i).check(force=True)
        page.click("text=儲存進度")
        time.sleep(3)
        time.sleep(1)
        page.evaluate("window.scrollTo(0, 1400)")
        time.sleep(1)
        page.screenshot(path=SHOTS / "04_progress_tracking.png")
        # reschedule
        page.get_by_role("button", name="🔄 動態重新排程（未完成任務重新分配）").click()
        time.sleep(3)
        time.sleep(1)
        page.evaluate("window.scrollTo(0, 2600)")
        time.sleep(1)
        page.screenshot(path=SHOTS / "05_reschedule.png")
        # stats at bottom
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        time.sleep(1.5)
        page.screenshot(path=SHOTS / "06_stats.png")
        browser.close()
    print("screenshots done:", sorted(f.name for f in SHOTS.glob("*.png")))
finally:
    proc.terminate()
