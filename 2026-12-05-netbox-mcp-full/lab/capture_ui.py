"""Capture clean light-theme screenshots of the local NetBox 4.7 UI on 127.0.0.1:18080."""
from pathlib import Path
from playwright.sync_api import sync_playwright

DEMO_DIR = Path(__file__).resolve().parent.parent
EVIDENCE_DIR = DEMO_DIR / "evidence"
EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
BASE = "http://127.0.0.1:18080"


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": 1600, "height": 900}, color_scheme="light")
        page = ctx.new_page()

        # Login to NetBox 4.7
        page.goto(f"{BASE}/login/", wait_until="networkidle")
        page.fill('input[name="username"]', "admin")
        page.fill('input[name="password"]', "admin-lab-pass")
        page.click('button[type="submit"]')
        page.wait_for_load_state("networkidle")

        # Force light theme in localStorage if NetBox uses data-bs-theme
        page.evaluate("document.documentElement.setAttribute('data-bs-theme', 'light'); localStorage.setItem('netbox-color-mode', 'light');")

        shots = [
            ("ui-01-devices.png", f"{BASE}/dcim/devices/"),
            ("ui-02-prefixes.png", f"{BASE}/ipam/prefixes/"),
            ("ui-03-changelogs.png", f"{BASE}/core/changelog/"),
        ]
        for fname, url in shots:
            page.goto(url, wait_until="networkidle")
            page.evaluate("document.documentElement.setAttribute('data-bs-theme', 'light');")
            page.wait_for_timeout(500)
            out = EVIDENCE_DIR / fname
            page.screenshot(path=str(out), full_page=False)
            print(f"[OK] Captured {out}")

        browser.close()


if __name__ == "__main__":
    main()
