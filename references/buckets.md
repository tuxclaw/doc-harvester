# Bucket Classification Guide

Every doc source falls into exactly one bucket. Classify before fetching.

## 1-api — Auto-generated API references

**Signal:** URL renders from source-code metadata (docstrings, Javadoc,
rustdoc comments). Pages are built per-request.

**Examples:**
- `doc.rust-lang.org/std/`
- `docs.oracle.com/en/java/javase/21/docs/api/`
- `pkg.go.dev/std`
- `docs.ruby-lang.org/en/master/`

**Why scraping fails:** No static pages exist. Every URL is a live render.

**Fix — generate locally:**

| Language | Command |
|---|---|
| Rust | `rustup component add rust-docs` |
| Java | Download JDK `_doc-all.zip` bundle |
| Go | `go doc -all <pkg>` per package |
| Ruby | `rdoc --all` against Ruby source checkout |
| Python | Included in `python-*-docs-html.tar.bz2` archive |

## 2-spa-repo — SPAs with source repos

**Signal:** Client-side JavaScript routing. `curl <url>` returns bootstrap
HTML only. But the content lives in a public repo as markdown.

**Examples:**
- `basarat.gitbook.io/typescript/` → github.com/basarat/typescript-book
- `docs.swift.org/swift-book/` → github.com/swiftlang/swift-book
- `kotlinlang.org/docs/` → github.com/JetBrains/kotlin-web-site
- `svelte.dev/docs` → github.com/sveltejs/svelte

**Fix:** `git clone --depth 1 <repo>`. Markdown is smaller and cleaner
than scraped HTML.

**How to find the repo:** Look in the site's footer for "Edit this page"
or "View source" links. Most doc sites link to their source.

## 2-spa-bundle — SPAs with offline bundles

**Signal:** SPA, but publisher ships a downloadable archive of the full
docs. Usually advertised on a "download docs" or "offline" page.

**Examples:**
- PHP — `php_manual_en.html.gz` (entire manual, one file, ~20MB)
- Python — `python-3.13-docs-html.tar.bz2`
- PostgreSQL — per-version PDF and HTML tarballs
- MySQL — `refman-8.0-en.html-chapter.tar.gz`

**Fix:** `curl -LO <bundle-url>` then extract. Strictly better than
scraping — it's the canonical form the publisher recommends.

## 2-spa-render — SPAs with no repo, no bundle

**Signal:** SPA routing, no public source repo, no offline archive.
Rare for major languages. More common for company docs and closed-source
products.

**Fix (last resort):** Playwright headless browser.

```python
from playwright.async_api import async_playwright
async with async_playwright() as p:
    browser = await p.chromium.launch()
    page = await browser.new_page()
    await page.goto(url, wait_until="networkidle")
    html = await page.content()
```

Log every URL visited so you can resume after failures.

## 3-protected — Bot-protected sites

**Signal:** `curl` returns a Cloudflare challenge, 403, or JS-check page.

**Canonical example:** cppreference.com (Cloudflare-protected).

**Fix:** Use the official offline archive — bot-protected sites almost
always publish one specifically so scrapers don't hammer them.

- cppreference → `github.com/PeterFeicht/cppreference-doc/releases`

**Anti-pattern:** Rotating user agents, residential proxies, headless
browsers with evasion plugins. Don't. If a site blocks you, it's telling
you to use its archive instead.

## 4-portal — Portal / hub pages

**Signal:** The URL is a page of links with minimal content of its own.
Scraping returns a nav skeleton.

**Examples:**
- `isocpp.org/` — links to cppreference, GitHub, news
- `kotlinlang.org/docs/home.html` — links to individual topic pages
- `swift.org/documentation/` — links to swift-book, API guidelines, blog
- `go.dev/doc/` — links to spec, tour, effective-go

**Fix:** `method: skip` in the manifest, with a `reason` field pointing
at the real sources. Do not fetch the portal URL. Resolve its outbound
links, classify each, add them as separate manifest entries.

## 5-static — Static HTML / plain markdown

**Signal:** `curl <url>` returns complete rendered content with no
JavaScript required for navigation.

**Examples:**
- `peps.python.org/pep-0008/`
- `go.dev/doc/effective_go`
- `google.github.io/styleguide/*`
- `sqlstyle.guide`

**Fix:** `wget --mirror` with polite rate limits:

```bash
wget --recursive --level=2 --no-parent --page-requisites \
     --convert-links --adjust-extension \
     --wait=1 --random-wait -e robots=off \
     -P <dest> <url>
```

This is the only bucket where traditional scraping is correct.

## Decision tree

Walk this in order for any new source:

1. GitHub/GitLab repo exists? → **2-spa-repo** (clone it)
2. Publisher ships an offline bundle? → **2-spa-bundle** (download it)
3. Auto-generated API reference? → **1-api** (generate locally)
4. Covered by devdocs.io? → Generate via devdocs (special case of 1-api)
5. Static HTML? → **5-static** (wget mirror)
6. SPA, no repo, no bundle? → **2-spa-render** (Playwright)
7. Bot-protected, no archive? → Flag as unreachable. Don't bypass.
8. Portal page? → **4-portal** (skip, resolve links instead)
