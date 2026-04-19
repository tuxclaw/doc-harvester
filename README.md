# doc-harvester

An OpenClaw skill for building and maintaining complete offline
programming-documentation libraries.

## What this solves

Naive scraping of modern doc sites silently loses ~25% of content:
auto-generated API refs return overview pages only, SPA sites return
bootstrap HTML for every URL, Cloudflare-protected sites return challenge
pages, and portal pages return link hubs with no real content.

This skill classifies each documentation source into one of seven buckets
and fetches each with the right tool.

## What is included

`sources.yaml` ships with **121 pre-configured sources across ~40 languages**, ready to uncomment and fetch:

| Category | Languages |
|----------|----------|
| Systems | Rust, C, C++, Zig, Nim |
| Web | JavaScript, TypeScript, HTML/CSS, Svelte, Dart, Flutter |
| Backend | Python, Java, Go, C#, PHP, Ruby, Elixir, Clojure |
| JVM/FP | Kotlin, Scala, Clojure, OCaml, Haskell, Julia |
| Mobile | Swift, Kotlin, Dart/Flutter |
| Shell | Bash, Zsh, Fish, PowerShell |
| Data | SQL (PostgreSQL, MySQL, SQLite, T-SQL), R |
| Infra | Docker, Terraform, CMake, Nix |
| Specs | GraphQL, Protobuf, OpenAPI, JSON Schema, TOML, YAML |
| Cross-cutting | MDN, Google Style Guides, Awesome Lists |

Uncomment what you need, leave the rest. Every source is pre-classified into the right bucket.


## Skill layout

```
doc-harvester/
├── SKILL.md                  # entry point; agent instructions
├── sources.yaml              # manifest: 121 sources across ~40 languages
├── scripts/
│   ├── fetch.py              # dispatches git/wget/curl/rustup/shell/playwright
│   └── verify.py             # sanity-checks fetched content
└── references/
    ├── buckets.md            # bucket classification guide
    ├── manifest-schema.md    # YAML schema reference
    └── anti-patterns.md      # common failure modes
```

## Quick start

```bash
# validate the manifest
python3 scripts/fetch.py --manifest sources.yaml --validate-only

# fetch everything to ./docs
python3 scripts/fetch.py --manifest sources.yaml --out ./docs

# fetch one bucket
python3 scripts/fetch.py --manifest sources.yaml --out ./docs --bucket 2-spa-repo

# verify results
python3 scripts/verify.py --out ./docs
```

## Requirements

Declared in `SKILL.md` frontmatter. Minimum:
- `git`, `curl`, `wget` on PATH
- `python3` with `pyyaml` (`pip install pyyaml`)

Optional, enables more buckets:
- `rustup` — for Rust stdlib docs (bucket 1-api)
- `go` — for Go stdlib docs (bucket 1-api)
- `rdoc` Ruby gem — for Ruby core API (bucket 1-api)
- `playwright` with `chromium` installed — for SPAs with no repo (bucket 2-spa-render)

## Portable runtime

The skill has no hard dependency on the OpenClaw runtime or on any
specific container. It runs anywhere with Python 3.8+, git, curl, and
wget. Copy the folder into `~/.openclaw/skills/`, a workspace
`skills/` directory, or execute the scripts directly.

## Output

After a successful run:

```
docs/
├── _status.json              # per-source fetch result with timestamps
├── tier1-git/                # cloned markdown repos
├── tier2-bundles/            # downloaded archives
└── tier3-generated/          # locally generated docs
```

`_status.json` supports `--retry-failed` to re-run only sources that
failed in the last pass.

## Adding a new source

1. Read `references/buckets.md` to classify the source.
2. Append a new entry to `sources.yaml` matching the schema in
   `references/manifest-schema.md`.
3. Validate: `fetch.py --validate-only`.
4. Dry-run the single source: `fetch.py --only <name> --dry-run`.
5. Fetch it: `fetch.py --only <name>`.
