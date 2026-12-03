"""Screenshot each section of the dashboard at 2x for sharing.

    python -m http.server 8080 --directory site &
    python scripts/screenshots.py http://localhost:8080 outputs/screens
"""

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

SECTIONS = [
    ("01_overview", "header.masthead"),
    ("02_forecast", "#outlook"),
    ("03_revenue_sources", "#sources"),
    ("04_buying_patterns", "#rhythm"),
    ("05_customers_at_risk", "#retention"),
]


def main(url: str, out: str) -> None:
    out_dir = Path(out)
    out_dir.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1300, "height": 900}, device_scale_factor=2)
        page.on("console", lambda m: print("console:", m.type, m.text))
        page.on("pageerror", lambda e: print("pageerror:", e))
        page.on("requestfailed", lambda r: print("requestfailed:", r.url, r.failure))
        page.goto(url, wait_until="load")
        try:
            page.wait_for_function("window.echarts && document.querySelector('#chart-fan svg')", timeout=45000)
        except Exception as exc:
            print("charts did not appear:", exc)
            print(page.evaluate("({echarts: typeof window.echarts, svgs: document.querySelectorAll('svg').length, h1: document.querySelector('h1').textContent})"))
            raise
        page.wait_for_timeout(2500)  # let chart animations finish
        page.add_style_tag(content="section, header.masthead { padding-left: 28px !important; padding-right: 28px !important; }")
        for name, selector in SECTIONS:
            el = page.locator(selector)
            el.scroll_into_view_if_needed()
            page.wait_for_timeout(400)
            el.screenshot(path=str(out_dir / f"{name}.png"))
            print("saved", name)
        browser.close()


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
