# San Diego Highwayman — site recovery

Recovered local mirror of `snowchains.tripod.com`, the personal website of
**Thomas Weller**, a.k.a. the **San Diego Highwayman** — the mechanic who
spent ~50 years patrolling Southern California freeways helping stranded
motorists for free.

The original Tripod site is dead (DNS no longer resolves). Tom mentioned
at the San Diego Automotive Museum on 2026-05-17 that his website had been
lost. This is the recovery.

## What's in this repo

```
site/                       Browsable local mirror (open site/index.html)
  index.html                Recovery-built navigation hub
  snowchains-2001-original-root.html  The original 2001 site root, preserved
  sandiegohighwaymansweblogonlinediary/   "On the Road" weblog/diary
  sandiegohighwayman2/                    "DOG is my copilot" (50 yrs 1966-2016)
  sandiegohighwayman/                     Landing page
  highwayman-lyrics/                      Highwayman lyrics
  missionstatement/                       Mission statement
  mypersonalsite2believe/                 Personal essays
  nightmaresnowchainsstory/               Origin story
  shotgunshela/                           Shotgun Shela
  coyotequottricksterquotstrikesagin/     Coyote stories
  trickstercoyotestrikesagain/            (alt URL)
  gardengrowin/                           Garden post
  snowchains/  snow-chains/  TIRECHAINS/  Snow-chains business
  placementguide/                         Chain placement guide
  snowchainsfittintestimonials/           Customer testimonials
  sitebuildercontent/sitebuilderpictures/ Tom's photos (~30 originals)
  imagelib/  adm/                         Tripod template/layout assets

recover.py                  The recovery script
manifest.tsv                Per-file manifest (local path, original URL,
                            Wayback timestamp, Wayback URL, mime, bytes)
```

## How it was recovered

1. Queried the Internet Archive's CDX API for every snapshot under
   `snowchains.tripod.com` → 1,883 snapshots across 210 unique URLs.
2. For each unique URL with status 200, picked the **latest** snapshot.
3. Fetched each via `https://web.archive.org/web/<ts>id_/<original>`
   (the `id_` modifier returns the raw archived bytes without the Wayback
   playback toolbar).
4. For HTML pages: stripped residual Wayback injections and Tripod ad
   blocks; rewrote `href`/`src`/`action`/`background` attributes and CSS
   `url(...)` references so internal links resolve to local relative
   paths and external links are restored to their real targets.
5. Saved 174 files (7.7 MB), 0 failures.

Wayback `length` field on the CDX index was used only for reporting; no
file was rejected on size.

## Re-running

```bash
# Re-pull the CDX index
curl -sS -A "Mozilla/5.0" --max-time 60 \
  -o /tmp/wayback-cdx-full.json \
  "https://web.archive.org/cdx/search/cdx?url=snowchains.tripod.com&matchType=domain&output=json&fl=timestamp,original,statuscode,mimetype,length"

# Recover (skips files already on disk)
python3 recover.py
```

`recover.py` is idempotent — already-fetched files are skipped, so re-runs
only pick up new snapshots.

## What's missing or partial

- A handful of URLs in the CDX had only 404 or 302/301 snapshots and so are
  not present (mostly Tripod plumbing — `ads.txt`, `app-ads.txt`, atom
  feeds, etc., which were never real pages).
- The bare `/` URL's *latest* 200 snapshot is from 2001 and shows the very
  early snow-chains-only landing. That file is preserved as
  `site/snowchains-2001-original-root.html`. The new `site/index.html` is
  a recovery-built hub linking every recovered section.
- The Wayback Machine's last successful crawl of most pages is between
  2019 and 2026-04; anything Tom posted after his most recent crawl is
  not recoverable from this source.

## Handing this back to Tom

Two reasonable next steps:

1. **Just give him the files.** `tar czf sd-highwayman-site.tar.gz site/`
   and email it to him. He can host the `site/` folder anywhere
   (GitHub Pages, Netlify, Cloudflare Pages, even a thumb drive that
   double-clicks `index.html`).
2. **Host it for him.** This repo is already wired up to
   `github.com/rgbussell/sandiego_highwayman`. Push, enable GitHub Pages
   serving from `/site`, and the mirror is live within minutes.

In either case the content is Tom's; this repo just preserves and
restores it.
