"""Capture light-theme screenshots of our AI-created Grafana 13.0.2 dashboard and datasources."""
from pathlib import Path
from playwright.sync_api import sync_playwright

DEMO_DIR = Path(__file__).resolve().parent.parent
EVIDENCE_DIR = DEMO_DIR / "evidence"
EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
BASE = "http://127.0.0.1:13000"


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": 1600, "height": 900}, color_scheme="light")
        page = ctx.new_page()

        page.goto(f"{BASE}/login", wait_until="networkidle")
        page.fill('input[name="user"]', "admin")
        page.fill('input[name="password"]', "grafana-lab-pass")
        page.click('button[type="submit"]')
        page.wait_for_load_state("networkidle")
        page.wait_for_timeout(1500)

        # Open the AI-created Congested WAN Uplink Triage dashboard
        page.goto(f"{BASE}/d/wan-uplink-triage?from=now-5m&to=now&theme=light", wait_until="networkidle")
        page.wait_for_timeout(2000)
        page.keyboard.press("Escape")
        page.wait_for_timeout(1500)
        page.screenshot(path=str(EVIDENCE_DIR / "ui-01-dashboard.png"), full_page=False)
        print("[OK] Captured ui-01-dashboard.png")

        # Open Datasources view
        page.goto(f"{BASE}/connections/datasources", wait_until="networkidle")
        page.wait_for_timeout(1500)
        page.screenshot(path=str(EVIDENCE_DIR / "ui-02-datasources.png"), full_page=False)
        print("[OK] Captured ui-02-datasources.png")

        browser.close()


if __name__ == "__main__":
    main()
