#!/usr/bin/env python3
"""
doc-harvester fetcher

Reads a sources.yaml manifest and fetches each source using the method
appropriate to its bucket. See references/buckets.md for the
classification scheme.

Usage:
    fetch.py --manifest sources.yaml --out ./docs
    fetch.py --manifest sources.yaml --out ./docs --only rust-book
    fetch.py --manifest sources.yaml --out ./docs --bucket 2-spa-repo
    fetch.py --manifest sources.yaml --out ./docs --dry-run
    fetch.py --manifest sources.yaml --out ./docs --refresh
    fetch.py --manifest sources.yaml --out ./docs --retry-failed
    fetch.py --manifest sources.yaml --validate-only

Exit codes:
    0  all requested sources succeeded (or skipped cleanly)
    1  manifest validation failed
    2  one or more sources failed
    3  invalid CLI arguments
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

try:
    import yaml
except ImportError:
    sys.stderr.write(
        "fetch.py requires PyYAML. Install with: pip install pyyaml\n"
    )
    sys.exit(3)

ALLOWED_BUCKETS = {
    "1-api",
    "2-spa-repo",
    "2-spa-bundle",
    "2-spa-render",
    "3-protected",
    "4-portal",
    "5-static",
}

ALLOWED_METHODS = {
    "git",
    "wget",
    "curl",
    "rustup",
    "shell",
    "playwright",
    "skip",
}

# Buckets paired with methods they're allowed to use.
BUCKET_METHOD_COMPAT = {
    "1-api": {"rustup", "shell", "curl"},
    "2-spa-repo": {"git"},
    "2-spa-bundle": {"curl"},
    "2-spa-render": {"playwright"},
    "3-protected": {"curl", "skip"},
    "4-portal": {"skip"},
    "5-static": {"wget", "curl"},
}


def log(msg, *, level="info"):
    prefix = {"info": "[*]", "ok": "[+]", "warn": "[!]", "err": "[x]"}[level]
    sys.stderr.write(f"{prefix} {msg}\n")
    sys.stderr.flush()


# ---------------------------------------------------------------------------
# Manifest loading + validation
# ---------------------------------------------------------------------------


def load_manifest(path):
    with open(path) as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict) or "sources" not in data:
        raise ValueError("manifest must be a mapping with a top-level 'sources' key")
    return data["sources"]


def validate_manifest(sources):
    errors = []
    seen_names = set()
    dest_to_names = {}

    for i, src in enumerate(sources):
        ctx = f"entry[{i}] name={src.get('name', '<missing>')}"

        for field in ("name", "language", "bucket", "method"):
            if field not in src:
                errors.append(f"{ctx}: missing required field '{field}'")

        name = src.get("name")
        if name:
            if name in seen_names:
                errors.append(f"{ctx}: duplicate name '{name}'")
            seen_names.add(name)

        bucket = src.get("bucket")
        if bucket and bucket not in ALLOWED_BUCKETS:
            errors.append(f"{ctx}: unknown bucket '{bucket}'")

        method = src.get("method")
        if method and method not in ALLOWED_METHODS:
            errors.append(f"{ctx}: unknown method '{method}'")

        if bucket in BUCKET_METHOD_COMPAT and method:
            if method not in BUCKET_METHOD_COMPAT[bucket] and method != "skip":
                errors.append(
                    f"{ctx}: method '{method}' incompatible with bucket '{bucket}' "
                    f"(allowed: {sorted(BUCKET_METHOD_COMPAT[bucket])})"
                )

        if method == "skip":
            if "reason" not in src:
                errors.append(f"{ctx}: skip entries require 'reason'")
        else:
            if "dest" not in src:
                errors.append(f"{ctx}: non-skip entries require 'dest'")
            if "tier" not in src:
                errors.append(f"{ctx}: non-skip entries require 'tier'")

            dest = src.get("dest")
            if dest:
                dest_to_names.setdefault(dest, []).append(name)

        if method == "git" and "url" not in src:
            errors.append(f"{ctx}: method=git requires 'url'")
        if method == "wget" and "url" not in src:
            errors.append(f"{ctx}: method=wget requires 'url'")
        if method == "curl" and "url" not in src:
            errors.append(f"{ctx}: method=curl requires 'url'")
        if method == "rustup" and "component" not in src:
            errors.append(f"{ctx}: method=rustup requires 'component'")
        if method == "shell" and "command" not in src:
            errors.append(f"{ctx}: method=shell requires 'command'")

    warnings = []
    for dest, names in dest_to_names.items():
        if len(names) > 1:
            warnings.append(
                f"multiple entries share dest '{dest}': {names} "
                f"(fetcher will dedupe; first entry wins)"
            )

    return errors, warnings


# ---------------------------------------------------------------------------
# Status tracking
# ---------------------------------------------------------------------------


class Status:
    def __init__(self, path):
        self.path = Path(path)
        if self.path.exists():
            with open(self.path) as f:
                self.data = json.load(f)
        else:
            self.data = {"runs": [], "sources": {}}

    def record(self, name, result):
        self.data["sources"][name] = {
            **result,
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }

    def failed_names(self):
        return [n for n, r in self.data["sources"].items() if not r.get("ok")]

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "w") as f:
            json.dump(self.data, f, indent=2, sort_keys=True)


# ---------------------------------------------------------------------------
# Fetch methods
# ---------------------------------------------------------------------------


def run(cmd, *, cwd=None, env=None):
    """Run a subprocess, capturing output. Returns (returncode, stdout, stderr)."""
    proc = subprocess.run(
        cmd,
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        shell=isinstance(cmd, str),
    )
    return proc.returncode, proc.stdout, proc.stderr


def fetch_git(src, dest, refresh=False):
    if dest.exists() and (dest / ".git").is_dir():
        if refresh:
            log(f"  git pull in {dest}")
            rc, _, err = run(["git", "-C", str(dest), "pull", "--ff-only"])
            if rc != 0:
                return False, f"git pull failed: {err.strip()}"
            return True, "pulled"
        return True, "already cloned (use --refresh to update)"

    if dest.exists():
        return False, f"destination exists but isn't a git repo: {dest}"

    dest.parent.mkdir(parents=True, exist_ok=True)
    log(f"  git clone --depth 1 {src['url']} -> {dest}")
    rc, _, err = run(
        ["git", "clone", "--depth", "1", src["url"], str(dest)]
    )
    if rc != 0:
        return False, f"git clone failed: {err.strip()}"
    return True, "cloned"


def fetch_wget(src, dest, refresh=False):
    if dest.exists() and not refresh:
        return True, "already fetched (use --refresh to re-mirror)"

    dest.mkdir(parents=True, exist_ok=True)
    log(f"  wget --mirror {src['url']} -> {dest}")
    cmd = [
        "wget",
        "--recursive",
        "--level=2",
        "--no-parent",
        "--page-requisites",
        "--convert-links",
        "--adjust-extension",
        "--wait=1",
        "--random-wait",
        "-e",
        "robots=off",
        "-q",
        "-P",
        str(dest),
        src["url"],
    ]
    rc, _, err = run(cmd)
    # wget returns non-zero on partial success too; treat as soft failure
    if rc not in (0, 8):
        return False, f"wget failed (rc={rc}): {err.strip()[:200]}"
    return True, "mirrored"


def fetch_curl(src, dest, refresh=False):
    url = src["url"]
    filename = url.rsplit("/", 1)[-1]
    dest.mkdir(parents=True, exist_ok=True)
    target = dest / filename

    if target.exists() and not refresh:
        return True, "already downloaded (use --refresh to re-fetch)"

    log(f"  curl -LO {url} -> {target}")
    rc, _, err = run(["curl", "-fL", "-o", str(target), url])
    if rc != 0:
        return False, f"curl failed: {err.strip()[:200]}"

    extract = src.get("extract")
    if extract:
        log(f"  extract ({extract}) -> {dest}")
        ok, msg = extract_archive(target, dest, extract)
        if not ok:
            return False, msg

    return True, "downloaded"


def extract_archive(archive, dest, kind):
    kind = kind.lower()
    try:
        if kind == "zip":
            import zipfile
            with zipfile.ZipFile(archive) as z:
                z.extractall(dest)
        elif kind in ("tar.gz", "tgz"):
            rc, _, err = run(["tar", "-xzf", str(archive), "-C", str(dest)])
            if rc != 0:
                return False, f"tar failed: {err.strip()}"
        elif kind == "tar.bz2":
            rc, _, err = run(["tar", "-xjf", str(archive), "-C", str(dest)])
            if rc != 0:
                return False, f"tar failed: {err.strip()}"
        elif kind == "tar.xz":
            rc, _, err = run(["tar", "-xJf", str(archive), "-C", str(dest)])
            if rc != 0:
                return False, f"tar failed: {err.strip()}"
        elif kind == "gz":
            rc, _, err = run(f"gunzip -kf '{archive}'")
            if rc != 0:
                return False, f"gunzip failed: {err.strip()}"
        else:
            return False, f"unknown extract format: {kind}"
    except Exception as e:
        return False, f"extraction error: {e}"
    return True, "extracted"


def fetch_rustup(src, dest, refresh=False):
    component = src["component"]
    log(f"  rustup component add {component}")
    rc, _, err = run(["rustup", "component", "add", component])
    if rc != 0:
        return False, f"rustup failed: {err.strip()}"

    # Symlink the generated docs into dest for consistent layout.
    rc2, out, _ = run(["rustup", "which", "--toolchain", "stable", "rustc"])
    if rc2 == 0 and out.strip():
        toolchain_root = Path(out.strip()).parent.parent
        docs_src = toolchain_root / "share" / "doc" / "rust" / "html"
        if docs_src.is_dir():
            dest.parent.mkdir(parents=True, exist_ok=True)
            if dest.exists() or dest.is_symlink():
                if dest.is_symlink():
                    dest.unlink()
                else:
                    shutil.rmtree(dest)
            dest.symlink_to(docs_src)
            return True, f"linked {docs_src} -> {dest}"
    return True, "rustup component added (no symlink — check toolchain)"


def fetch_shell(src, dest, refresh=False):
    cmd = src["command"]
    dest.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["DEST"] = str(dest)
    log(f"  shell: {cmd.strip().splitlines()[0][:80]}...")
    rc, _, err = run(cmd, env=env)
    if rc != 0:
        return False, f"shell command failed: {err.strip()[:200]}"
    return True, "shell command completed"


def fetch_playwright(src, dest, refresh=False):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return False, (
            "playwright not installed. "
            "Run: pip install playwright && playwright install chromium"
        )

    dest.mkdir(parents=True, exist_ok=True)
    urls = src.get("url_list") or [src["url"]]

    log(f"  playwright scrape: {len(urls)} url(s) -> {dest}")
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            for i, url in enumerate(urls):
                page = browser.new_page()
                try:
                    page.goto(url, wait_until="networkidle", timeout=30000)
                    html = page.content()
                    filename = f"page-{i:04d}.html"
                    with open(dest / filename, "w") as f:
                        f.write(f"<!-- source: {url} -->\n")
                        f.write(html)
                finally:
                    page.close()
        finally:
            browser.close()
    return True, f"scraped {len(urls)} url(s)"


METHOD_HANDLERS = {
    "git": fetch_git,
    "wget": fetch_wget,
    "curl": fetch_curl,
    "rustup": fetch_rustup,
    "shell": fetch_shell,
    "playwright": fetch_playwright,
}


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main():
    p = argparse.ArgumentParser(description="doc-harvester fetcher")
    p.add_argument("--manifest", required=True, help="path to sources.yaml")
    p.add_argument("--out", default="./docs", help="output root directory")
    p.add_argument("--only", help="fetch a single source by name")
    p.add_argument("--bucket", help="fetch only sources in this bucket")
    p.add_argument("--language", help="fetch only sources for this language")
    p.add_argument("--dry-run", action="store_true", help="print plan, don't fetch")
    p.add_argument("--refresh", action="store_true", help="re-fetch even if dest exists")
    p.add_argument("--retry-failed", action="store_true", help="re-run previously failed")
    p.add_argument("--validate-only", action="store_true", help="validate manifest and exit")
    args = p.parse_args()

    try:
        sources = load_manifest(args.manifest)
    except Exception as e:
        log(f"manifest load failed: {e}", level="err")
        return 1

    errors, warnings = validate_manifest(sources)
    for w in warnings:
        log(w, level="warn")
    if errors:
        for e in errors:
            log(e, level="err")
        return 1
    log(f"manifest OK: {len(sources)} sources", level="ok")

    if args.validate_only:
        return 0

    out_root = Path(args.out).resolve()
    status = Status(out_root / "_status.json")

    # Build the work list.
    work = list(sources)
    if args.only:
        work = [s for s in work if s["name"] == args.only]
        if not work:
            log(f"no source named '{args.only}'", level="err")
            return 3
    if args.bucket:
        work = [s for s in work if s["bucket"] == args.bucket]
    if args.language:
        work = [s for s in work if s.get("language") == args.language]
    if args.retry_failed:
        failed = set(status.failed_names())
        work = [s for s in work if s["name"] in failed]
        log(f"retrying {len(work)} previously failed source(s)")

    # Dedupe by dest (first wins).
    seen_dest = set()
    deduped = []
    for s in work:
        dest = s.get("dest")
        if dest and dest in seen_dest:
            log(f"  skip {s['name']}: dest already claimed by earlier entry", level="warn")
            continue
        if dest:
            seen_dest.add(dest)
        deduped.append(s)
    work = deduped

    log(f"plan: {len(work)} source(s) to process")

    n_ok = n_fail = n_skip = 0
    for src in work:
        name = src["name"]
        method = src["method"]
        log(f"--- {name} ({src['bucket']} / {method})")

        if method == "skip":
            reason = src.get("reason", "")
            log(f"  skip: {reason}")
            n_skip += 1
            status.record(name, {"ok": True, "method": "skip", "reason": reason})
            continue

        if args.dry_run:
            log(f"  [dry-run] would fetch via {method}")
            continue

        dest = out_root / src["dest"]
        handler = METHOD_HANDLERS.get(method)
        if not handler:
            log(f"  no handler for method '{method}'", level="err")
            status.record(name, {"ok": False, "error": f"no handler: {method}"})
            n_fail += 1
            continue

        t0 = time.time()
        try:
            ok, msg = handler(src, dest, refresh=args.refresh)
        except Exception as e:
            ok, msg = False, f"handler crashed: {e}"

        dt = time.time() - t0
        if ok:
            log(f"  ok: {msg} ({dt:.1f}s)", level="ok")
            n_ok += 1
            status.record(name, {"ok": True, "method": method, "message": msg, "seconds": round(dt, 1)})
        else:
            log(f"  FAIL: {msg}", level="err")
            n_fail += 1
            status.record(name, {"ok": False, "method": method, "error": msg, "seconds": round(dt, 1)})

        status.save()  # checkpoint after each source

    log(f"done: {n_ok} ok, {n_fail} failed, {n_skip} skipped", level="ok" if n_fail == 0 else "warn")
    return 0 if n_fail == 0 else 2


if __name__ == "__main__":
    sys.exit(main())
