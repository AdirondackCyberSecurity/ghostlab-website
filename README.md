# GhostLab marketing site

Public marketing site for **GhostLab** (iPhone, iPad, and Android paranormal investigation toolkit).

**Production:** https://ghostlab.icu  
**Repo:** AdirondackCyberSecurity/ghostlab-website

## Pages

| Path | Purpose |
|------|---------|
| `/` | Home |
| `/apps.html` | GhostLab apps (Paranormal Toolkit, Spirit Detector, Dead Channel, Spirit Vision, GridSight, Demon Box). Demon Box is on the App Store and Google Play (`#demon-box`, links to `/demon-box.html`) |
| `/ghostlab-vs-ghosttube.html` | Comparison: GhostLab vs GhostTube |
| `/spirit-box-apps.html` | Spirit box apps compared (EchoVox, Spirit Talker, GhostTube, Dead Channel, Toolkit) |
| `/quiet-hours.html` | The Quiet Hours: map it, ask it, keep it |
| `/halloween-ghost-hunt.html` | Taken down 2026-11-16; redirects to the home page |
| `/spirit-vision.html` | GhostLab: Spirit Vision (App Store only until Android is live on Play) |
| `/gridsight.html` | GhostLab: GridSight (App Store and Google Play) |
| `/demon-box.html` | GhostLab: Demon Box (App Store and Google Play). Store badges use `data-store-keep`. |
| `/spirit-detector.html` | GhostLab: Spirit Detector (LiDAR app). Replaced Team PTT; `/team.html` now redirects here |
| `/dead-channel.html` | GhostLab: Dead Channel (spirit box app). Replaced Gallery; `/gallery.html` now redirects here |
| `/modes.html` | Capture modes (free vs Pro) |
| `/tools.html` | Tools free vs Pro + toolkit |
| `/pro.html` | GhostLab Pro |
| `/support.html` | App Store support |
| `/privacy.html` | Privacy policy |

Primary nav is Apps, Comparison, Quiet Hours, Spirit Detector, Dead Channel, Spirit Vision, GridSight, Modes, Tools, Pro. Below 1121px it collapses to the menu. `upcoming.html` redirects to `apps.html` and is `noindex`. Night Glide, Palmistry, Eight Ball, Oracle, and Divination are retired: their pages stay reachable for old store links, send `noindex`, and are not in the sitemap. `/privacy-tarot.html` is a `noindex` refresh stub to `/privacy.html` (GitHub Pages cannot send a 301).

## Hosting

GitHub Pages serves from the `main` branch root (static HTML/CSS/JS). It ignores `_headers` files and sends `Cache-Control: max-age=600` on every response. Do not add a headers file expecting the origin to honor it.

Static files under `/assets/`, plus `styles.css` and `site.js`, are referenced with a `?v=` query string so a long Cloudflare edge and browser TTL is safe. When you change one of those files, bump its `?v=` in the same commit. A few screenshots already use `?v=205`. Leave Caching level on **Standard** so the query string stays in the cache key.

Custom domain: **ghostlab.icu** (see `CNAME`).

### Cloudflare DNS (required)

In Cloudflare → **ghostlab.icu** → DNS:

| Type | Name | Content | Proxy |
|------|------|---------|--------|
| CNAME | `@` | `adirondackcybersecurity.github.io` | DNS only (grey cloud) **or** Proxied after SSL works |
| CNAME | `www` | `adirondackcybersecurity.github.io` | Same |

If apex CNAME is not allowed in the UI, use Cloudflare **CNAME flattening** (supported on `@`) or GitHub’s A records:

```
185.199.108.153
185.199.109.153
185.199.110.153
185.199.111.153
```

**SSL/TLS** (Cloudflare): start with **Full**, then **Full (strict)** once the GitHub Pages cert is issued.

**Important:** For custom domain verification, set the record to **DNS only** first so GitHub can issue the certificate; then optional orange-cloud proxy.

### Local preview

```bash
cd ghostlab-website
python3 -m http.server 8080
# open http://localhost:8080
```

## App Store Support URL

Point App Store Connect → Support URL to:

`https://ghostlab.icu/support.html`

Google Play Console → Support URL (same page):

`https://ghostlab.icu/support.html`

Privacy Policy URL:

`https://ghostlab.icu/privacy.html`

## Store listings

- **App Store:** https://apps.apple.com/us/app/ghostlab-paranormal-toolkit/id6791637317
- **Google Play:** https://play.google.com/store/apps/details?id=com.adkcyber.ghostlab

## Store ratings (Toolkit on the apps page and the Toolkit page)

The Paranormal Toolkit's App Store and Google Play star rating and rating count show in two places:

- `/apps.html`: the Toolkit card, under its store badges
- `/modes.html`: the Toolkit page hero, under the store badges

The numbers live in `data/store-ratings.json`. On both pages, the markup between `<!-- store-ratings:toolkit:start -->` and `<!-- store-ratings:toolkit:end -->` is generated from that file, so don't edit it by hand. Both pages get the same block. The `APPS` table at the top of `scripts/update-store-ratings.py` lists which pages each app's ratings go on.

To refresh them (Python 3.9 or newer, no packages):

```bash
python3 scripts/update-store-ratings.py --dry-run   # fetch and show the change, write nothing
python3 scripts/update-store-ratings.py             # fetch, then write data/store-ratings.json, apps.html and modes.html
python3 scripts/update-store-ratings.py --check     # offline: exit 1 if either page doesn't match the data file
```

The script reads the public iTunes lookup API and the JSON-LD on the public Play listing (US store). If a fetch fails or a value is missing, it exits non-zero and writes nothing. `--render` rewrites both pages from the data file without fetching. To hide a store, set its `rating` and `count` to `null`.

Then:

1. Commit `data/store-ratings.json`, `apps.html` and `modes.html` together.
2. Bump `?v=` only if you also changed `styles.css`, `site.js`, or an asset (rule above). The ratings markup and its CSS live in the inline `<style>` of `apps.html` and `modes.html`, which have no `?v=`.
3. After the deploy, purge both `https://ghostlab.icu/apps.html` and `https://ghostlab.icu/modes.html` in Cloudflare so the new numbers show.

Don't add AggregateRating structured data for these numbers.
