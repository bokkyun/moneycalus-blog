#!/usr/bin/env python3
"""Live verification for https://moneycalus.com using Playwright (Chromium).

Checks every page for:
  - HTTP status
  - Hangul characters in the rendered DOM (must be 0)
  - horizontal overflow at 390px mobile width
  - console/page errors
Captures the required screenshots into /workspace/downloads/.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "https://moneycalus.com"
DOWNLOADS = Path("/workspace/downloads")
HANGUL = re.compile(r"[\u1100-\u11FF\u3130-\u318F\uAC00-\uD7A3]")

PAGES = [
    "/",
    "/posts/",
    "/posts/vtrs-breakout-pullback-analysis/",
    "/posts/us-m2-money-supply-record-2026-11/",
    "/about/",
    "/privacy/",
    "/404.html",
]


def check_page(context, path: str, mobile: bool) -> dict:
    page = context.new_page()
    errors = []
    page.on("console", lambda m: errors.append("console:" + m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append("pageerror:" + str(e)))
    resp = page.goto(BASE + path, wait_until="networkidle", timeout=45000)
    status = resp.status if resp else None
    text = page.evaluate("document.body.innerText")
    html = page.evaluate("document.documentElement.outerHTML")
    hangul_text = len(HANGUL.findall(text))
    hangul_html = len(HANGUL.findall(html))
    overflow = page.evaluate("document.documentElement.scrollWidth > window.innerWidth")
    scroll_w = page.evaluate("document.documentElement.scrollWidth")
    title = page.title()
    page.close()
    return {
        "path": path, "status": status, "title": title,
        "hangul_text": hangul_text, "hangul_html": hangul_html,
        "overflow": overflow, "scroll_w": scroll_w,
        "errors": errors, "mobile": mobile,
    }


def main() -> int:
    DOWNLOADS.mkdir(parents=True, exist_ok=True)
    results = []
    with sync_playwright() as p:
        browser = p.chromium.launch()

        # Desktop
        desktop = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
        for path in PAGES:
            results.append(check_page(desktop, path, mobile=False))

        page = desktop.new_page()
        page.goto(BASE + "/", wait_until="networkidle")
        page.screenshot(path=str(DOWNLOADS / "moneycalus-home-desktop.png"), full_page=True)
        page.goto(BASE + "/posts/vtrs-breakout-pullback-analysis/", wait_until="networkidle")
        page.screenshot(path=str(DOWNLOADS / "moneycalus-post-vtrs.png"))
        page.screenshot(path=str(DOWNLOADS / "moneycalus-post-vtrs-full.png"), full_page=True)
        page.goto(BASE + "/posts/us-m2-money-supply-record-2026-11/", wait_until="networkidle")
        page.screenshot(path=str(DOWNLOADS / "moneycalus-post-m2.png"))
        page.goto(BASE + "/posts/", wait_until="networkidle")
        page.screenshot(path=str(DOWNLOADS / "moneycalus-posts-index.png"), full_page=True)
        page.close()
        desktop.close()

        # Mobile 390px
        mobile = browser.new_context(
            viewport={"width": 390, "height": 844}, device_scale_factor=2,
            is_mobile=True, has_touch=True,
            user_agent="Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36",
        )
        for path in PAGES:
            results.append(check_page(mobile, path, mobile=True))
        page = mobile.new_page()
        page.goto(BASE + "/", wait_until="networkidle")
        page.screenshot(path=str(DOWNLOADS / "moneycalus-home-mobile.png"), full_page=True)
        page.goto(BASE + "/posts/vtrs-breakout-pullback-analysis/", wait_until="networkidle")
        page.screenshot(path=str(DOWNLOADS / "moneycalus-post-vtrs-mobile.png"), full_page=True)
        page.goto(BASE + "/posts/us-m2-money-supply-record-2026-11/", wait_until="networkidle")
        page.screenshot(path=str(DOWNLOADS / "moneycalus-post-m2-mobile.png"), full_page=True)
        page.close()
        mobile.close()

        browser.close()

    print(json.dumps(results, ensure_ascii=False, indent=1))
    bad = [r for r in results if (r["status"] not in (200, 404)) or r["hangul_text"] or r["hangul_html"] or r["overflow"] or r["errors"]]
    print("\nSUMMARY:", "OK" if not bad else "ISSUES")
    for r in bad:
        print(" -", r)
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
