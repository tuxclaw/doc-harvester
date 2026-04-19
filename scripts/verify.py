#!/usr/bin/env python3
"""
doc-harvester verifier

Sanity-checks the output of fetch.py. Flags directories that look like
scraping failures — landing pages only, SPA shells, or suspiciously small
content.

Usage:
    verify.py --out ./docs
    verify.py --out ./docs --min-bytes 10000
"""

import argparse
import json
import sys
from pathlib import Path

# Heuristics for "this looks like an SPA bootstrap, not real content"
SPA_TELLS = [
    b'<div id="root"></div>',
    b'<div id="app"></div>',
    b'<div id="__next"',
    b"window.__INITIAL_STATE__",
    b"window.__NUXT__",
    b"data-reactroot",
]

# Heuristics for "this is a Cloudflare / bot challenge page"
BLOCKED_TELLS = [
    b"Checking your browser",
    b"cloudflare",
    b"cf-browser-verification",
    b"Access denied",
    b"Attention Required!",
]


def dir_bytes(p):
    total = 0
    n_files = 0
    for f in p.rglob("*"):
        if f.is_file():
            try:
                total += f.stat().st_size
                n_files += 1
            except OSError:
                pass
    return total, n_files


def has_real_content(p):
    """Heuristic: look for substantive text in at least one file."""
    for f in p.rglob("*"):
        if not f.is_file():
            continue
        if f.suffix.lower() not in (".html", ".md", ".rst", ".txt", ".adoc"):
            continue
        try:
            size = f.stat().st_size
        except OSError:
            continue
        if size > 5000:
            return True
    return False


def check_spa_shell(p):
    """Return True if the content looks like nothing but SPA bootstrap HTML."""
    html_files = list(p.rglob("*.html"))
    if not html_files:
        return False
    shell_count = 0
    for f in html_files[:20]:  # sample
        try:
            with open(f, "rb") as fh:
                content = fh.read(10000)
            if any(tell in content for tell in SPA_TELLS) and len(content) < 5000:
                shell_count += 1
        except OSError:
            continue
    return shell_count >= len(html_files[:20]) * 0.8 and len(html_files) > 0


def check_blocked(p):
    """Return True if any file looks like a bot-challenge response."""
    for f in list(p.rglob("*.html"))[:20]:
        try:
            with open(f, "rb") as fh:
                content = fh.read(5000)
            if any(tell in content for tell in BLOCKED_TELLS):
                return True
        except OSError:
            continue
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="./docs", help="output root directory")
    ap.add_argument("--min-bytes", type=int, default=10000,
                    help="flag dirs smaller than this (default 10KB)")
    args = ap.parse_args()

    out = Path(args.out).resolve()
    if not out.is_dir():
        sys.stderr.write(f"not a directory: {out}\n")
        return 3

    status_path = out / "_status.json"
    status = {}
    if status_path.exists():
        with open(status_path) as f:
            status = json.load(f).get("sources", {})

    issues = []
    ok_count = 0
    checked = 0

    for tier in ("tier1-git", "tier2-bundles", "tier3-generated"):
        tier_dir = out / tier
        if not tier_dir.is_dir():
            continue
        for entry in tier_dir.iterdir():
            if not entry.is_dir():
                continue
            checked += 1
            problems = []

            nbytes, nfiles = dir_bytes(entry)
            if nbytes < args.min_bytes:
                problems.append(f"tiny ({nbytes} bytes, {nfiles} files)")

            if not has_real_content(entry):
                problems.append("no substantive text files found")

            if check_spa_shell(entry):
                problems.append("looks like SPA bootstrap shell — reclassify as 2-spa-repo")

            if check_blocked(entry):
                problems.append("contains bot-challenge pages — reclassify as 3-protected")

            if problems:
                issues.append((entry.relative_to(out), problems, nbytes))
            else:
                ok_count += 1

    # Report
    print(f"Checked {checked} directories under {out}")
    print(f"  clean:   {ok_count}")
    print(f"  flagged: {len(issues)}")
    print()

    if issues:
        print("Flagged directories:")
        for path, problems, nbytes in sorted(issues, key=lambda x: x[2]):
            print(f"  {path}  [{nbytes:,} bytes]")
            for prob in problems:
                print(f"    - {prob}")
        print()

    # Also surface fetch failures from status.json
    failed = [(n, r.get("error", "")) for n, r in status.items() if not r.get("ok")]
    if failed:
        print(f"Fetch failures recorded in _status.json ({len(failed)}):")
        for name, err in failed:
            print(f"  {name}: {err[:100]}")

    return 0 if not issues and not failed else 2


if __name__ == "__main__":
    sys.exit(main())
