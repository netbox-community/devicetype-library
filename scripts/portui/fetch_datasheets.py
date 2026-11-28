#!/usr/bin/env python3
"""
Stage 2: Public Search & Datasheet Cache.
Discovers and downloads official switch datasheets without requiring private API keys.

Fallback chain:
  1. Direct URL (--url)
  2. Configured search API backends (SEARXNG_URL, GOOGLE_API_KEY + GOOGLE_CSE_ID)
  3. Vendor-direct collateral resolvers (e.g. Cisco product/datasheet pages)
  4. DuckDuckGo HTML search (with explicit CAPTCHA detection)
  5. Bing RSS + HTML search fallback (with /ck/a URL decoding)
  6. Internet Archive (archive.org) PDF search fallback
"""
import argparse
import base64
import html as html_lib
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from typing import List, Optional, Tuple


USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)


def _http_get(url: str, timeout: int = 12, extra_headers: Optional[dict] = None) -> Tuple[int, bytes, str]:
    """Perform an HTTP GET request and return (status_code, raw_bytes, final_url)."""
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/pdf,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }
    if extra_headers:
        headers.update(extra_headers)
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read(), resp.geturl()
    except urllib.error.HTTPError as e:
        if e.code == 403:
            # Some vendor WAFs (e.g. Akamai on cisco.com) block Python's TLS fingerprint; retry via curl.
            proc = subprocess.run(
                ["curl", "-sL", "--max-time", str(timeout), "-w", "\n%{http_code}\n%{url_effective}", url],
                capture_output=True,
                check=False,
            )
            if proc.returncode == 0 and proc.stdout:
                parts = proc.stdout.rsplit(b"\n", 2)
                if len(parts) == 3:
                    body, code_b, eff_url_b = parts
                    return int(code_b.decode("ascii", errors="ignore") or 0), body, eff_url_b.decode("utf-8", errors="ignore")
        raise


def _is_relevant_doc_url(url: str) -> bool:
    """Filter out generic homepages, login portals, and search-engine internal links."""
    lower = url.lower()
    if any(skip in lower for skip in ("bing.com", "microsoft.com", "duckduckgo.com", "wikipedia.org", "netacad.com")):
        return False
    return lower.endswith(".pdf") or "datasheet" in lower or "collateral" in lower or "/pdf" in lower


def resolve_pdf_from_html(page_url: str) -> List[str]:
    """If a candidate URL is an HTML datasheet/product page, extract linked PDF URLs."""
    try:
        status, raw, final_url = _http_get(page_url, timeout=12)
        if status != 200 or raw.startswith(b"%PDF"):
            return [page_url] if raw.startswith(b"%PDF") else []
        text = raw.decode("utf-8", errors="ignore")
        hrefs = re.findall(r'href=["\']([^"\']+\.pdf(?:\?[^"\']*)?)["\']', text, re.IGNORECASE)
        pdfs = []
        for href in hrefs:
            abs_url = urllib.parse.urljoin(final_url, href)
            if abs_url not in pdfs:
                pdfs.append(abs_url)
        pdfs.sort(key=lambda u: ("datasheet" not in u.lower(), len(u)))
        return pdfs
    except Exception:
        return []


def search_vendor_direct(vendor: str, series: str) -> List[str]:
    """Attempt vendor-specific product/collateral page resolution."""
    v_lower = vendor.lower()
    s_slug = re.sub(r"[^a-z0-9]+", "-", series.lower()).strip("-")
    candidates: List[str] = []

    if "cisco" in v_lower:
        index_urls = [
            f"https://www.cisco.com/c/en/us/products/switches/{s_slug}-series-switches/index.html",
            f"https://www.cisco.com/c/en/us/products/switches/{s_slug}-switches/index.html",
        ]
        for idx_url in index_urls:
            try:
                status, raw, final_url = _http_get(idx_url, timeout=12)
                if status != 200:
                    continue
                text = raw.decode("utf-8", errors="ignore")
                ds_pages = re.findall(
                    r'href=["\']([^"\']*datasheet[^"\']*\.(?:html|pdf))["\']',
                    text,
                    re.IGNORECASE,
                )
                for p in ds_pages:
                    abs_url = urllib.parse.urljoin(final_url, p)
                    if abs_url.lower().endswith(".pdf"):
                        candidates.append(abs_url)
                    else:
                        candidates.extend(resolve_pdf_from_html(abs_url))
                if candidates:
                    break
            except Exception:
                continue

    return list(dict.fromkeys(candidates))


def search_duckduckgo_pdf(query: str, max_results: int = 5) -> List[str]:
    """Query DuckDuckGo HTML search for PDF documents, detecting bot/CAPTCHA challenges."""
    encoded_query = urllib.parse.quote_plus(f"{query} filetype:pdf")
    url = f"https://html.duckduckgo.com/html/?q={encoded_query}"

    try:
        status, raw, _ = _http_get(url, timeout=10)
        html = raw.decode("utf-8", errors="ignore")
        if status == 202 or "anomaly-modal" in html or "bots use DuckDuckGo" in html:
            print("  [DuckDuckGo] Blocked by bot/CAPTCHA challenge (HTTP 202). Falling back...")
            return []

        raw_links = re.findall(r'<a class="result__url" href="([^"]+)"', html)
        if not raw_links:
            raw_links = [
                urllib.parse.unquote(l)
                for l in re.findall(r'href="//duckduckgo\.com/l/\?uddg=([^"&]+)', html)
            ]

        pdf_urls = []
        for link in raw_links:
            if not link.startswith("http"):
                link = f"https:{link}" if link.startswith("//") else f"https://{link}"
            if _is_relevant_doc_url(link):
                pdf_urls.append(link)
                if len(pdf_urls) >= max_results:
                    break
        return pdf_urls
    except Exception as e:
        print(f"  [DuckDuckGo] Error: {e}")
        return []


def _decode_bing_ck_url(ck_url: str) -> Optional[str]:
    """Decode Bing's /ck/a?...&u=a1<base64> redirect URL."""
    qs = urllib.parse.parse_qs(urllib.parse.urlparse(ck_url).query)
    if "u" not in qs:
        return None
    u_val = qs["u"][0]
    if not u_val.startswith("a1"):
        return None
    b64 = u_val[2:]
    b64 += "=" * (-len(b64) % 4)
    try:
        decoded = base64.urlsafe_b64decode(b64).decode("utf-8", errors="ignore")
        return decoded if decoded.startswith("http") else None
    except Exception:
        return None


def search_bing_pdf(query: str, max_results: int = 5) -> List[str]:
    """Query Bing RSS and HTML endpoints as a public search fallback."""
    results: List[str] = []

    try:
        rss_url = f"https://www.bing.com/search?q={urllib.parse.quote_plus(query + ' filetype:pdf')}&format=rss"
        status, raw, _ = _http_get(rss_url, timeout=10)
        if status == 200 and b"<rss" in raw:
            root = ET.fromstring(raw.decode("utf-8", errors="ignore"))
            for item in root.findall("./channel/item"):
                link = item.findtext("link") or ""
                if _is_relevant_doc_url(link) and link not in results:
                    results.append(link)
    except Exception as e:
        print(f"  [Bing RSS] Error: {e}")

    if len(results) < max_results:
        try:
            html_url = f"https://www.bing.com/search?q={urllib.parse.quote_plus(query + ' pdf')}&setlang=en"
            status, raw, _ = _http_get(html_url, timeout=10, extra_headers={"Cookie": "SRCHHPGUSR=ADLT=OFF&NRSLT=20;"})
            clean = html_lib.unescape(raw.decode("utf-8", errors="ignore"))
            for ck in re.findall(r'href=["\'](https?://(?:www\.)?bing\.com/ck/a[^"\']+)["\']', clean):
                real = _decode_bing_ck_url(ck)
                if real and _is_relevant_doc_url(real) and real not in results:
                    results.append(real)
        except Exception as e:
            print(f"  [Bing HTML] Error: {e}")

    if not results:
        print("  [Bing] No relevant datasheet/PDF links returned (only generic results).")
    return results[:max_results]


def search_archive_org_pdf(vendor: str, series: str, max_results: int = 5) -> List[str]:
    """Search Internet Archive (archive.org) for switch datasheets/manuals in PDF format."""
    series_clean = series.replace("-", " ")
    q = f'title:({series_clean}) AND "{vendor}" AND mediatype:texts'
    url = f"https://archive.org/advancedsearch.php?q={urllib.parse.quote_plus(q)}&fl[]=identifier,title&rows=15&output=json"
    scored_urls: List[Tuple[int, str]] = []
    try:
        status, raw, _ = _http_get(url, timeout=12)
        if status != 200:
            return []
        docs = json.loads(raw.decode("utf-8")).get("response", {}).get("docs", [])
        for doc in docs:
            ident = doc.get("identifier")
            title = (doc.get("title") or "").lower()
            if not ident:
                continue
            meta_url = f"https://archive.org/metadata/{ident}/files"
            _, m_raw, _ = _http_get(meta_url, timeout=10)
            files = json.loads(m_raw.decode("utf-8")).get("result", [])
            for f in files:
                fname = f.get("name", "")
                if not fname.lower().endswith(".pdf"):
                    continue
                fl = fname.lower()
                score = 0
                if "datasheet" in fl or "datasheet" in title or "data sheet" in title:
                    score += 10
                if "hardware" in fl or "hardware" in title or "manual" in title:
                    score += 5
                if any(bad in fl or bad in title for bad in ("release", "auto smartports", "software", "command")):
                    score -= 10
                scored_urls.append((score, f"https://archive.org/download/{ident}/{urllib.parse.quote(fname)}"))
                break
    except Exception as e:
        print(f"  [Archive.org] Error: {e}")

    scored_urls.sort(key=lambda x: x[0], reverse=True)
    return [u for _, u in scored_urls[:max_results]]


def search_api_backends(query: str, max_results: int = 5) -> List[str]:
    """Use optional search API backends if configured via environment variables."""
    results: List[str] = []

    searx_url = os.environ.get("SEARXNG_URL")
    if searx_url:
        try:
            u = f"{searx_url.rstrip('/')}/search?q={urllib.parse.quote_plus(query + ' filetype:pdf')}&format=json"
            _, raw, _ = _http_get(u, timeout=10)
            for item in json.loads(raw.decode("utf-8")).get("results", []):
                link = item.get("url", "")
                if link and link not in results:
                    results.append(link)
        except Exception as e:
            print(f"  [SearXNG] Error: {e}")

    google_key = os.environ.get("GOOGLE_API_KEY")
    google_cx = os.environ.get("GOOGLE_CSE_ID")
    if google_key and google_cx and not results:
        try:
            u = (
                "https://www.googleapis.com/customsearch/v1?"
                + urllib.parse.urlencode({"key": google_key, "cx": google_cx, "q": f"{query} filetype:pdf"})
            )
            _, raw, _ = _http_get(u, timeout=10)
            for item in json.loads(raw.decode("utf-8")).get("items", []):
                link = item.get("link", "")
                if link and link not in results:
                    results.append(link)
        except Exception as e:
            print(f"  [Google CSE] Error: {e}")

    return results[:max_results]


def download_pdf(url: str, dest_path: str) -> bool:
    """Download PDF file (resolving HTML datasheet pages if needed) and verify %PDF header."""
    urls_to_try = [url] if url.lower().endswith(".pdf") else [url] + resolve_pdf_from_html(url)
    os.makedirs(os.path.dirname(dest_path), exist_ok=True)

    for target in urls_to_try:
        try:
            _, content, _ = _http_get(target, timeout=20)
            if not content.startswith(b"%PDF"):
                continue
            with open(dest_path, "wb") as out_file:
                out_file.write(content)
            return True
        except Exception as e:
            print(f"  Error downloading {target}: {e}")
    return False


def _save_manifest(manifest_path: str, manifest: dict, key: str, vendor: str, series: str, url: str, dest_path: str):
    manifest[key] = {
        "vendor": vendor,
        "series": series,
        "url": url,
        "path": dest_path,
    }
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)


def fetch_series_datasheet(
    vendor: str,
    series: str,
    direct_url: Optional[str] = None,
    custom_query: Optional[str] = None,
    force: bool = False,
    interactive: bool = False,
    cache_dir: str = "data/datasheets",
) -> Optional[str]:
    series_slug = re.sub(r"[^a-zA-Z0-9_-]", "-", series).lower()
    vendor_clean = re.sub(r"[^a-zA-Z0-9_-]", "-", vendor)
    dest_path = os.path.join(cache_dir, vendor_clean, f"{series_slug}.pdf")
    manifest_path = os.path.join(cache_dir, "manifest.json")

    manifest = {}
    if os.path.exists(manifest_path):
        try:
            with open(manifest_path, "r", encoding="utf-8") as f:
                manifest = json.load(f)
        except Exception:
            manifest = {}

    entry_key = f"{vendor}::{series}"
    if not force and os.path.exists(dest_path) and entry_key in manifest:
        print(f"Found cached datasheet for {entry_key}: {dest_path}")
        return dest_path

    if direct_url:
        print(f"Downloading from direct URL: {direct_url}")
        if download_pdf(direct_url, dest_path):
            _save_manifest(manifest_path, manifest, entry_key, vendor, series, direct_url, dest_path)
            print(f"Successfully cached datasheet to {dest_path}")
            return dest_path
        print(f"Failed to download a valid PDF from {direct_url}")
        return None

    query = custom_query or f"{vendor} {series} switch datasheet"
    print(f"Searching for datasheet: '{query}' ...")

    strategies = [
        ("Configured API", lambda: search_api_backends(query)),
        ("Vendor Direct", lambda: search_vendor_direct(vendor, series)),
        ("DuckDuckGo", lambda: search_duckduckgo_pdf(query)),
        ("Bing", lambda: search_bing_pdf(query)),
        ("Archive.org", lambda: search_archive_org_pdf(vendor, series)),
    ]

    for name, fn in strategies:
        print(f"Trying {name}...")
        found = fn()
        if found:
            print(f"  [{name}] Found {len(found)} candidate(s).")
            for u in found:
                print(f"  Attempting download: {u}")
                if download_pdf(u, dest_path):
                    _save_manifest(manifest_path, manifest, entry_key, vendor, series, u, dest_path)
                    print(f"Successfully cached datasheet to {dest_path}")
                    return dest_path

    if interactive and sys.stdin.isatty():
        user_url = input("Automated search could not download a PDF. Enter PDF/datasheet URL (or leave blank to abort): ").strip()
        if user_url and download_pdf(user_url, dest_path):
            _save_manifest(manifest_path, manifest, entry_key, vendor, series, user_url, dest_path)
            print(f"Successfully cached datasheet to {dest_path}")
            return dest_path

    print("No downloadable PDF found via automated fallbacks. Provide a URL with --url or use Antigravity web search.")
    return None


def main():
    parser = argparse.ArgumentParser(description="Fetch and cache switch datasheets.")
    parser.add_argument("--vendor", required=True, help="Vendor name (e.g. HPE, Cisco)")
    parser.add_argument("--series", required=True, help="Series name (e.g. Aruba-6100, Catalyst-2960)")
    parser.add_argument("--url", help="Direct URL to datasheet PDF or HTML page if known")
    parser.add_argument("--query", help="Override the default search query")
    parser.add_argument("--force", action="store_true", help="Re-download even if cached")
    parser.add_argument("--interactive", action="store_true", help="Prompt for URL if automated search fails")
    args = parser.parse_args()

    pdf_path = fetch_series_datasheet(
        args.vendor,
        args.series,
        direct_url=args.url,
        custom_query=args.query,
        force=args.force,
        interactive=args.interactive,
    )
    if pdf_path:
        print(f"Ready: {pdf_path}")
    else:
        sys.exit(1)


if __name__ == "__main__":
    main()
