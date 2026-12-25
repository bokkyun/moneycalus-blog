# MoneyCal US — moneycalus.com

English research blog: **Korean stocks, explained by a Korean.** Plus US breakout setups, MoneyCal signals, and the Chart Tool.

Static HTML site built with the Python standard library and deployed on Cloudflare Pages
(project `moneycalus-blog`, custom domain `moneycalus.com`).

## Structure

- `posts/*.md` — articles (frontmatter: title, slug, date, updated, category, description, tags, summary, faq, draft)
- `pages/*.md` — static pages (`about`, `privacy`)
- `templates/` — base / index / post / list / page / 404 + partials
- `static/` — CSS, JS, images (`img/og-cover.png`, `img/thumbs/<slug>.png`)
- `scripts/gen_images.py` — regenerates the OG cover and post thumbnails (Pillow)
- `dist/` — built output (committed; Cloudflare Pages serves this folder directly)

## Build & check

```bash
python3 scripts/gen_images.py   # optional: regenerate images
python3 build.py                # rebuild dist/
python3 check.py                # verify no Hangul, links, metadata, JSON-LD, sitemap
```

## Publishing a new post

1. Add `posts/YYYY-MM-DD-<slug>.md` with frontmatter.
2. Optionally add a thumbnail entry in `scripts/gen_images.py` and run it.
3. Run `python3 build.py && python3 check.py`.
4. Commit and push `main` — Cloudflare Pages deploys automatically (build command empty, output directory `dist`).

## Links

- Chart Tool: https://moneycalai.com/chart-tool?lang=en
- Earnings & Signal Calendar: https://moneycalai.com/?lang=en
- Facebook Page: https://www.facebook.com/moneycalai.en

*Not financial advice. For informational and educational purposes only.*
