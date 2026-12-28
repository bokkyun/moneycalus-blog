#!/usr/bin/env python3
"""Static site builder for MoneyCal US (moneycalus.com).

- posts/*.md   -> /posts/<slug>/index.html  (frontmatter required)
- pages/*.md   -> /<slug>/index.html        (frontmatter required)
- templates/   -> base / index / post / list / page / 404 + partials
- static/      -> copied to dist/static as-is

Standard library only.

    python3 build.py            # build dist/
    python3 build.py --clean    # remove dist/ first, then build
"""

from __future__ import annotations

import html
import json
import re
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
KST = timezone(timedelta(hours=9))


# --------------------------------------------------------------------------
# Config
# --------------------------------------------------------------------------


def load_config() -> dict:
    path = ROOT / "site.json"
    if not path.exists():
        sys.exit("site.json is missing.")
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


# --------------------------------------------------------------------------
# Frontmatter (YAML subset: key: value, [a, b], - item, | block)
# --------------------------------------------------------------------------


def _scalar(raw: str):
    s = raw.strip()
    if s == "":
        return ""
    if (s[0] == s[-1]) and s[0] in ("'", '"') and len(s) >= 2:
        return s[1:-1]
    if s.startswith("[") and s.endswith("]"):
        inner = s[1:-1].strip()
        if not inner:
            return []
        return [_scalar(p) for p in inner.split(",")]
    low = s.lower()
    if low in ("true", "yes"):
        return True
    if low in ("false", "no"):
        return False
    if low in ("null", "~"):
        return None
    return s


def parse_frontmatter(text: str):
    text = text.replace("\r\n", "\n")
    if not text.startswith("---"):
        return {}, text
    lines = text.split("\n")
    if lines[0].strip() != "---":
        return {}, text
    end = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() in ("---", "..."):
            end = idx
            break
    if end is None:
        return {}, text

    meta: dict = {}
    key = None
    block_mode = None
    block: list = []

    def flush():
        nonlocal key, block_mode, block
        if key is not None:
            if block_mode == "|":
                meta[key] = "\n".join(block).strip()
            elif block_mode == ">":
                meta[key] = " ".join(x.strip() for x in block).strip()
            elif block_mode == "list":
                meta[key] = [b.strip() for b in block if b.strip()]
        key, block_mode, block = None, None, []

    for raw in lines[1:end]:
        if block_mode in ("|", ">"):
            block.append(raw)
            continue
        if block_mode == "list":
            if re.match(r"^\s*-\s+", raw):
                block.append(re.sub(r"^\s*-\s+", "", raw))
                continue
            flush()
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        m = re.match(r"^([A-Za-z0-9_.-]+)\s*:\s*(.*)$", s)
        if not m:
            continue
        flush()
        key, value = m.group(1), m.group(2)
        if value.strip() in ("|", ">"):
            block_mode = value.strip()
            block = []
        elif value.strip() == "":
            block_mode = "list"
            block = []
        else:
            meta[key] = _scalar(value)
            key = None
    flush()

    body = "\n".join(lines[end + 1:])
    return meta, body


# --------------------------------------------------------------------------
# Markdown -> HTML (standard library only)
# --------------------------------------------------------------------------

_CODE_SPAN = re.compile(r"`([^`\n]+)`")


def _esc(text: str) -> str:
    return html.escape(text, quote=False)


def inline(text: str) -> str:
    stash: list = []

    def keep_code(m):
        stash.append("<code>%s</code>" % _esc(m.group(1)))
        return "\x00%d\x00" % (len(stash) - 1)

    text = _CODE_SPAN.sub(keep_code, text)
    text = _esc(text)

    def img(m):
        alt, url, title = m.group(1), m.group(2), m.group(3)
        t = ' title="%s"' % _esc(title) if title else ""
        return '<img src="%s" alt="%s"%s loading="lazy" />' % (url, _esc(alt), t)

    def link(m):
        label, url, title = m.group(1), m.group(2), m.group(3)
        t = ' title="%s"' % _esc(title) if title else ""
        ext = ""
        if url.startswith("http") and "moneycalus.com" not in url:
            ext = ' target="_blank" rel="noopener"'
        return '<a href="%s"%s%s>%s</a>' % (url, t, ext, label)

    text = re.sub(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+&quot;([^&]*)&quot;)?\)", img, text)
    text = re.sub(r"\[([^\]]+)\]\(([^)\s]+)(?:\s+&quot;([^&]*)&quot;)?\)", link, text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<![\w*])\*([^*\n]+)\*(?![\w*])", r"<em>\1</em>", text)
    text = re.sub(r"~~(.+?)~~", r"<del>\1</del>", text)

    def restore(m):
        return stash[int(m.group(1))]

    return re.sub(r"\x00(\d+)\x00", restore, text)


def _is_table_sep(line: str) -> bool:
    s = line.strip()
    if "-" not in s:
        return False
    return bool(re.fullmatch(r"\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?", s))


def _split_row(line: str) -> list:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


_NUMERIC_CELL_RE = re.compile(r"^[-+]?[\d,]+(?:\.\d+)?\s*(?:%|x|B|M|T|\$)?$")


def _table_html(header_line: str, sep_line: str, rows: list) -> str:
    heads = _split_row(header_line)
    aligns = []
    for cell in _split_row(sep_line):
        c = cell.strip()
        if c.startswith(":") and c.endswith(":"):
            aligns.append("center")
        elif c.endswith(":"):
            aligns.append("right")
        else:
            aligns.append("left")
    while len(aligns) < len(heads):
        aligns.append("left")

    body = [_split_row(row) for row in rows]

    def is_number(value: str) -> bool:
        v = value.strip().replace("*", "").replace("$", "").strip()
        if not v or v in ("-", "—", "–"):
            return False
        return bool(_NUMERIC_CELL_RE.match(v))

    nums = set()
    for idx in range(len(heads)):
        vals = [c[idx] for c in body if idx < len(c)]
        if len(vals) >= 2 and sum(1 for v in vals if is_number(v)) >= max(1, int(len(vals) * 0.6)):
            nums.add(idx)

    def cell_attr(idx: int) -> str:
        if idx == 0:
            return ""
        a = aligns[idx] if idx < len(aligns) else "left"
        if idx in nums:
            a = "right"
        if a == "left":
            return ""
        cls = "ta-%s" % a
        if idx in nums:
            cls += " ta-num"
        return ' class="%s"' % cls

    out = ['<div class="table-block"><div class="table-wrap"><table class="md-table"><thead><tr>']
    for idx, h in enumerate(heads):
        out.append("<th%s>%s</th>" % (cell_attr(idx), inline(h)))
    out.append("</tr></thead><tbody>")
    for cells in body:
        out.append("<tr>")
        for idx in range(len(heads)):
            value = cells[idx] if idx < len(cells) else ""
            out.append("<td%s>%s</td>" % (cell_attr(idx), inline(value)))
        out.append("</tr>")
    out.append("</tbody></table></div></div>")
    return "".join(out)


_LIST_ITEM = re.compile(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$")


def _is_ordered(marker: str) -> bool:
    return bool(re.match(r"^\d", marker))


def _list_html(lines: list, start: int, base_indent: int):
    first = _LIST_ITEM.match(lines[start])
    ordered = _is_ordered(first.group(2))
    tag = "ol" if ordered else "ul"
    items: list = []
    i = start
    n = len(lines)

    while i < n:
        m = _LIST_ITEM.match(lines[i])
        if not m:
            break
        indent = len(m.group(1))
        same_kind = _is_ordered(m.group(2)) == ordered
        if indent < base_indent:
            break
        if indent == base_indent and not same_kind:
            break
        if indent > base_indent:
            sub, i = _list_html(lines, i, indent)
            if items:
                items[-1] = items[-1][: -len("</li>")] + sub + "</li>"
            else:
                items.append("<li>%s</li>" % sub)
            continue

        item = m.group(3)
        i += 1
        extra = []
        while i < n and lines[i].strip() and not _LIST_ITEM.match(lines[i]):
            extra.append(lines[i].strip())
            i += 1
        if i < n and not lines[i].strip():
            j = i
            while j < n and not lines[j].strip():
                j += 1
            nxt = _LIST_ITEM.match(lines[j]) if j < n else None
            if nxt and len(nxt.group(1)) == base_indent and _is_ordered(nxt.group(2)) == ordered:
                i = j

        html_item = inline(item)
        if extra:
            html_item += " " + inline(" ".join(extra))
        items.append("<li>%s</li>" % html_item)

    return "<%s>%s</%s>" % (tag, "".join(items), tag), i


_H2_COUNTER = [0]


def md_to_html(text: str) -> str:
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    out: list = []
    i, n = 0, len(lines)

    while i < n:
        line = lines[i]
        s = line.strip()

        if not s:
            i += 1
            continue

        if s.startswith("```"):
            lang = s[3:].strip()
            i += 1
            buf = []
            while i < n and not lines[i].strip().startswith("```"):
                buf.append(lines[i])
                i += 1
            i += 1
            cls = ' class="language-%s"' % _esc(lang) if lang else ""
            out.append("<pre><code%s>%s</code></pre>" % (cls, _esc("\n".join(buf))))
            continue

        m = re.match(r"^(#{1,6})\s+(.*?)\s*#*$", s)
        if m:
            level = len(m.group(1))
            if level == 1:
                level = 2
            if level == 2:
                _H2_COUNTER[0] += 1
                out.append('<h2 id="sec-%d">%s</h2>' % (_H2_COUNTER[0], inline(m.group(2))))
            else:
                out.append("<h%d>%s</h%d>" % (level, inline(m.group(2)), level))
            i += 1
            continue

        if re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", s):
            out.append("<hr />")
            i += 1
            continue

        if "|" in s and i + 1 < n and _is_table_sep(lines[i + 1]):
            header_line = line
            sep_line = lines[i + 1]
            i += 2
            rows = []
            while i < n and lines[i].strip() and "|" in lines[i]:
                rows.append(lines[i])
                i += 1
            out.append(_table_html(header_line, sep_line, rows))
            continue

        if s.startswith(">"):
            buf = []
            while i < n and lines[i].strip().startswith(">"):
                buf.append(re.sub(r"^\s*>\s?", "", lines[i]))
                i += 1
            out.append("<blockquote>\n%s\n</blockquote>" % md_to_html("\n".join(buf)))
            continue

        if re.match(r"^(\s*)([-*+]|\d+[.)])\s+", line):
            indent = len(re.match(r"^(\s*)", line).group(1))
            chunk, i = _list_html(lines, i, indent)
            out.append(chunk)
            continue

        if s.startswith("<"):
            buf = []
            while i < n and lines[i].strip():
                buf.append(lines[i])
                i += 1
            out.append("\n".join(buf))
            continue

        buf = []
        while i < n:
            cur = lines[i]
            if not cur.strip():
                break
            if re.match(r"^(#{1,6})\s", cur.strip()):
                break
            if cur.strip().startswith(("```", ">", "<")):
                break
            if re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", cur.strip()):
                break
            if re.match(r"^(\s*)([-*+]|\d+[.)])\s+", cur):
                break
            if "|" in cur and i + 1 < n and _is_table_sep(lines[i + 1]):
                break
            buf.append(cur)
            i += 1
        if not buf:
            buf = [line]
            i += 1
        joined = ""
        for piece in buf:
            hard = piece.endswith("  ")
            joined += inline(piece.rstrip()) + ("<br />\n" if hard else " ")
        out.append("<p>%s</p>" % joined.strip())

    return "\n".join(out)


# --------------------------------------------------------------------------
# Templates ({{name}} substitution)
# --------------------------------------------------------------------------

_TPL_KEY = re.compile(r"\{\{\s*([a-zA-Z0-9_]+)\s*\}\}")


def render_template(text: str, mapping: dict, name: str = "template") -> str:
    missing = set()

    def repl(m):
        key = m.group(1)
        if key not in mapping:
            missing.add(key)
            return ""
        return str(mapping[key])

    result = _TPL_KEY.sub(repl, text)
    if missing:
        sys.exit("%s: missing template variables %s" % (name, sorted(missing)))
    return result


def tpl(name: str) -> str:
    return (ROOT / "templates" / name).read_text(encoding="utf-8")


def partial(name: str, mapping: dict) -> str:
    return render_template(tpl("partials/%s.html" % name), mapping, "partials/%s.html" % name)


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------


def fmt_date(value: str) -> str:
    raw = (value or "").strip().replace(".", "-").replace("/", "-")
    for pattern in ("%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(raw[: len("2026-01-01 00:00")].strip(), pattern)
        except ValueError:
            continue
        return "%s %d, %d" % (dt.strftime("%B"), dt.day, dt.year)
    return value


def iso_date(value: str) -> str:
    raw = (value or "").strip().replace(".", "-").replace("/", "-")
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", raw)
    return m.group(0) if m else datetime.now(KST).strftime("%Y-%m-%d")


def rfc822(value: str) -> str:
    d = iso_date(value)
    try:
        dt = datetime.strptime(d, "%Y-%m-%d").replace(hour=8, tzinfo=KST)
    except ValueError:
        dt = datetime.now(KST)
    return dt.strftime("%a, %d %b %Y %H:%M:%S %z")


def plain(text: str) -> str:
    return " ".join(re.sub(r"<[^>]+>", " ", text).split())


def slug_ok(slug: str) -> bool:
    return bool(re.fullmatch(r"[a-z0-9][a-z0-9\-_]*", slug))


def _as_list(value) -> list:
    if not value:
        return []
    if isinstance(value, str):
        return [value]
    return [str(v) for v in value if str(v).strip()]


def parse_faq(value) -> list:
    pairs = []
    for item in _as_list(value):
        if "::" not in item:
            continue
        q, a = item.split("::", 1)
        if q.strip() and a.strip():
            pairs.append((q.strip(), a.strip()))
    return pairs


def collect(kind: str) -> list:
    folder = ROOT / kind
    items = []
    if not folder.exists():
        return items
    for path in sorted(folder.glob("*.md")):
        if path.name.startswith("_"):
            continue
        meta, body = parse_frontmatter(path.read_text(encoding="utf-8"))
        slug = str(meta.get("slug") or path.stem)
        if not slug_ok(slug):
            slug = re.sub(r"[^a-z0-9\-_]+", "-", slug.lower()).strip("-") or "post"
        _H2_COUNTER[0] = 0
        body_html = md_to_html(body)
        desc = str(meta.get("description") or "").strip()
        if not desc:
            first = re.search(r"<p>(.*?)</p>", body_html, re.S)
            desc = plain(first.group(1))[:160] if first else ""
        items.append({
            "meta": meta,
            "path": path,
            "slug": slug,
            "title": str(meta.get("title") or path.stem),
            "date": str(meta.get("date") or ""),
            "updated": str(meta.get("updated") or ""),
            "description": desc,
            "category": str(meta.get("category") or ""),
            "tags": meta.get("tags") or [],
            "draft": bool(meta.get("draft")) or path.stem.startswith("draft-"),
            "body_html": body_html,
            "summary": _as_list(meta.get("summary")),
            "faq": parse_faq(meta.get("faq")),
            "hook": str(meta.get("hook") or "").strip(),
            "thumb_alt": str(meta.get("thumb_alt") or "").strip(),
            "easy": [tuple(p.strip() for p in x.split("::", 1)) for x in _as_list(meta.get("easy")) if "::" in x],
            "toc": re.findall(r'<h2 id="(sec-\d+)">(.*?)</h2>', body_html),
        })
    items.sort(key=lambda it: (iso_date(it["date"]), it["slug"]), reverse=True)
    return items


def summary_html(items: list) -> str:
    if not items:
        return ""
    lis = "".join("<li>%s</li>" % inline(x) for x in items)
    return ('<section class="tldr" aria-label="Key takeaways">'
            '<p class="tldr-title">Key takeaways</p><ul>%s</ul></section>' % lis)


def hero_html(post: dict, thumb: str | None) -> str:
    """Hook line plus the character chart thumbnail. Only for posts with a `hook`."""
    if not post["hook"]:
        return ""
    figure = ""
    if thumb:
        figure = ('<figure class="post-hero-figure"><img src="%s" alt="%s" width="1200" height="630" '
                  'fetchpriority="high" decoding="async" /></figure>'
                  % (esc(thumb), esc(post["thumb_alt"] or post["title"])))
    return ('<section class="post-hero" aria-label="At a glance"><p class="post-hero-hook">%s</p>%s</section>'
            % (inline(post["hook"]), figure))


def easy_html(items: list) -> str:
    """Plain-English question and answer box under the hero. Frontmatter `easy`: "question :: answer"."""
    if not items:
        return ""
    rows = "".join('<div class="easy-item"><p class="easy-q">%s</p><p class="easy-a">%s</p></div>'
                   % (inline(q), inline(a)) for q, a in items)
    return ('<section class="easy" aria-label="The 30-second version">'
            '<p class="easy-title">The 30-second version</p>%s</section>' % rows)


def toc_html(toc: list, has_faq: bool, opened: bool = True) -> str:
    entries = list(toc)
    if has_faq:
        entries.append(("faq", "Frequently asked questions"))
    if len(entries) < 3:
        return ""
    lis = "".join('<li><a href="#%s">%s</a></li>' % (anchor, label) for anchor, label in entries)
    return ('<details class="toc"%s><summary>Contents</summary>'
            '<nav aria-label="Table of contents"><ol>%s</ol></nav></details>' % (" open" if opened else "", lis))


def faq_html(pairs: list) -> str:
    if not pairs:
        return ""
    items = "".join(
        '<details class="faq-item"><summary>%s</summary><p>%s</p></details>'
        % (inline(q), inline(a)) for q, a in pairs)
    return '<section class="faq"><h2 id="faq">Frequently asked questions</h2>%s</section>' % items


def jsonld_script(data: dict) -> str:
    text = json.dumps(data, ensure_ascii=False).replace("</", "<\\/").replace("}}", "} }")
    return '<script type="application/ld+json">%s</script>' % text


def faq_jsonld(pairs: list) -> str:
    if not pairs:
        return ""
    data = {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [
            {"@type": "Question", "name": html.unescape(plain(inline(q))),
             "acceptedAnswer": {"@type": "Answer", "text": html.unescape(plain(inline(a)))}}
            for q, a in pairs
        ],
    }
    return jsonld_script(data)


def tag_list(tags) -> str:
    if not tags:
        return ""
    if isinstance(tags, str):
        tags = [tags]
    chips = "".join('<span class="chip">%s</span>' % _esc(str(t)) for t in tags)
    return '<div class="chips">%s</div>' % chips


def write(path: Path, content: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def esc(value) -> str:
    return html.escape(str(value), quote=True)


# --------------------------------------------------------------------------
# Page assembly
# --------------------------------------------------------------------------


class Site:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.site = cfg["site"]
        self.links = cfg.get("links", {})
        self.build_cfg = cfg.get("build", {})
        self.base_url = self.site["url"].rstrip("/")
        self.posts = collect("posts")
        self.published = [p for p in self.posts if not p["draft"]]
        self.hubs = [h for h in cfg.get("hubs") or [] if isinstance(h, dict) and h.get("slug")]
        self.pages = collect("pages")
        self.analytics = cfg.get("analytics") or {}

    def analytics_snippet(self) -> str:
        mid = str(self.analytics.get("measurement_id", "")).strip()
        if not re.match(r"^G-[A-Z0-9]{4,}$", mid):
            return ""
        mid = esc(mid)
        return (
            '<script async src="https://www.googletagmanager.com/gtag/js?id=%s"></script>\n'
            '    <script>\n'
            "      window.dataLayer = window.dataLayer || [];\n"
            "      function gtag(){dataLayer.push(arguments);}\n"
            "      gtag('js', new Date());\n"
            "      gtag('config', '%s');\n"
            "    </script>\n    "
        ) % (mid, mid)

    def header(self, active: str = "") -> str:
        nav_items = self.site.get("nav") or self.cfg.get("nav") or []
        links = []
        for item in nav_items:
            if not isinstance(item, dict):
                continue
            key = str(item.get("key") or "")
            href = str(item.get("href") or "")
            label = str(item.get("label") or "")
            if not href or not label:
                continue
            links.append('<a href="%s"%s>%s</a>' % (
                esc(href), ' class="active" aria-current="page"' if key == active else "", esc(label)))
        return partial("site-header", {
            "site_name": esc(self.site["name"]),
            "nav_links": "".join(links),
            "site_tagline": esc(self.site.get("tagline", "")),
            "chart_tool_url": esc(self.links.get("chart_tool", "#")),
        })

    def banner(self) -> str:
        return partial("banner-top", {
            "chart_tool_url": esc(self.links.get("chart_tool", "#")),
            "calendar_url": esc(self.links.get("calendar", "#")),
        })

    def footer(self) -> str:
        return partial("site-footer", {
            "site_name": esc(self.site["name"]),
            "year": datetime.now(KST).year,
            "email": esc(self.site.get("email", "")),
            "chart_tool_url": esc(self.links.get("chart_tool", "#")),
            "calendar_url": esc(self.links.get("calendar", "#")),
            "facebook_url": esc(self.links.get("facebook", "#")),
        })

    def tools_band(self) -> str:
        return partial("tools-band", {
            "chart_tool_url": esc(self.links.get("chart_tool", "#")),
            "calendar_url": esc(self.links.get("calendar", "#")),
            "facebook_url": esc(self.links.get("facebook", "#")),
        })

    def page(self, template: str, ctx: dict, *, title: str, description: str,
             path: str, active: str = "", og_type: str = "website",
             extra_head: str = "", jsonld: str = "",
             og_image: str | None = None,
             og_extra: str = "",
             robots: str = "index,follow,max-image-preview:large,max-snippet:-1") -> str:
        ctx = dict(ctx)
        analytics = self.analytics_snippet()
        if analytics:
            extra_head = analytics + extra_head
        image_url = og_image or "/static/img/og-cover.png"
        if image_url.startswith("/"):
            image_url = self.base_url + image_url
        ctx.update({
            "html_lang": esc(self.site.get("lang", "en")),
            "title": esc(title),
            "meta_description": esc(description),
            "author": esc(self.site.get("author", "")),
            "canonical": esc(self.base_url + path),
            "robots": esc(robots),
            "og_type": og_type,
            "og_locale": esc(self.site.get("locale", "en_US")),
            "og_title": esc(title),
            "og_description": esc(description),
            "og_image": esc(image_url),
            "og_extra": og_extra,
            "site_name": esc(self.site["name"]),
            "theme_color": esc(self.site.get("theme_color", "#16382d")),
            "favicon_href": "/static/img/favicon.svg",
            "css_href": "/static/css/style.css?v=3",
            "js_href": "/static/js/main.js?v=1",
            "header": self.header(active),
            "banner_top": self.banner(),
            "footer": self.footer(),
            "extra_head": extra_head,
            "jsonld": jsonld,
        })
        body = render_template(tpl(template), ctx, template)
        return render_template(tpl("base.html"), {"body": body, **ctx}, "base.html")

    @staticmethod
    def thumb(slug: str):
        rel = "static/img/thumbs/%s.png" % slug
        return ("/" + rel) if (ROOT / rel).exists() else None

    def cards(self, posts: list) -> str:
        if not posts:
            return ""
        out = ['<div class="post-list">']
        for post in posts:
            tags = ""
            if post["tags"]:
                tags = '<div class="chips">%s</div>' % "".join(
                    '<span class="chip">%s</span>' % _esc(str(t)) for t in post["tags"][:3])
            thumb = self.thumb(post["slug"])
            if thumb:
                thumb_html = (
                    '<div class="post-card-thumb"><img src="%s" alt="%s" '
                    'width="1200" height="630" loading="lazy" /></div>'
                    % (esc(thumb), esc(post["title"])))
            else:
                thumb_html = ""
            out.append(partial("post-card", {
                "post_url": "/posts/%s/" % post["slug"],
                "post_thumb": thumb_html,
                "post_category": esc(post["category"]),
                "post_title": esc(post["title"]),
                "post_desc": esc(post["description"]),
                "post_date": esc(fmt_date(post["date"])),
                "post_date_iso": esc(iso_date(post["date"])),
                "post_tags": tags,
            }))
        out.append("</div>")
        return "".join(out)

    def related_posts(self, post: dict, limit: int = 3) -> list:
        mine = {str(t).lower() for t in _as_list(post.get("tags"))}
        scored = []
        for cand in self.published:
            if cand["slug"] == post["slug"]:
                continue
            theirs = {str(t).lower() for t in _as_list(cand.get("tags"))}
            score = len(mine & theirs)
            if cand["category"] and cand["category"] == post["category"]:
                score += 2
            scored.append((score, iso_date(cand["date"]), cand["slug"], cand))
        scored.sort(key=lambda row: (row[0], row[1], row[2]), reverse=True)
        return [row[3] for row in scored[:limit]]

    def related_section(self, post: dict, limit: int = 3) -> str:
        picks = self.related_posts(post, limit=limit)
        if not picks:
            return ""
        cards = []
        for cand in picks:
            thumb = self.thumb(cand["slug"])
            thumb_html = ""
            if thumb:
                thumb_html = (
                    '<div class="related-card-thumb"><img src="%s" alt="%s" '
                    'width="1200" height="630" loading="lazy" /></div>'
                    % (esc(thumb), esc(cand["title"])))
            cards.append(
                '<article class="related-card">'
                '<a class="related-card-link" href="/posts/%s/">'
                '%s'
                '<div class="related-card-body">'
                '<p class="related-card-date"><time datetime="%s">%s</time></p>'
                '<h3 class="related-card-title">%s</h3>'
                '<p class="related-card-desc">%s</p>'
                '</div></a></article>'
                % (esc(cand["slug"]), thumb_html, esc(iso_date(cand["date"])),
                   esc(fmt_date(cand["date"])), esc(cand["title"]), esc(cand["description"])))
        return partial("related-posts", {"related_cards": "".join(cards)})


# --------------------------------------------------------------------------
# Build
# --------------------------------------------------------------------------


def build(site: Site):
    cfg = site.build_cfg
    out_dir = ROOT / cfg.get("out_dir", "dist")
    static_dir = ROOT / cfg.get("static_dir", "static")

    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)

    if static_dir.exists():
        shutil.copytree(static_dir, out_dir / "static")

    posts = site.published
    latest = posts[:6]

    # ---- Home ----------------------------------------------------------
    home_ld = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "WebSite",
                "@id": site.base_url + "/#website",
                "url": site.base_url + "/",
                "name": site.site["name"],
                "description": site.site.get("description", ""),
                "inLanguage": "en-US",
                "publisher": {"@id": site.base_url + "/#organization"},
            },
            {
                "@type": "Organization",
                "@id": site.base_url + "/#organization",
                "name": site.site["name"],
                "url": site.base_url + "/",
                "logo": {
                    "@type": "ImageObject",
                    "url": site.base_url + "/static/img/og-cover.png",
                    "width": 1200,
                    "height": 630,
                },
                "sameAs": [site.links.get("facebook", "")],
                "email": site.site.get("email", ""),
            },
        ],
    }
    home_html = site.page(
        "index.html",
        {
            "latest_cards": site.cards(latest),
            "tools_band": site.tools_band(),
            "site_tagline": esc(site.site.get("tagline", "")),
            "site_description": esc(site.site.get("description", "")),
            "post_count": len(posts),
        },
        title="%s — %s" % (site.site["name"], site.site.get("tagline", "")),
        description=site.site.get("description", ""),
        path="/",
        active="home",
        extra_head=jsonld_script(home_ld),
    )
    write(out_dir / "index.html", home_html)

    # ---- Posts ---------------------------------------------------------
    for idx, post in enumerate(posts):
        newer = posts[idx - 1] if idx > 0 else None
        older = posts[idx + 1] if idx + 1 < len(posts) else None
        prev_next = []
        if newer:
            prev_next.append('<a class="pn-next" href="/posts/%s/"><span>Newer analysis</span><strong>%s</strong></a>'
                             % (newer["slug"], esc(newer["title"])))
        if older:
            prev_next.append('<a class="pn-prev" href="/posts/%s/"><span>Older analysis</span><strong>%s</strong></a>'
                             % (older["slug"], esc(older["title"])))
        thumb = site.thumb(post["slug"])
        og_image = (site.base_url + thumb) if thumb else None
        image_url = og_image or (site.base_url + "/static/img/og-cover.png")
        post_url = site.base_url + "/posts/%s/" % post["slug"]
        published = iso_date(post["date"])
        modified = iso_date(post["updated"] or post["date"])
        post_tags = _as_list(post["tags"])
        article_ld = {
            "@context": "https://schema.org",
            "@type": "Article",
            "@id": post_url + "#article",
            "url": post_url,
            "headline": post["title"],
            "description": post["description"],
            "datePublished": published,
            "dateModified": modified,
            "author": {
                "@type": "Person",
                "name": site.site.get("author", ""),
                "url": site.base_url + "/about/",
            },
            "publisher": {
                "@type": "Organization",
                "name": site.site["name"],
                "url": site.base_url + "/",
                "logo": {
                    "@type": "ImageObject",
                    "url": site.base_url + "/static/img/og-cover.png",
                    "width": 1200,
                    "height": 630,
                },
            },
            "image": [{
                "@type": "ImageObject",
                "url": image_url,
                "width": 1200,
                "height": 630,
            }],
            "mainEntityOfPage": {"@type": "WebPage", "@id": post_url},
            "inLanguage": "en-US",
            "articleSection": post["category"] or "Analysis",
            "keywords": ", ".join(str(t) for t in post_tags),
            "isPartOf": {"@type": "Blog", "name": site.site["name"], "url": site.base_url + "/"},
        }
        breadcrumb_ld = {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "Home", "item": site.base_url + "/"},
                {"@type": "ListItem", "position": 2, "name": "Analysis", "item": site.base_url + "/posts/"},
                {"@type": "ListItem", "position": 3, "name": post["title"], "item": post_url},
            ],
        }
        article_meta_lines = [
            '<meta property="article:published_time" content="%s" />' % published,
            '<meta property="article:modified_time" content="%s" />' % modified,
            '<meta property="article:section" content="%s" />' % esc(post["category"] or "Analysis"),
        ] + ['<meta property="article:tag" content="%s" />' % esc(str(t)) for t in post_tags]
        # Easy layout: hook and chart, plain answers, then steps that get more detailed.
        easy = easy_html(post["easy"])
        lede = '<p class="post-lede">%s</p>%s' % (esc(post["description"]), tag_list(post["tags"]))
        body, summary = post["body_html"], summary_html(post["summary"])
        if easy:
            mark = '<p class="level">'
            cut = body.find(mark, body.find(mark) + 1)
            if cut > 0:
                body, summary = body[:cut] + summary + body[cut:], ""
            body, lede = body + lede, ""
        page_html = site.page(
            "post.html",
            {
                "post_hero": hero_html(post, thumb),
                "post_lede_block": lede,
                "post_easy": easy,
                "post_title": esc(post["title"]),
                "post_category": esc(post["category"] or "Analysis"),
                "post_date": esc(fmt_date(post["date"])),
                "post_date_iso": esc(published),
                "post_updated": ("Updated " + esc(fmt_date(post["updated"]))) if post["updated"] else "",
                "post_summary": summary,
                "post_toc": toc_html(post["toc"], bool(post["faq"]), opened=not easy),
                "post_body": body,
                "post_faq": faq_html(post["faq"]),
                "prev_next": ('<nav class="post-nav">%s</nav>' % "".join(prev_next)) if prev_next else "",
                "related_posts": site.related_section(post),
                "chart_tool_url": esc(site.links.get("chart_tool", "#")),
                "calendar_url": esc(site.links.get("calendar", "#")),
            },
            title="%s | %s" % (post["title"], site.site["name"]),
            description=post["description"],
            path="/posts/%s/" % post["slug"],
            active="posts",
            og_type="article",
            og_image=og_image,
            og_extra="\n    ".join(article_meta_lines),
            extra_head=jsonld_script(article_ld) + jsonld_script(breadcrumb_ld) + faq_jsonld(post["faq"]),
        )
        write(out_dir / "posts" / post["slug"] / "index.html", page_html)

    # ---- Posts list ----------------------------------------------------
    if posts:
        by_year: dict = {}
        for post in posts:
            by_year.setdefault(iso_date(post["date"])[:4], []).append(post)
        groups = []
        for year in sorted(by_year, reverse=True):
            items_html = "".join(
                '<li><a href="/posts/%s/">%s</a><time datetime="%s">%s</time></li>'
                % (p["slug"], esc(p["title"]), iso_date(p["date"]), esc(fmt_date(p["date"])))
                for p in by_year[year])
            groups.append('<section class="archive-year"><h2>%s</h2><ul>%s</ul></section>' % (year, items_html))
        list_body = "".join(groups)
    else:
        list_body = ('<div class="empty-state"><strong>Nothing published yet</strong>'
                     '<p>New research will show up here as soon as it goes live.</p></div>')
    write(out_dir / "posts" / "index.html", site.page(
        "list.html",
        {"list_body": list_body},
        title="All Research | %s" % site.site["name"],
        description="Every MoneyCal US post, newest first: Korean stock analysis from Seoul, guides to investing in Korea, US breakout setups, and macro liquidity.",
        path="/posts/",
        active="posts",
    ))

    # ---- Section hubs (Korean Stocks / US Stocks / Guides) -------------
    for hub in site.hubs:
        cats = {str(c) for c in hub.get("categories") or []}
        hub_posts = [p for p in posts if p["category"] in cats]
        if hub_posts:
            hub_body = site.cards(hub_posts)
        else:
            hub_body = ('<div class="empty-state"><strong>Coming soon</strong><p>%s</p>'
                        '<p><a href="%s" target="_blank" rel="noopener">Open the Chart Tool</a></p></div>'
                        % (esc(hub.get("empty", "")), esc(site.links.get("chart_tool_kr") or site.links.get("chart_tool", "#"))))
        write(out_dir / hub["slug"] / "index.html", site.page(
            "hub.html",
            {
                "hub_kicker": esc(hub.get("kicker", "")),
                "hub_title": esc(hub.get("title", "")),
                "hub_intro": esc(hub.get("intro", "")),
                "hub_body": hub_body,
                "tools_band": site.tools_band(),
            },
            title="%s | %s" % (hub.get("meta_title") or hub.get("title", ""), site.site["name"]),
            description=hub.get("description", ""),
            path="/%s/" % hub["slug"],
            active=hub.get("key", hub["slug"]),
        ))

    # ---- Static pages --------------------------------------------------
    for page_item in site.pages:
        write(out_dir / page_item["slug"] / "index.html", site.page(
            "page.html",
            {
                "page_title": esc(page_item["title"]),
                "page_body": page_item["body_html"],
                "page_date": esc(fmt_date(page_item["updated"] or page_item["date"])),
            },
            title=(page_item["title"] if site.site["name"] in page_item["title"] else "%s | %s" % (page_item["title"], site.site["name"])),
            description=page_item["description"],
            path="/%s/" % page_item["slug"],
            active=page_item["slug"],
        ))

    # ---- 404 ----------------------------------------------------------
    write(out_dir / "404.html", site.page(
        "404.html",
        {"home_url": "/"},
        title="Page not found | %s" % site.site["name"],
        description="The page you requested does not exist.",
        path="/404.html",
        robots="noindex,follow",
    ))

    # ---- RSS ----------------------------------------------------------
    items = "".join(
        "<item><title>%s</title><link>%s/posts/%s/</link><guid isPermaLink=\"true\">%s/posts/%s/</guid>"
        "<pubDate>%s</pubDate><description>%s</description></item>" % (
            esc(p["title"]), site.base_url, p["slug"], site.base_url, p["slug"],
            rfc822(p["date"]), esc(p["description"]))
        for p in posts[:20])
    rss = ('<?xml version="1.0" encoding="UTF-8"?>\n'
           '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>'
           '<title>%s</title><link>%s/</link><description>%s</description>'
           '<language>en-us</language><lastBuildDate>%s</lastBuildDate>'
           '<atom:link href="%s/rss.xml" rel="self" type="application/rss+xml"/>%s'
           '</channel></rss>' % (
               esc(site.site["name"]), site.base_url, esc(site.site.get("description", "")),
               rfc822(datetime.now(KST).strftime("%Y-%m-%d")), site.base_url, items))
    write(out_dir / "rss.xml", rss)

    # ---- sitemap / robots ---------------------------------------------
    today = datetime.now(KST).strftime("%Y-%m-%d")
    urls = [(site.base_url + "/", today, "1.0")]
    urls.append((site.base_url + "/posts/", today, "0.8"))
    for hub in site.hubs:
        urls.append((site.base_url + "/%s/" % hub["slug"], today, "0.8"))
    for p in site.pages:
        urls.append((site.base_url + "/%s/" % p["slug"], iso_date(p["updated"] or p["date"] or today), "0.6"))
    for p in posts:
        urls.append((site.base_url + "/posts/%s/" % p["slug"], iso_date(p["updated"] or p["date"]), "0.9"))
    body = "".join(
        "<url><loc>%s</loc><lastmod>%s</lastmod><priority>%s</priority></url>" % u for u in urls)
    write(out_dir / "sitemap.xml",
          '<?xml version="1.0" encoding="UTF-8"?>\n'
          '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">%s</urlset>' % body)
    write(out_dir / "robots.txt",
          "User-agent: *\nAllow: /\n\nSitemap: %s/sitemap.xml\n" % site.base_url)

    # ---- Cloudflare Pages headers -------------------------------------
    write(out_dir / "_headers", (
        "/*\n"
        "  X-Content-Type-Options: nosniff\n"
        "  Referrer-Policy: strict-origin-when-cross-origin\n"
        "  X-Frame-Options: SAMEORIGIN\n"
        "\n"
        "/static/*\n"
        "  Cache-Control: public, max-age=86400\n"
        "\n"
        "/rss.xml\n"
        "  Content-Type: application/rss+xml; charset=utf-8\n"
    ))

    print("built %d posts, %d pages -> %s" % (len(posts), len(site.pages),
                                               out_dir.relative_to(ROOT)))


def main():
    if "--clean" in sys.argv and (ROOT / "dist").exists():
        shutil.rmtree(ROOT / "dist")
    site = Site(load_config())
    build(site)


if __name__ == "__main__":
    main()
