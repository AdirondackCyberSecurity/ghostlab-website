#!/usr/bin/env python3
"""Update the App Store and Google Play star ratings shown on ghostlab.icu.

data/store-ratings.json is the source of truth. The rating markup sits between
<!-- store-ratings:<app>:start --> and <!-- store-ratings:<app>:end --> on every
page listed for that app in APPS below, and is generated from that file, so do
not edit it by hand. The Paranormal Toolkit ratings appear in two places:

  apps.html   the Toolkit card, under its store badges
  modes.html  the Toolkit page hero, under its store badges

Both get the same block, so one run keeps them in sync.

Run from anywhere (paths are relative to the repo, not the shell):

  python3 scripts/update-store-ratings.py            fetch both stores, write the data file and every page
  python3 scripts/update-store-ratings.py --dry-run  fetch and show what would change, write nothing
  python3 scripts/update-store-ratings.py --check    offline: exit 1 if any page does not match the data file
  python3 scripts/update-store-ratings.py --render   offline: rewrite every page from the data file

Standard library only, Python 3.9 or newer. If a fetch or parse fails, or a
value is missing or out of range, the script exits non-zero before writing
anything. It never writes a zero or a guessed number. A store whose rating or
count is null in the data file is left out of the page instead of showing
zero stars.

Exit codes: 0 ok, 1 --check found a mismatch, 2 error (nothing written).
"""

import argparse
import datetime
import difflib
import json
import math
import os
import re
import shutil
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from decimal import ROUND_HALF_UP, Decimal
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_PATH = ROOT / "data" / "store-ratings.json"

# Apps whose ratings appear on the site, keyed the same way as the data file.
# "html" lists every page that shows the app's ratings; each one must carry the
# <!-- store-ratings:<key>:start/end --> markers exactly once. To add an app or
# a page: add it here, add the markers where the block should go, then run the
# script with --render (or without flags to refetch).
APPS = {
    "toolkit": {
        "html": ["apps.html", "modes.html"],
        "app_store": {"id": "6791637317", "bundle_id": "com.adkcyber.spectralevp", "country": "us"},
        "google_play": {"package": "com.adkcyber.ghostlab", "hl": "en_US", "gl": "US"},
    },
}

STORES = ("app_store", "google_play")
STORE_NAMES = {"app_store": "App Store", "google_play": "Google Play"}
STORE_PHRASES = {"app_store": "on the App Store", "google_play": "on Google Play"}
STORE_CSS = {"app_store": "apple", "google_play": "play"}
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")

USER_AGENT = "Mozilla/5.0 (compatible; store-ratings-updater/1.0)"
MAX_BYTES = 8 * 1024 * 1024
LD_JSON_RE = re.compile(
    r"<script\b[^>]*\btype\s*=\s*[\"']application/ld\+json[\"'][^>]*>(.*?)</script\s*>",
    re.IGNORECASE | re.DOTALL,
)


class RatingError(Exception):
    """Anything that must stop the run before files are written."""


# ---------------------------------------------------------------- validation

def as_rating(value, label):
    """Return a star rating as a float in [1, 5], or raise."""
    if isinstance(value, bool) or value is None:
        raise RatingError(f"{label}: rating is missing")
    if isinstance(value, str):
        try:
            value = float(value.strip())
        except ValueError:
            raise RatingError(f"{label}: rating {value!r} is not a number") from None
    if not isinstance(value, (int, float)) or not math.isfinite(value):
        raise RatingError(f"{label}: rating {value!r} is not a number")
    if not 1.0 <= float(value) <= 5.0:
        raise RatingError(f"{label}: rating {value!r} is outside 1 to 5")
    return float(value)


def as_count(value, label):
    """Return a rating count as a positive int, or raise."""
    if isinstance(value, bool) or value is None:
        raise RatingError(f"{label}: rating count is missing")
    if isinstance(value, str) and value.strip().isdigit():
        value = int(value.strip())
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if not isinstance(value, int):
        raise RatingError(f"{label}: rating count {value!r} is not a whole number")
    if value < 1:
        raise RatingError(f"{label}: rating count is {value}")
    return value


def as_checked_at(value, label):
    if not isinstance(value, str):
        raise RatingError(f"{label}: checked_at is missing")
    try:
        stamp = datetime.datetime.fromisoformat(value)
    except ValueError:
        raise RatingError(f"{label}: checked_at {value!r} is not an ISO 8601 timestamp") from None
    if stamp.tzinfo is None:
        raise RatingError(f"{label}: checked_at {value!r} has no UTC offset")
    return stamp


def one_decimal(rating):
    """4.6744 -> '4.7'. Rounds half up, unlike round()."""
    return str(Decimal(repr(rating)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def now_eastern():
    try:
        from zoneinfo import ZoneInfo
        stamp = datetime.datetime.now(ZoneInfo("America/New_York"))
    except Exception:  # no tz database: fall back to the machine's local offset
        stamp = datetime.datetime.now().astimezone()
    return stamp.replace(microsecond=0).isoformat()


# ---------------------------------------------------------------- fetching

def http_get(url, timeout):
    request = urllib.request.Request(url, headers={
        "User-Agent": USER_AGENT,
        "Accept-Language": "en-US,en;q=0.8",
    })
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = response.status
            body = response.read(MAX_BYTES + 1)
            charset = response.headers.get_content_charset() or "utf-8"
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise RatingError(f"GET {url} failed: {exc}") from None
    if status != 200:
        raise RatingError(f"GET {url} returned HTTP {status}")
    if len(body) > MAX_BYTES:
        raise RatingError(f"GET {url} returned more than {MAX_BYTES} bytes")
    return body.decode(charset, errors="replace")


def fetch_app_store(cfg, timeout):
    """averageUserRating and userRatingCount from the public iTunes lookup API."""
    url = "https://itunes.apple.com/lookup?" + urllib.parse.urlencode({"id": cfg["id"], "country": cfg["country"]})
    label = f"App Store {cfg['id']}"
    try:
        payload = json.loads(http_get(url, timeout))
    except ValueError:
        raise RatingError(f"{label}: lookup response is not JSON") from None
    results = payload.get("results") if isinstance(payload, dict) else None
    if not isinstance(results, list):
        raise RatingError(f"{label}: lookup response has no results list")
    matches = [r for r in results if isinstance(r, dict) and str(r.get("trackId")) == cfg["id"]]
    if len(matches) != 1:
        raise RatingError(f"{label}: expected 1 lookup result for this id, got {len(matches)}")
    app = matches[0]
    if app.get("bundleId") != cfg["bundle_id"]:
        raise RatingError(f"{label}: bundleId is {app.get('bundleId')!r}, expected {cfg['bundle_id']!r}")
    return {
        "rating": as_rating(app.get("averageUserRating"), label),
        "count": as_count(app.get("userRatingCount"), label),
        "source_url": url,
    }


def walk(node):
    if isinstance(node, dict):
        yield node
        for value in node.values():
            yield from walk(value)
    elif isinstance(node, list):
        for value in node:
            yield from walk(value)


def fetch_google_play(cfg, timeout):
    """aggregateRating from the JSON-LD block on the public Play listing."""
    url = "https://play.google.com/store/apps/details?" + urllib.parse.urlencode(
        {"id": cfg["package"], "hl": cfg["hl"], "gl": cfg["gl"]})
    label = f"Google Play {cfg['package']}"
    page = http_get(url, timeout)
    blocks = LD_JSON_RE.findall(page)
    if not blocks:
        raise RatingError(f"{label}: no JSON-LD block on the listing page")
    found = []
    for raw in blocks:
        try:
            data = json.loads(raw.strip())
        except ValueError:
            continue
        found.extend(obj for obj in walk(data) if isinstance(obj.get("aggregateRating"), dict))
    if len(found) != 1:
        raise RatingError(f"{label}: expected 1 JSON-LD object with aggregateRating, found {len(found)}")
    listing = found[0]
    listing_url = listing.get("url")
    listing_id = urllib.parse.parse_qs(urllib.parse.urlparse(listing_url).query).get("id") \
        if isinstance(listing_url, str) else None
    if listing_id != [cfg["package"]]:
        raise RatingError(f"{label}: JSON-LD url {listing_url!r} is not this app's listing")
    aggregate = listing["aggregateRating"]
    return {
        "rating": as_rating(aggregate.get("ratingValue"), label),
        "count": as_count(aggregate.get("ratingCount"), label),
        "source_url": url,
    }


FETCHERS = {"app_store": fetch_app_store, "google_play": fetch_google_play}


def fetch_all(timeout):
    """Fetch every store for every app. Raises if any one of them fails."""
    checked_at = now_eastern()
    fetched, errors = {}, []
    for slug, cfg in APPS.items():
        fetched[slug] = {}
        for store in STORES:
            try:
                result = FETCHERS[store](cfg[store], timeout)
            except RatingError as exc:
                errors.append(f"{slug}: {exc}")
                continue
            fetched[slug][store] = {
                "rating": result["rating"],
                "count": result["count"],
                "checked_at": checked_at,
                "source_url": result["source_url"],
            }
    if errors:
        raise RatingError("could not fetch every rating:\n  " + "\n  ".join(errors))
    return fetched


# ---------------------------------------------------------------- data file

def load_data():
    rel = DATA_PATH.relative_to(ROOT)
    try:
        data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise RatingError(f"{rel} does not exist") from None
    except ValueError as exc:
        raise RatingError(f"{rel} is not valid JSON: {exc}") from None
    if not isinstance(data, dict):
        raise RatingError(f"{rel} must hold an object keyed by app")
    return data


def dump_data(data):
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


# ---------------------------------------------------------------- rendering

def shown_entry(slug, store, entry):
    """(rating text, count, checked_at) for a store that should appear, or None to leave it out."""
    label = f"data {slug}.{store}"
    if entry is None:
        return None
    if not isinstance(entry, dict):
        raise RatingError(f"{label} must be an object")
    rating, count = entry.get("rating"), entry.get("count")
    if rating is None or count is None or (type(count) is int and count == 0):
        return None
    return (
        one_decimal(as_rating(rating, label)),
        as_count(count, label),
        as_checked_at(entry.get("checked_at"), label),
    )


def render_block(slug, data):
    """Lines of HTML (no indentation) that go between the app's markers."""
    stores = data.get(slug)
    if not isinstance(stores, dict):
        raise RatingError(f"data file has no entry for '{slug}'")
    shown = []
    for store in STORES:
        entry = shown_entry(slug, store, stores.get(store))
        if entry:
            shown.append((store,) + entry)
    if not shown:
        return []
    lines = ['<div class="store-ratings">']
    for store, rating, count, _ in shown:
        count_text = f"{count:,} rating{'' if count == 1 else 's'}"
        label = f"{rating} out of 5 stars, {count_text} {STORE_PHRASES[store]}"
        lines += [
            f'  <div class="store-rating store-rating-{STORE_CSS[store]}" role="img" aria-label="{escape(label)}">',
            f'    <span class="store-rating-stars" style="--rating: {rating}" aria-hidden="true"></span>',
            f'    <span class="store-rating-value">{rating}</span>',
            f'    <span class="store-rating-count">({escape(count_text)})</span>',
            f'    <span class="store-rating-store">{escape(STORE_NAMES[store])}</span>',
            '  </div>',
        ]
    as_of = min(entry[3] for entry in shown)
    lines += [
        f'  <p class="store-ratings-asof">Ratings as of <time datetime="{as_of.date().isoformat()}">'
        f'{MONTHS[as_of.month - 1]} {as_of.day}, {as_of.year}</time></p>',
        '</div>',
    ]
    return lines


def apply_block(page, slug, lines, rel):
    start = f"<!-- store-ratings:{slug}:start -->"
    end = f"<!-- store-ratings:{slug}:end -->"
    if page.count(start) != 1 or page.count(end) != 1:
        raise RatingError(f"{rel}: expected exactly one {start} and one {end}")
    pattern = re.compile(
        r"^([ \t]*)" + re.escape(start) + r"[ \t]*\n.*?^[ \t]*" + re.escape(end),
        re.MULTILINE | re.DOTALL,
    )
    match = pattern.search(page)
    if not match:
        raise RatingError(f"{rel}: {start} must sit on its own line before {end}")
    indent = match.group(1)
    body = "".join(f"{indent}{line}\n" for line in lines)
    return page[:match.start()] + f"{indent}{start}\n{body}{indent}{end}" + page[match.end():]


def html_pages(slug, cfg):
    """The page paths (relative to the repo) listed for an app."""
    pages = cfg.get("html")
    if isinstance(pages, str) or not isinstance(pages, (list, tuple)) or not pages \
            or not all(isinstance(rel, str) and rel for rel in pages):
        raise RatingError(f"APPS['{slug}']['html'] must be a non-empty list of page paths")
    if len(set(pages)) != len(pages):
        raise RatingError(f"APPS['{slug}']['html'] lists a page more than once")
    return pages


def render_pages(data):
    """{path: (current text, rendered text)} for every page that carries ratings."""
    pages = {}
    for slug, cfg in APPS.items():
        lines = render_block(slug, data)
        for rel in html_pages(slug, cfg):
            path = ROOT / rel
            if path not in pages:
                try:
                    text = path.read_text(encoding="utf-8")
                except OSError as exc:
                    raise RatingError(f"cannot read {rel}: {exc}") from None
                pages[path] = (text, text)
            current, rendered = pages[path]
            pages[path] = (current, apply_block(rendered, slug, lines, rel))
    return pages


# ---------------------------------------------------------------- output

def write_atomically(files):
    """Write {path: text}: every temp file first, then swap them all in."""
    staged = []
    try:
        for path, text in files.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
            staged.append((tmp, path))
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text)
            if path.exists():
                shutil.copymode(str(path), tmp)
            else:
                os.chmod(tmp, 0o644)
        for tmp, path in staged:
            os.replace(tmp, str(path))
    finally:
        for tmp, _ in staged:
            if os.path.exists(tmp):
                os.remove(tmp)


def show_diff(path, before, after):
    rel = str(path.relative_to(ROOT))
    sys.stdout.writelines(difflib.unified_diff(
        before.splitlines(keepends=True), after.splitlines(keepends=True), f"a/{rel}", f"b/{rel}"))


def report(fetched, committed):
    for slug, stores in fetched.items():
        for store, live in stores.items():
            old = committed.get(slug, {}).get(store) if isinstance(committed.get(slug), dict) else None
            old_text = "none"
            if isinstance(old, dict):
                old_text = f"{old.get('rating')} from {old.get('count')} ratings, checked {old.get('checked_at')}"
            print(f"{slug} {STORE_NAMES[store]}: {live['rating']} (shows {one_decimal(live['rating'])}) "
                  f"from {live['count']} ratings  [data file: {old_text}]")


# ---------------------------------------------------------------- commands

def cmd_check():
    data = load_data()
    pages = render_pages(data)
    mismatched = [(p, a, b) for p, (a, b) in pages.items() if a != b]
    for path, before, after in mismatched:
        show_diff(path, before, after)
    if mismatched:
        sys.stdout.flush()  # keep the diff above the summary when both go to one terminal or log
        names = ", ".join(str(path.relative_to(ROOT)) for path, _, _ in mismatched)
        print(f"\n{names} {'does' if len(mismatched) == 1 else 'do'} not match "
              f"{DATA_PATH.relative_to(ROOT)}. Run with --render (or without flags to refetch).",
              file=sys.stderr)
        return 1
    names = ", ".join(str(path.relative_to(ROOT)) for path in pages)
    print(f"ok: the ratings markup in {names} matches {DATA_PATH.relative_to(ROOT)}")
    return 0


def merged(committed, fetched):
    data = json.loads(json.dumps(committed))
    data.update(fetched)
    return data


def cmd_fetch(timeout, dry_run):
    committed = load_data()
    fetched = fetch_all(timeout)
    report(fetched, committed)
    data = merged(committed, fetched)
    pages = render_pages(data)
    data_text = dump_data(data)
    current_data = DATA_PATH.read_text(encoding="utf-8")
    if dry_run:
        print("\n--dry-run: nothing written. Changes a full run would make:")
        show_diff(DATA_PATH, current_data, data_text)
        for path, (before, after) in pages.items():
            show_diff(path, before, after)
        return 0
    files = {DATA_PATH: data_text}
    files.update({path: after for path, (before, after) in pages.items() if after != before})
    write_atomically(files)
    for path in files:
        print(f"wrote {path.relative_to(ROOT)}")
    return 0


def cmd_render():
    pages = render_pages(load_data())
    changed = {path: after for path, (before, after) in pages.items() if after != before}
    write_atomically(changed)
    for path in changed:
        print(f"wrote {path.relative_to(ROOT)}")
    if not changed:
        print("already up to date")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Update the store star ratings on ghostlab.icu from the App Store and Google Play.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true",
                      help="offline: verify every page matches data/store-ratings.json (exit 1 if not)")
    mode.add_argument("--dry-run", action="store_true",
                      help="fetch the live ratings and show what would change, write nothing")
    mode.add_argument("--render", action="store_true",
                      help="offline: rewrite every page from data/store-ratings.json")
    parser.add_argument("--timeout", type=float, default=20.0, help="seconds per request (default 20)")
    args = parser.parse_args(argv)
    try:
        if args.check:
            return cmd_check()
        if args.render:
            return cmd_render()
        return cmd_fetch(args.timeout, args.dry_run)
    except RatingError as exc:
        print(f"error: {exc}\nnothing was written.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
