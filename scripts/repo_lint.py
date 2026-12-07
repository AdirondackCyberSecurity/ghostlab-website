#!/usr/bin/env python3
"""Executable linter for ghostlab.icu (ghostlab-website).

Enforces mechanically checkable invariants across HTML pages, data/, and root docs:
1. Store ratings in apps.html and modes.html match data/store-ratings.json (update-store-ratings.py --check).
2. Zero _headers file (GitHub Pages ignores _headers) and CNAME remains ghostlab.icu.
3. Zero AggregateRating structured data in any HTML page.
4. Zero "Ghost Lab" spacing misspellings across HTML pages and root docs, and zero free week/trial promises on spirit-vision.html.
5. Retired/stub pages remain noindex and absent from sitemap.xml.
6. Versioned styles.css and site.js references (?v= present and consistent per asset across all HTML pages).
7. Zero tracked secrets (.env, .p8, .jks, .p12, settings.local.json).
8. Root docs (README.md, AGENTS.md) contain zero em/en dashes and zero ", not " contrasts.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

FORBIDDEN_TRACKED_PATTERNS = [
    re.compile(r"(^|/)\.env(\.|$)"),
    re.compile(r"(^|/)\.claude/settings\.local\.json$"),
    re.compile(r"\.(jks|p8|p12|pem|key)$"),
]
RETIRED_PAGES = [
    "404.html",
    "gallery.html",
    "halloween-ghost-hunt.html",
    "privacy-eightball.html",
    "privacy-nightglide.html",
    "privacy-oracle.html",
    "privacy-palmistry.html",
    "privacy-tarot.html",
    "team.html",
    "upcoming.html",
]
GHOST_LAB_RE = re.compile(r"\bGhost\s+Lab\b")
FREE_TRIAL_RE = re.compile(r"\bfree\s+week\b|\bfree\s+trial\b", re.I)
NOT_CONTRAST_RE = re.compile(r"(?:,|\u2014|\u2013)\s*not\s+\w", re.I)


def check_tracked_secrets(root: Path) -> list[str]:
    violations: list[str] = []
    res = subprocess.run(["git", "ls-files"], cwd=root, capture_output=True, text=True)
    if res.returncode != 0:
        return violations
    for rel in res.stdout.splitlines():
        for pat in FORBIDDEN_TRACKED_PATTERNS:
            if pat.search(rel):
                violations.append(f"TRACKED_SECRET: {rel}")
    return violations


def check_ratings_sync(root: Path) -> list[str]:
    res = subprocess.run(
        [sys.executable, str(root / "scripts/update-store-ratings.py"), "--check"],
        cwd=root,
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        msg = (res.stdout + "\n" + res.stderr).strip().splitlines()[-1:] or ["mismatch"]
        return [f"RATINGS_OUT_OF_SYNC: {msg[0]}"]
    return []


def check_site_invariants(root: Path) -> list[str]:
    violations: list[str] = []
    if (root / "_headers").exists():
        violations.append("FORBIDDEN_HEADERS_FILE: _headers is ignored by GitHub Pages")
    cname = root / "CNAME"
    if not cname.is_file() or cname.read_text(encoding="utf-8").strip() != "ghostlab.icu":
        violations.append("BAD_CNAME: CNAME must be ghostlab.icu")

    sitemap = (root / "sitemap.xml").read_text(encoding="utf-8")
    asset_versions: dict[str, set[str]] = {"styles.css": set(), "site.js": set()}

    for html_file in sorted(root.glob("*.html")):
        txt = html_file.read_text(encoding="utf-8", errors="replace")
        if "AggregateRating" in txt:
            violations.append(f"AGGREGATE_RATING_FORBIDDEN: {html_file.name}")
        if GHOST_LAB_RE.search(txt):
            violations.append(f"GHOST_LAB_SPACING: {html_file.name}")
        if html_file.name == "spirit-vision.html" and FREE_TRIAL_RE.search(txt):
            violations.append("FREE_TRIAL_ON_SPIRIT_VISION: spirit-vision.html")
        for asset in ("styles.css", "site.js"):
            for m in re.finditer(rf'(?:href|src)=["\']/?{re.escape(asset)}(\?v=[^"\']*)?["\']', txt):
                ver = m.group(1)
                if not ver:
                    violations.append(f"UNVERSIONED_ASSET: {html_file.name} references {asset} without ?v=")
                else:
                    asset_versions[asset].add(ver)

    for asset, vers in asset_versions.items():
        if len(vers) > 1:
            violations.append(f"MIXED_ASSET_VERSIONS: {asset} has multiple ?v= strings: {sorted(vers)}")

    for name in RETIRED_PAGES:
        p = root / name
        if p.is_file():
            txt = p.read_text(encoding="utf-8", errors="replace")
            if not re.search(r'name=["\']robots["\'][^>]*noindex', txt, re.I):
                violations.append(f"RETIRED_PAGE_MISSING_NOINDEX: {name}")
            if f"/{name}</loc>" in sitemap:
                violations.append(f"RETIRED_PAGE_IN_SITEMAP: {name}")

    return violations


def check_root_docs(root: Path) -> list[str]:
    violations: list[str] = []
    for name in ("README.md", "AGENTS.md"):
        p = root / name
        if not p.is_file():
            continue
        txt = p.read_text(encoding="utf-8", errors="replace")
        if "\u2014" in txt or "\u2013" in txt:
            violations.append(f"DASH_IN_DOC: {name} contains em/en dash")
        if NOT_CONTRAST_RE.search(txt):
            violations.append(f"CONTRAST_CLICHE_IN_DOC: {name}")
        if GHOST_LAB_RE.search(txt):
            violations.append(f"GHOST_LAB_SPACING: {name}")
    return violations


def self_test() -> int:
    assert GHOST_LAB_RE.search("Ghost Lab") is not None
    assert GHOST_LAB_RE.search("GhostLab") is None
    assert FREE_TRIAL_RE.search("start a free week") is not None
    assert NOT_CONTRAST_RE.search("fast, not slow") is not None
    print("repo_lint --self-test PASSED")
    return 0


def main() -> int:
    if "--self-test" in sys.argv:
        return self_test()
    violations: list[str] = []
    violations.extend(check_tracked_secrets(ROOT))
    violations.extend(check_ratings_sync(ROOT))
    violations.extend(check_site_invariants(ROOT))
    if "--check-root-docs" in sys.argv:
        violations.extend(check_root_docs(ROOT))
    if violations:
        print(f"repo_lint FAILED ({len(violations)} violations):")
        for v in violations:
            print(f"  - {v}")
        return 1
    print("repo_lint PASSED (0 violations across secrets, ratings sync, HTML/SEO, and asset versioning)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
