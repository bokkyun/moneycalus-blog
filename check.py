#!/usr/bin/env python3
"""Post-build checks for MoneyCal US.

Verifies:
  - no Hangul characters anywhere in the built site (HTML/CSS/JS/XML/TXT)
  - every <a href> internal link resolves to a file in dist/
  - every HTML page has a title, meta description, canonical, and og:title
  - every post has Article JSON-LD and the disclaimer line
  - sitemap.xml lists every generated page

    python3 check.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"
HANGUL = re.compile(r"[\u1100-\u11FF\u3130-\u318F\uAC00-\uD7A3]")
DISCLAIMER = "Not financial advice. For informational and educational purposes only."


def fail(errors: list, msg: str) -> None:
    errors.append(msg)


def main() -> int:
    errors: list = []
    if not DIST.exists():
        print("dist/ is missing — run python3 build.py first.")
        return 1

    text_exts = {".html", ".css", ".js", ".xml", ".txt", ".json", ".svg"}
    for path in sorted(DIST.rglob("*")):
        if path.is_file() and path.suffix in text_exts:
            text = path.read_text(encoding="utf-8", errors="ignore")
            hits = HANGUL.findall(text)
            if hits:
                fail(errors, "Hangul found in %s (%d chars)" % (path.relative_to(DIST), len(hits)))

    html_files = sorted(DIST.rglob("*.html"))
    for path in html_files:
        rel = path.relative_to(DIST)
        text = path.read_text(encoding="utf-8")
        for needle, label in (
            ("<title>", "title"),
            ('name="description"', "meta description"),
            ('rel="canonical"', "canonical"),
            ('property="og:title"', "og:title"),
            ('name="viewport"', "viewport"),
        ):
            if needle not in text:
                fail(errors, "%s: missing %s" % (rel, label))
        text_plain = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", text))
        if DISCLAIMER not in text_plain:
            fail(errors, "%s: missing disclaimer line" % rel)

        for href in re.findall(r'href="([^"]+)"', text):
            if href.startswith(("http://", "https://", "mailto:", "#", "//")):
                continue
            target = href.split("#")[0].split("?")[0]
            if not target:
                continue
            if not target.startswith("/"):
                fail(errors, "%s: relative href %s" % (rel, href))
                continue
            cand = DIST / target.lstrip("/")
            if target.endswith("/"):
                cand = cand / "index.html"
            if not cand.exists():
                fail(errors, "%s: broken internal link %s" % (rel, href))

    post_files = sorted((DIST / "posts").glob("*/index.html"))
    if len(post_files) < 2:
        fail(errors, "expected at least 2 posts, found %d" % len(post_files))
    for path in post_files:
        text = path.read_text(encoding="utf-8")
        if '"@type": "Article"' not in text:
            fail(errors, "%s: missing Article JSON-LD" % path.relative_to(DIST))

    sitemap = (DIST / "sitemap.xml").read_text(encoding="utf-8") if (DIST / "sitemap.xml").exists() else ""
    for path in html_files:
        rel = path.relative_to(DIST)
        if rel.name == "404.html" or rel.name == "index.html" and rel.parent == Path("."):
            continue
        url_part = "/" + str(rel.parent).replace("\\", "/") + "/"
        if url_part not in sitemap:
            fail(errors, "sitemap missing %s" % url_part)
    for required in ("robots.txt", "sitemap.xml", "rss.xml", "_headers", "404.html"):
        if not (DIST / required).exists():
            fail(errors, "missing dist/%s" % required)

    if errors:
        print("CHECK FAILED (%d issues)" % len(errors))
        for e in errors:
            print(" - " + e)
        return 1
    print("CHECK OK — %d HTML pages, %d posts, no Hangul, all internal links resolve." % (
        len(html_files), len(post_files)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
