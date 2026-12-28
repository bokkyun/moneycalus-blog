# MoneyCal US — moneycalus.com

English research blog: **Korean stocks, explained from Seoul.** Plus US breakout setups, MoneyCal signals, and the Chart Tool.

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

## Stock post layout (from 2026-12-28)

Easy at the top, more detailed further down, built around the chart.

1. Frontmatter `hook` (one curious line), `thumb_alt`, and `easy` (four `question :: answer` lines: what it does, why people watch it, where the price is now, the catch).
2. Character chart thumbnail: add the slug to `scripts/heroes.json`, then run `python scripts/gen_hero.py <slug>` (writes `static/img/thumbs/<slug>.png`).
3. Body in three steps, each opened by `<p class="level"><b>Step 1</b> Start with the chart</p>`: chart and signals, then price and results, then the deeper material. The key takeaways box is placed before step 2 automatically.
4. If the stock has not broken out yet, say "watch zone" and "no entry signal yet", never "pullback zone".

Posts without `hook` and `easy` keep the old layout.

## Links

- Chart Tool: https://moneycalai.com/chart-tool?lang=en
- Earnings & Signal Calendar: https://moneycalai.com/?lang=en
- Facebook Page: https://www.facebook.com/moneycalai.en

*Not financial advice. For informational and educational purposes only.*
