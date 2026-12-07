# Agent Instructions

- Read live HTML, `data/store-ratings.json`, and `scripts/update-store-ratings.py` as the authority for site behavior.
- Run `python3 scripts/repo_lint.py` before finishing.
- Never edit generated `store-ratings` HTML blocks by hand; update `data/store-ratings.json` and run `python3 scripts/update-store-ratings.py --render`.
- Bump `?v=` consistently across all HTML references whenever editing `styles.css`, `site.js`, or `/assets/` files.
- Write `GhostLab` as one word, avoid em or en dashes, and never add `AggregateRating` structured data or `_headers`.
