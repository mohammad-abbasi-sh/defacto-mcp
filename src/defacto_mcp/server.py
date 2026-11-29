"""MCP server: unofficial read-only access to DeFacto (defacto.com.tr) —
Türkiye's big fashion retailer (500+ stores in 100 countries,
founded 2004): product search, product detail, the category
directory, one category's products, price statistics and the store
locator."""
from __future__ import annotations

import json
import statistics
from datetime import datetime, timezone

from mcp.server.fastmcp import FastMCP

from . import http as _http
from . import parse as _P

mcp = FastMCP("defacto-mcp")

INSTRUCTIONS = """\
Unofficial read-only MCP server for DeFacto (www.defacto.com.tr) — \
Türkiye's big fashion retailer (500+ stores in 100 countries, \
founded 2004): product search (defacto_search_products), full \
product detail with sizes + per-size stock, colours, pictures, \
description, attributes and review summary \
(defacto_get_product), the category directory \
(defacto_list_categories), one category's products \
(defacto_category_products), price statistics over a search \
(defacto_price_stats) and the store locator \
(defacto_list_stores). Search and category listings are parsed \
from the server-rendered pages (24 products per page, each card \
carrying a data-documents JSON blob with prices, campaign price, \
sizes and stock). A nonsense query returns HTTP 200 with generic \
fallback products — exact_match is false then, check the flag \
before treating results as matches. Detail pages are parsed from \
the embedded JS object (list / discounted / campaign prices, \
per-size quantities, colour variants, pictures, description and \
the Ürün Bilgileri attributes). The average star rating and \
review texts load client-side and are not in the server HTML. \
Prices are live and can move with campaigns; the effective price \
is the campaign price when present. No login, no API key. \
Read-only; transport uses Chrome TLS impersonation (plain requests \
are refused with HTTP 403); requests are spaced ~0.8s apart. \
Built by Mohammad Abbasi (mohammad-abbasi-sh) — \
https://almanibama.ir · https://mabbasi.ir — Turkey MCP factory.\
"""

_SOURCE = "www.defacto.com.tr"
_DISCLAIMER = (
    "Unofficial read-only DeFacto data from the site's public pages; "
    "verify prices and availability on the official site before "
    "buying — prices move with campaigns."
)


def _envelope() -> dict:
    return {
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "source": _SOURCE,
        "disclaimer": _DISCLAIMER,
    }


def _ok(payload: dict) -> str:
    return json.dumps({**_envelope(), **payload}, ensure_ascii=False)


def _err(e: Exception) -> str:
    return _ok({"error": str(e)})


def _limit(limit: int) -> int:
    try:
        limit = int(limit)
    except (TypeError, ValueError):
        limit = 10
    return max(1, min(limit, 50))


def _page(page: int) -> int:
    try:
        page = int(page)
    except (TypeError, ValueError):
        page = 1
    return max(1, page)


@mcp.tool()
def defacto_search_products(query: str, page: int = 1, limit: int = 10) -> str:
    """Search DeFacto products by keyword (Turkish).

    query: e.g. "elbise" (dress), "kot pantolon", "mont". page: result
    page (24 products per page, default 1). limit: how many of the
    page to return (1-50, default 10). Returns each product's name,
    id, current and list price in TRY, computed discount %, campaign
    info, colour, category, sizes, stock and URL. A nonsense query
    returns HTTP 200 with generic fallback products — exact_match is
    false then; check the flag before treating results as matches."""
    try:
        query = (query or "").strip()
        if not query:
            raise ValueError("query must not be empty")
        raw = _http.fetch_search_html(query, _page(page))
        res = _P.parse_listing_html(raw, query=query)
        res["page"] = _page(page)
        res["products"] = res["products"][: _limit(limit)]
        res["count"] = len(res["products"])
        return _ok(res)
    except (ValueError, _http.DefactoError) as e:
        return _err(e)


@mcp.tool()
def defacto_get_product(product: str) -> str:
    """Full detail of one DeFacto product.

    product: a full defacto.com.tr product URL or site path, e.g.
    "https://www.defacto.com.tr/100-pamuk-bisiklet-yaka-kolsuz-midi-elbise-3511234"
    (the trailing "-<id>" is the product variant id — find one with
    defacto_search_products first). Returns name, product code,
    category breadcrumb, colour, season, list / discounted / campaign
    prices in TRY, sizes with per-size stock, colour variants,
    description, the Ürün Bilgileri attributes, review count and fit
    percentages, and image URLs."""
    try:
        value = (product or "").strip()
        if not value:
            raise ValueError("product must not be empty")
        page = _http.fetch_product_html(value)
        url = value if value.startswith("http") else _P.BASE + (
            value if value.startswith("/") else "/" + value
        )
        return _ok(_P.parse_product_page(page, url))
    except (ValueError, _http.DefactoError) as e:
        return _err(e)


@mcp.tool()
def defacto_list_categories() -> str:
    """DeFacto's full category directory, grouped by department.

    Returns departments (Kadın, Erkek, Kız Çocuk, Erkek Çocuk, Kız
    Bebek, Erkek Bebek, Bebek, Ev, ...) with their categories, each
    with its Turkish name (derived from the slug), slug and URL. Use
    a category's slug or URL with defacto_category_products. No
    arguments."""
    try:
        cats = _P.parse_categories_xml(_http.fetch_categories_xml())
        return _ok(cats)
    except (ValueError, _http.DefactoError) as e:
        return _err(e)


@mcp.tool()
def defacto_category_products(
    category: str, page: int = 1, limit: int = 10
) -> str:
    """Products of one DeFacto category.

    category: a category slug, site path or URL from
    defacto_list_categories, e.g. "/kadin-tesettur-elbise" or
    "kadin-tesettur-elbise". Top-level landing slugs such as
    "/kadin-elbise" also work even though they are not in the
    sitemap list. page: result page (24 products per page, default
    1). limit: how many of the page to return (1-50, default 10)."""
    try:
        path = _P.resolve_category(category)
        raw = _http.fetch_category_html(path, _page(page))
        res = _P.parse_listing_html(raw)
        res["category"] = path
        res["page"] = _page(page)
        res["products"] = res["products"][: _limit(limit)]
        res["count"] = len(res["products"])
        return _ok(res)
    except (ValueError, _http.DefactoError) as e:
        return _err(e)


@mcp.tool()
def defacto_price_stats(query: str) -> str:
    """Price statistics for a DeFacto search (first 24 results).

    query: e.g. "elbise". Returns the search total, the number of
    products analysed, min / median / mean / max price in TRY, how
    many are on campaign and the average discount, and the most
    common categories. Use it to answer "how much does X cost at
    DeFacto?" without paging through listings."""
    try:
        query = (query or "").strip()
        if not query:
            raise ValueError("query must not be empty")
        raw = _http.fetch_search_html(query, 1)
        res = _P.parse_listing_html(raw, query=query)
        products = res["products"]
        prices = [p["price_try"] for p in products if p["price_try"] is not None]
        if not products:
            return _ok(
                {
                    "query": query,
                    "exact_match": res["exact_match"],
                    "total": res["total"],
                    "analysed": 0,
                    "note": "no products on the first page",
                }
            )
        discounted = [p for p in products if p["discount_pct"]]
        cats: dict[str, int] = {}
        for p in products:
            if p["category"]:
                cats[p["category"]] = cats.get(p["category"], 0) + 1
        out: dict = {
            "query": query,
            "exact_match": res["exact_match"],
            "total": res["total"],
            "analysed": len(products),
        }
        if prices:
            out.update(
                {
                    "min_try": min(prices),
                    "median_try": round(statistics.median(prices), 2),
                    "mean_try": round(statistics.mean(prices), 2),
                    "max_try": max(prices),
                    "cheapest": min(products, key=lambda p: p["price_try"] or 1e18)["name"],
                    "most_expensive": max(products, key=lambda p: p["price_try"] or 0)["name"],
                }
            )
        out.update(
            {
                "discounted_count": len(discounted),
                "avg_discount_pct": round(
                    statistics.mean(p["discount_pct"] for p in discounted), 1
                )
                if discounted
                else None,
                "top_categories": sorted(cats.items(), key=lambda kv: -kv[1])[:5],
            }
        )
        return _ok(out)
    except (ValueError, _http.DefactoError) as e:
        return _err(e)


@mcp.tool()
def defacto_list_stores(city: str | None = None, limit: int = 20) -> str:
    """DeFacto stores in Turkey (and abroad) from the store locator.

    city: optional Turkish city name to filter by, e.g. "İstanbul",
    "Ankara", "İzmir" (substring match, case-insensitive). limit: how
    many stores to return (1-50, default 20). Returns each store's
    name, city, address, phone, opening/closing hours, latitude and
    longitude, and its page URL — plus the full list of cities the
    locator covers."""
    try:
        res = _P.parse_stores_html(_http.fetch_stores_html())
        stores = res["stores"]
        if city:
            folded = _P._tr_fold(city.strip())
            stores = [
                s
                for s in stores
                if s.get("city") and folded in _P._tr_fold(s["city"])
            ]
        total = len(stores)
        stores = stores[: _limit(limit)]
        return _ok(
            {
                "city": city,
                "total": total,
                "count": len(stores),
                "cities": res["cities"],
                "stores": stores,
            }
        )
    except (ValueError, _http.DefactoError) as e:
        return _err(e)


@mcp.tool()
def defacto_health() -> str:
    """Check whether DeFacto is reachable right now.

    Returns status ok (HTTP 200), blocked (HTTP 403/429 — bot wall or
    rate limit) or error, plus the HTTP status and the probed URL.
    Two polite requests (home page + one search); it fetches no
    product detail."""
    return _ok(_http.health_check())


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    import sys

    sys.exit(main())
