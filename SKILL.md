---
name: doc-harvester
description: Build and maintain a complete offline programming-documentation library for coding agents. Classifies every documentation source into one of seven acquisition buckets (auto-generated API, SPA-with-repo, SPA-with-bundle, SPA-render, bot-protected, portal, static-HTML) and fetches each with the right tool — git clone, offline archive, local doc generator, wget mirror, or headless browser. Use when the user asks to harvest, scrape, mirror, download, or refresh programming-language docs, build an offline docs library for an agent, add a new doc source to an existing library, or diagnose why a doc fetch is returning only portal pages or first-chapter content.
version: 1.0.0
metadata:
  openclaw:
    requires:
      bins:
        - git
        - curl
        - wget
      anyBins:
        - python3
        - python
    os:
      - linux
      - darwin
---

# doc-harvester

Build offline programming-documentation libraries without losing 25% of the
content to bad fetch strategies.

## When to use

Trigger on any of:
- "harvest docs", "mirror docs", "offline docs", "scrape the X docs"
- "build a docs library for my agent"
- "add Y language to my docs library"
- user reports partial fetches: portal pages only, one chapter of a book,
  blocked by Cloudflare, or API references showing only an overview page

## Core rule

**Scraping rendered HTML is a last resort.** Classify every source into a
bucket first, then use the matching method. Buckets in priority order:

| Bucket | Signal | Right tool |
|---|---|---|
| 1-api | Rust std, Javadoc, godoc, RDoc | Local doc generator |
| 2-spa-repo | TS Deep Dive, Swift Book, Kotlin docs | `git clone --depth 1` |
| 2-spa-bundle | PHP manual, Python docs, PostgreSQL | Publisher's offline archive |
| 2-spa-render | No repo, no bundle, SPA routing | Playwright (last resort) |
| 3-protected | cppreference (Cloudflare) | Official offline archive |
| 4-portal | Hub pages with only outbound links | `skip` — resolve to real source |
| 5-static | PEPs, Effective Go, style guides | `wget --mirror` |

Full bucket rationale and examples: `references/buckets.md`.

## Workflow

**1. Read the manifest.** `sources.yaml` lists every source with its bucket,
method, URL, and destination. Never fetch a source that isn't in the manifest
— add it first.

**2. Run the fetcher.**
```bash
python3 scripts/fetch.py --manifest sources.yaml --out ./docs
```
Flags:
- `--only <name>` — fetch one source
- `--bucket <id>` — fetch all sources in one bucket (e.g. `2-spa-repo`)
- `--dry-run` — print what would run, fetch nothing
- `--refresh` — re-fetch even if destination exists

**3. Verify output.** Run `scripts/verify.py` to check every populated
directory contains real content (not just landing pages or SPA shells):
```bash
python3 scripts/verify.py --out ./docs
```

**4. Adding a new source.** Classify first, then append to `sources.yaml`.
Classification guide: `references/buckets.md`. Schema reference:
`references/manifest-schema.md`.

## Output layout

```
docs/
├── tier1-git/         # cloned markdown repos — refresh with git pull
├── tier2-bundles/     # downloaded archives — refresh on publisher release
└── tier3-generated/   # locally generated — refresh with toolchain
```

## Rules

- **Never** retry a failed scrape with rotating user agents or proxies. A
  block is the site telling you to use its offline bundle.
- **Never** scrape API references. Generate them locally from the toolchain.
- **Never** store raw rendered HTML when markdown source exists in a repo —
  repo markdown is ~10× smaller and has no chrome.
- **Never** treat portal pages as fetch targets. Resolve outbound links,
  classify each, fetch those.
- Before adding a new entry to `sources.yaml`, check if an existing entry's
  repo already covers it (e.g. the MDN repo covers HTML, CSS, and JS).

## Files

- `sources.yaml` — the manifest. ~110 entries across ~40 languages.
- `scripts/fetch.py` — dispatches on method (git/curl/wget/rustup/shell/playwright/skip).
- `scripts/verify.py` — sanity-checks fetched content.
- `references/buckets.md` — full classification guide with examples.
- `references/manifest-schema.md` — YAML schema reference.
- `references/anti-patterns.md` — common failure modes and what to do instead.
