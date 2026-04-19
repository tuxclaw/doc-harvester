# Manifest Schema (`sources.yaml`)

## Top-level

```yaml
sources:
  - name: <slug>
    language: <lang>
    bucket: <bucket-id>
    tier: <1|2|3>
    method: <fetch-method>
    url: <url>
    dest: <path>
    # optional
    extract: <archive-format>
    command: <shell-command>
    component: <rustup-component>
    note: <human-readable-note>
    reason: <skip-justification>
    optional: <bool>
```

## Required fields

- `name` — unique slug. Used as logging handle and default dest suffix.
- `language` — language/tech grouping. Used for filtering and reporting.
- `bucket` — one of `1-api`, `2-spa-repo`, `2-spa-bundle`, `2-spa-render`,
  `3-protected`, `4-portal`, `5-static`. See `buckets.md`.
- `method` — one of `git`, `wget`, `curl`, `rustup`, `shell`, `playwright`,
  `skip`. Must match the bucket's expected tool.

## Conditionally required

- `url` — required unless `method: skip` or `method: shell` without a
  remote target.
- `dest` — required unless `method: skip`. Always relative to the output
  root passed to `fetch.py`.
- `tier` — required unless `method: skip`. Determines top-level directory:
  - `1` → `tier1-git/`
  - `2` → `tier2-bundles/`
  - `3` → `tier3-generated/`
- `reason` — required when `method: skip`. Explains why the source is
  skipped and points at the real alternative.

## Method-specific fields

| Method | Required | Notes |
|---|---|---|
| `git` | `url` | Fetcher runs `git clone --depth 1 <url> <dest>`. |
| `wget` | `url` | Fetcher runs wget with the polite-mirror flag set. |
| `curl` | `url` | Supports `extract: zip\|tar.gz\|tar.xz\|tar.bz2\|gz`. |
| `rustup` | `component` | Runs `rustup component add <component>`. |
| `shell` | `command` | Runs command; `$DEST` is expanded to the `dest` path. |
| `playwright` | `url` | Plus optional `url_list: [...]` for multi-page scrapes. |
| `skip` | `reason` | Documentation-only entry. Never fetched. |

## Examples

### git
```yaml
- name: typescript-deep-dive
  language: typescript
  bucket: 2-spa-repo
  tier: 1
  method: git
  url: https://github.com/basarat/typescript-book
  dest: tier1-git/typescript-book
```

### curl with extract
```yaml
- name: cppreference
  language: cpp
  bucket: 3-protected
  tier: 2
  method: curl
  url: https://github.com/PeterFeicht/cppreference-doc/releases/latest/download/html-book.tar.xz
  dest: tier2-bundles/cppreference-html-book
  extract: tar.xz
```

### rustup
```yaml
- name: rust-std
  language: rust
  bucket: 1-api
  tier: 3
  method: rustup
  component: rust-docs
  dest: tier3-generated/rust-std
```

### shell
```yaml
- name: go-stdlib
  language: go
  bucket: 1-api
  tier: 3
  method: shell
  command: |
    for pkg in fmt net/http encoding/json io os context sync errors; do
      go doc -all "$pkg" > "$DEST/${pkg//\//_}.txt"
    done
  dest: tier3-generated/go-stdlib
```

### skip
```yaml
- name: java-docs-portal
  language: java
  bucket: 4-portal
  method: skip
  reason: Portal page. Real content in java-se-api bundle and java-tutorial.
  url: https://docs.oracle.com/en/java/
```

## Validation rules

The fetcher validates before running:

1. Every entry has `name`, `language`, `bucket`, `method`.
2. `name` is unique across all entries.
3. `bucket` value is in the allowed set.
4. `method` is compatible with `bucket` (e.g. `1-api` allows
   `rustup`/`shell`/`curl`, not `git`).
5. Non-skip entries have `dest` and `tier`.
6. `skip` entries have `reason`.
7. Multiple entries pointing to the same `dest` are flagged for dedup.

Validation-only pass: `fetch.py --dry-run --validate-only`.
