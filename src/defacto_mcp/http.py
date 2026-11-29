"""HTTP layer for defacto_mcp — Chrome TLS impersonation required.

www.defacto.com.tr returns HTTP 403 to plain curl/httpx with a browser
UA (verified live 2026-11-27/29: 403 on the homepage and search pages
with plain curl), but answers HTTP 200 to curl-cffi chrome131
impersonation. The site is a server-rendered catalogue: search and
category pages embed a `data-documents` JSON blob per product card
(24 cards per page), the product detail page embeds a JS object with
prices, sizes + quantities, colours and pictures, the store locator
page embeds `window.STORES` (Cities + Stores JSON), and the category
directory is the public sitemap at /sharedxml/tr-tr/category.xml.
No login, no API key, no cookies needed. Requests are kept gentle
(one at a time, ~0.8s apart) and read-only.
"""
from __future__ import annotations

import time
from urllib.parse import quote_plus, urlparse

from curl_cffi import requests as _r

BASE = "https://www.defacto.com.tr"
TIMEOUT = 60.0
MIN_INTERVAL = 0.8  # seconds between requests — be polite

_HEADERS = {
    "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.8",
    "Referer": "https://www.defacto.com.tr/",
}
_last_fetch = 0.0


class DefactoError(RuntimeError):
    pass


_PROFILES = ("chrome131", "chrome120", "safari17_0")
_MAX_ATTEMPTS = 2  # one retry with the next profile
_RETRY_BACKOFF = 1.0  # seconds between attempts
_profile_idx = 0  # sticky: profile that last succeeded


def _request(url: str, headers: dict, timeout: float = TIMEOUT):
    """GET with fingerprint rotation.

    Starts at the sticky profile (chrome131 on a fresh process), retries
    once with the next profile on HTTP 403/429 or a transport error, then
    returns the last response (so the caller raises the specific 403/429
    error) or raises a network error if every attempt failed at the
    transport.
    """
    global _profile_idx
    last_exc: Exception | None = None
    for k in range(_MAX_ATTEMPTS):
        profile = _PROFILES[(_profile_idx + k) % len(_PROFILES)]
        try:
            resp = _r.get(url, impersonate=profile, headers=headers, timeout=timeout)
        except Exception as e:
            last_exc = e
            if k + 1 < _MAX_ATTEMPTS:
                time.sleep(_RETRY_BACKOFF)
                continue
            raise DefactoError(f"network error fetching {url}: {e}") from e
        if resp.status_code in (403, 429):
            if k + 1 < _MAX_ATTEMPTS:
                time.sleep(_RETRY_BACKOFF)
                continue
            return resp
        _profile_idx = (_profile_idx + k) % len(_PROFILES)
        return resp
    raise DefactoError(f"network error fetching {url}: {last_exc}") from last_exc


def _get_resp(url: str, headers: dict | None = None, timeout: float = TIMEOUT):
    """Rate-limited GET returning the raw response (no status checks)."""
    global _last_fetch
    wait = MIN_INTERVAL - (time.monotonic() - _last_fetch)
    if wait > 0:
        time.sleep(wait)
    try:
        resp = _request(url, headers or _HEADERS, timeout=timeout)
    except DefactoError:
        raise
    except Exception as e:
        raise DefactoError(f"network error fetching {url}: {e}") from e
    finally:
        _last_fetch = time.monotonic()
    return resp


def _get(url: str, headers: dict | None = None, timeout: float = TIMEOUT) -> str:
    resp = _get_resp(url, headers, timeout=timeout)
    if resp.status_code == 403:
        raise DefactoError(
            "defacto.com.tr refused the request (HTTP 403, bot wall) — try again later"
        )
    if resp.status_code == 429:
        raise DefactoError(
            "defacto.com.tr rate-limited the request (HTTP 429) — try again later"
        )
    if resp.status_code == 404:
        raise DefactoError(f"page not found (HTTP 404): {url}")
    if resp.status_code != 200:
        raise DefactoError(f"unexpected HTTP {resp.status_code} fetching {url}")
    return resp.text


def fetch_search_html(query: str, page: int = 1) -> str:
    """Search results as a server-rendered HTML page (/arama?q=…).

    24 product cards per page (`data-documents` JSON each) plus a
    hidden `totalCount` input. A nonsense query does NOT 404 — the
    site answers HTTP 200 with generic fallback products (verified
    live 2026-11-29: q=zzzzqqq returns 212 unrelated products); the
    parser marks such a page exact_match=false by checking whether
    any product name contains the query.
    """
    url = f"{BASE}/arama?q={quote_plus(query)}"
    if page > 1:
        url += f"&page={page}"
    return _get(url)


def fetch_category_html(slug: str, page: int = 1) -> str:
    """One category's product list as a server-rendered HTML page.

    slug: a site path from defacto_list_categories, e.g.
    "/kadin-elbise". Same card markup as search (24 per page,
    ?page=N). Unknown slugs 404.
    """
    path = slug.strip()
    if path.startswith("http"):
        parsed = urlparse(path)
        if "defacto.com.tr" not in parsed.netloc:
            raise DefactoError("category must be a defacto.com.tr URL or path")
        path = parsed.path
    if not path.startswith("/"):
        path = "/" + path
    url = f"{BASE}{path}"
    if page > 1:
        url += f"?page={page}"
    return _get(url)


def fetch_product_html(product: str) -> str:
    """Product detail page HTML.

    product: a full defacto.com.tr product URL or a site path, e.g.
    "/100-pamuk-bisiklet-yaka-kolsuz-midi-elbise-3511234" (the
    trailing "-<id>" is the product variant id — find one with
    defacto_search_products first).
    """
    path = product.strip()
    if path.startswith("http"):
        parsed = urlparse(path)
        if "defacto.com.tr" not in parsed.netloc:
            raise DefactoError("product must be a defacto.com.tr URL or path")
        path = parsed.path
    if not path.startswith("/"):
        path = "/" + path
    if not path.rsplit("-", 1)[-1].isdigit():
        raise DefactoError(
            "product must be a product URL/path ending in '-<id>' "
            "(find one with defacto_search_products first)"
        )
    return _get(f"{BASE}{path}")


def fetch_categories_xml() -> str:
    """The public category sitemap (/sharedxml/tr-tr/category.xml)."""
    return _get(f"{BASE}/sharedxml/tr-tr/category.xml", timeout=90.0)


def fetch_stores_html() -> str:
    """The store locator page (/magazalar) — embeds window.STORES."""
    return _get(f"{BASE}/magazalar", timeout=90.0)


def fetch_home_html() -> str:
    return _get(f"{BASE}/")


def health_check() -> dict:
    """Two polite probes of the source site (home page + one search).

    Returns {"status": "ok"|"blocked"|"error", "http_status": int|None,
    "url": ..., "detail": ...}. Used by the `defacto_health` tool.
    """
    url = f"{BASE}/"
    try:
        fetch_home_html()
        fetch_search_html("elbise", page=1)
    except DefactoError as e:
        msg = str(e)
        if "403" in msg:
            return {"status": "blocked", "http_status": 403, "url": url, "detail": msg}
        if "429" in msg:
            return {"status": "blocked", "http_status": 429, "url": url, "detail": msg}
        return {"status": "error", "http_status": None, "url": url, "detail": msg}
    return {"status": "ok", "http_status": 200, "url": url}
