"""Recover snowchains.tripod.com (The San Diego Highwayman, Thomas Weller)
from the Wayback Machine into a self-contained local mirror.

Source data: /tmp/wayback-cdx-full.json (CDX index)
Output:      ./site/
"""
from __future__ import annotations

import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

CDX_PATH = Path("/tmp/wayback-cdx-full.json")
OUT_DIR = Path(__file__).resolve().parent / "site"
MANIFEST_PATH = Path(__file__).resolve().parent / "manifest.tsv"
USER_AGENT = "Mozilla/5.0 (SDHighwaymanRecovery; rgbussell@gmail.com)"
ORIGINAL_HOST = "snowchains.tripod.com"
REQUEST_DELAY = 0.8  # seconds between Wayback requests


def load_latest_per_url() -> dict[str, dict]:
    """Pick the latest status-200 snapshot per canonical URL."""
    data = json.loads(CDX_PATH.read_text())
    rows = data[1:]
    latest: dict[str, dict] = {}
    for ts, original, status, mime, length in rows:
        if status != "200":
            continue
        # normalize port and scheme to a canonical key
        parsed = urllib.parse.urlparse(original)
        key = parsed.path or "/"
        if parsed.query:
            key += "?" + parsed.query
        cur = latest.get(key)
        if cur is None or ts > cur["timestamp"]:
            latest[key] = {
                "timestamp": ts,
                "original": original,
                "mime": mime,
                "length": int(length) if length and length.isdigit() else 0,
            }
    return latest


def path_to_local(url_path: str) -> Path:
    """Map a URL path to a local filesystem path under OUT_DIR."""
    # url_path always starts with /
    p = url_path.lstrip("/")
    if p == "" or p.endswith("/"):
        p = p + "index.html"
    local = OUT_DIR / urllib.parse.unquote(p)
    return local


def wayback_url(timestamp: str, original: str) -> str:
    """Build the raw (id_) Wayback URL."""
    return f"https://web.archive.org/web/{timestamp}id_/{original}"


def fetch(url: str, retries: int = 3) -> bytes:
    last_err = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=60) as resp:
                return resp.read()
        except Exception as e:  # noqa: BLE001
            last_err = e
            time.sleep(2 + attempt * 2)
    raise RuntimeError(f"Failed to fetch {url}: {last_err}")


# ---------- HTML cleaning ----------

WAYBACK_INJECT_RE = re.compile(
    r"<!--\s*BEGIN WAYBACK TOOLBAR INSERT\s*-->.*?<!--\s*END WAYBACK TOOLBAR INSERT\s*-->",
    re.S | re.I,
)

# Tripod's injected ad/footer scripts and elements. Conservative — we remove
# only blocks that are clearly Tripod boilerplate so we don't damage Tom's content.
TRIPOD_AD_PATTERNS = [
    # Lycos / Tripod ad iframe wrappers (common across many free-host pages)
    re.compile(r"<!--\s*TRIPOD AD CODE\s*-->.*?<!--\s*END TRIPOD AD CODE\s*-->", re.S | re.I),
    # Inline analytics + ad scripts
    re.compile(r"<script[^>]*>[^<]*?(tripod|lycos)[^<]*?</script>", re.S | re.I),
    re.compile(r"<script[^>]*src=\"[^\"]*?(tripod|lycos|googlesyndication|adsbygoogle)[^\"]*?\"[^>]*></script>", re.S | re.I),
    # Tripod top/bottom ad frame divs
    re.compile(r"<div[^>]*id=[\"']tb_container[\"'][^>]*>.*?</div>", re.S | re.I),
    re.compile(r"<div[^>]*id=[\"']tripod_ad[^\"']*[\"'][^>]*>.*?</div>", re.S | re.I),
    re.compile(r"<iframe[^>]*(tripod|lycos|adserver)[^>]*>.*?</iframe>", re.S | re.I),
    # Wayback playback toolbar root element
    re.compile(r"<div[^>]*id=[\"']wm-ipp[^\"']*[\"'][^>]*>.*?</div>", re.S | re.I),
]


def clean_html(html: str) -> str:
    out = WAYBACK_INJECT_RE.sub("", html)
    for pat in TRIPOD_AD_PATTERNS:
        out = pat.sub("", out)
    # Strip Wayback comment markers without removing surrounding content
    out = re.sub(r"<!--\s*(BEGIN|END)\s+WAYBACK[^>]*-->", "", out, flags=re.I)
    # Remove the Wayback playback script if it leaked through id_
    out = re.sub(
        r"<script src=\"//archive.org/[^\"]+\"[^>]*></script>",
        "",
        out,
    )
    return out


URL_ATTR_RE = re.compile(
    r"""(?P<attr>\b(?:href|src|action|background)\s*=\s*)(?P<quote>['\"])(?P<url>[^'\"]+)(?P=quote)""",
    re.I,
)
CSS_URL_RE = re.compile(r"url\(\s*(?P<quote>['\"]?)(?P<url>[^'\")]+)(?P=quote)\s*\)", re.I)


def rewrite_url(raw: str, current_path: str) -> str:
    """Rewrite a URL reference to a local-relative form when it points
    at the recovered site, otherwise leave it intact.

    current_path: URL path of the document doing the referencing,
                  e.g. "/sandiegohighwaymansweblogonlinediary/id1.html"
    """
    if not raw or raw.startswith(("data:", "mailto:", "tel:", "javascript:", "#")):
        return raw

    target_path = None  # site-relative path we resolve to, e.g. "/foo/bar.html"

    # 1. Wayback wrappers: /web/<ts>/http://snowchains.tripod.com/...
    m = re.match(r"^(?:https?:)?//web\.archive\.org/web/[^/]+/(https?://[^\s'\"]+)", raw)
    if m:
        inner = m.group(1)
        p = urllib.parse.urlparse(inner)
        if p.netloc.endswith(ORIGINAL_HOST):
            target_path = p.path or "/"
            if p.query:
                target_path += "?" + p.query
        else:
            return inner  # external link, just unwrap Wayback

    # 2. Absolute reference to snowchains.tripod.com
    if target_path is None:
        p = urllib.parse.urlparse(raw)
        if p.netloc and p.netloc.endswith(ORIGINAL_HOST):
            target_path = p.path or "/"
            if p.query:
                target_path += "?" + p.query
        elif p.netloc:
            # External absolute URL — leave alone
            return raw

    # 3. Root-relative reference
    if target_path is None and raw.startswith("/"):
        # Skip Wayback's own paths
        if raw.startswith("/web/") or raw.startswith("/_static/") or raw.startswith("/wayback/"):
            # try to recover the original URL the Wayback path was wrapping
            m = re.match(r"^/web/[^/]+/(https?://[^\s'\"]+)", raw)
            if m:
                inner = m.group(1)
                p2 = urllib.parse.urlparse(inner)
                if p2.netloc.endswith(ORIGINAL_HOST):
                    target_path = p2.path or "/"
                else:
                    return inner
            else:
                return raw
        else:
            target_path = raw

    # 4. Relative reference (resolve against current_path)
    if target_path is None:
        base = current_path.rsplit("/", 1)[0] + "/"
        joined = urllib.parse.urljoin(f"http://{ORIGINAL_HOST}{base}", raw)
        p = urllib.parse.urlparse(joined)
        if p.netloc.endswith(ORIGINAL_HOST):
            target_path = p.path or "/"
            if p.query:
                target_path += "?" + p.query
        else:
            return raw

    # Normalize directory-style URLs (ending in /) -> /index.html
    if target_path.endswith("/"):
        target_path += "index.html"
    elif target_path == "":
        target_path = "/index.html"

    # Build relative path from current document
    cur_dir = (current_path.rsplit("/", 1)[0] + "/") or "/"
    if cur_dir == "":
        cur_dir = "/"
    rel = relpath(target_path, cur_dir)
    return rel


def relpath(target: str, base_dir: str) -> str:
    """Compute target URL path as relative to base_dir (which ends in '/')."""
    t_parts = [x for x in target.split("/") if x]
    b_parts = [x for x in base_dir.split("/") if x]
    i = 0
    while i < len(t_parts) and i < len(b_parts) and t_parts[i] == b_parts[i]:
        i += 1
    up = [".."] * (len(b_parts) - i)
    down = t_parts[i:]
    rel = "/".join(up + down)
    if not rel:
        rel = "."
    return rel


def rewrite_html(html: str, current_path: str) -> str:
    def _attr_sub(m: re.Match) -> str:
        new = rewrite_url(m.group("url"), current_path)
        return f"{m.group('attr')}{m.group('quote')}{new}{m.group('quote')}"

    out = URL_ATTR_RE.sub(_attr_sub, html)

    def _css_sub(m: re.Match) -> str:
        new = rewrite_url(m.group("url"), current_path)
        q = m.group("quote") or ""
        return f"url({q}{new}{q})"

    out = CSS_URL_RE.sub(_css_sub, out)
    return out


# ---------- main loop ----------


def main() -> int:
    print(f"Loading CDX index from {CDX_PATH}...")
    latest = load_latest_per_url()
    print(f"Unique 200-status URLs: {len(latest)}")

    # Sort: HTML pages first (so any 404 mid-run still leaves us a browsable
    # core), then everything else
    items = sorted(
        latest.items(),
        key=lambda kv: (0 if "html" in kv[1]["mime"] else 1, kv[0]),
    )

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    manifest = ["local_path\turl_path\twayback_timestamp\twayback_url\tmime\tbytes_written"]

    saved = 0
    skipped = 0
    failed: list[tuple[str, str]] = []

    for url_path, info in items:
        local = path_to_local(url_path)
        if local.exists() and local.stat().st_size > 0:
            skipped += 1
            continue
        wb = wayback_url(info["timestamp"], info["original"])
        try:
            data = fetch(wb)
        except Exception as e:  # noqa: BLE001
            print(f"  FAIL {url_path}: {e}", file=sys.stderr)
            failed.append((url_path, str(e)))
            continue
        is_html = "html" in info["mime"].lower()
        if is_html:
            text = data.decode("utf-8", errors="replace")
            text = clean_html(text)
            text = rewrite_html(text, url_path)
            data = text.encode("utf-8")
        local.parent.mkdir(parents=True, exist_ok=True)
        local.write_bytes(data)
        saved += 1
        manifest.append(
            f"{local.relative_to(OUT_DIR.parent)}\t{url_path}\t{info['timestamp']}\t{wb}\t{info['mime']}\t{len(data)}"
        )
        if saved % 10 == 0:
            print(f"  ... saved {saved} so far")
        time.sleep(REQUEST_DELAY)

    MANIFEST_PATH.write_text("\n".join(manifest) + "\n")

    print()
    print(f"Saved:   {saved}")
    print(f"Skipped: {skipped} (already on disk)")
    print(f"Failed:  {len(failed)}")
    if failed:
        for u, e in failed:
            print(f"  - {u}: {e}")
    print(f"Manifest: {MANIFEST_PATH}")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
