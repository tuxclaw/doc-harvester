# Anti-patterns

Common failure modes and what to do instead.

## "wget says it downloaded 500 files but the agent can't find anything"

**Symptom:** wget's recursive mirror succeeded, but the agent queries
return empty or only navigation chrome.

**Cause:** You scraped an SPA. Every "page" is the same bootstrap HTML
with different URLs. The actual content is in JavaScript bundles.

**Fix:** Check if the site has a source repo. If yes, reclassify as
`2-spa-repo` and `git clone` it. If no, reclassify as `2-spa-render`
and use Playwright.

## "Fetcher works, but I only got chapter 1 of the book"

**Symptom:** Multi-chapter docs site returns a single page of content.

**Cause:** The site uses client-side routing — the URL in the nav sidebar
changes without a page reload. wget/curl only sees the initial route.

**Fix:** Same as above. Find the repo. Examples:
- GitBook sites → look for `github.com/<author>/<book-name>`
- Docusaurus sites → look in the repo footer for "Edit this page"
- VitePress/VuePress sites → ditto

## "Got a 403 / Cloudflare page"

**Symptom:** `curl` returns an HTML challenge page.

**Wrong fix:** Rotate user agents. Use a residential proxy. Run a
headless browser with stealth plugins.

**Right fix:** Check for an official offline archive. Bot-protected doc
sites almost always publish one. For cppreference it's the
`cppreference-doc` GitHub releases. For others, search
"`<site> offline download`" or look for a `/download/` path.

## "The API reference pages are all 404s or empty overviews"

**Symptom:** Scraping `doc.rust-lang.org/std/` or
`docs.oracle.com/en/java/javase/21/docs/api/` returns only an overview
page or directory listing, not individual class/function pages.

**Cause:** These pages are auto-generated per-request from source-code
metadata. They may not exist as static files at all.

**Fix:** Generate locally from the toolchain. See `buckets.md` §1-api
for per-language commands. Local generation gives you the exact version
matching your installed toolchain, which is actually more useful than
the public site.

## "I added Kotlin to my manifest but only got the homepage"

**Symptom:** Fetching `kotlinlang.org/docs/home.html` returns a page
with a sidebar of topics but none of their content.

**Cause:** Portal page (bucket 4). The URL is a link hub, not content.

**Fix:** Replace with a `git clone` of `github.com/JetBrains/kotlin-web-site`.
Mark the portal entry `method: skip` with a `reason` pointing at the repo.
Do not fetch the portal URL.

## "I'm cloning 15 repos but they all overlap"

**Symptom:** You cloned separate repos for MDN JavaScript, MDN HTML, and
MDN CSS, and they're all the same `mdn/content` repo.

**Fix:** Dedupe by `dest`. Let multiple manifest entries point at the
same destination — the fetcher should clone once and filter by path at
query time. Same pattern applies to:
- `mdn/content` covers JS, HTML, CSS, Web APIs
- `microsoft/TypeScript-Website` covers handbook, tsconfig, dos-and-donts
- `dotnet/docs` covers all C# / .NET docs
- `google/styleguide` covers all Google per-language style guides

## "The manifest version pin is stale"

**Symptom:** Manifest points at `openjdk-21.0.2_doc-all.zip` but
JDK 22 has shipped and `21.0.2` is no longer at that URL.

**Fix:** Version-pinned URLs (JDK Javadoc, Python docs archive,
PostgreSQL per-version docs, MySQL refman) need quarterly human review.
Track them in a `needs-review.md` or flag them with `review_cadence: quarterly`
in the manifest. Don't auto-bump — new JDK versions sometimes change URL
schemes.

## "Playwright worked in dev, fails in the container"

**Symptom:** Your `2-spa-render` entry works locally but fails in
headless container execution.

**Cause:** Playwright needs its browser binaries installed separately
from the pip/npm package, and needs specific system libraries.

**Fix:** In the container setup:
```bash
pip install playwright
playwright install --with-deps chromium
```
The `--with-deps` flag pulls in the required system libraries.
Alternatively use `mcr.microsoft.com/playwright/python` as the base image.

## "Re-running the fetcher re-downloads everything"

**Symptom:** Each run takes hours because every source re-fetches.

**Fix:** The fetcher should skip sources whose `dest` already exists
unless `--refresh` is passed. For `git` method, use `git pull` instead
of re-cloning. For `curl`, check archive modification time or content-length
against the local file before re-downloading.

## "I can't tell which sources failed"

**Symptom:** After a long run, you have some empty directories and
don't know which ones to retry.

**Fix:** The fetcher writes a `docs/_status.json` with per-source
success/failure, timestamp, byte count, and error message if any.
Retry failed sources with `fetch.py --retry-failed`.
