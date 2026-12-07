# GhostLab Marketing Site (ghostlab.icu)

Static HTML/CSS/JS site hosted on GitHub Pages behind Cloudflare (`main` branch root, custom domain in `CNAME`).

## Verify

```bash
python3 scripts/repo_lint.py
python3 scripts/update-store-ratings.py --check
```

## Local Preview

```bash
python3 -m http.server 8080
```
