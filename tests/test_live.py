"""Live tests for defacto_mcp — hit the real site (read-only, polite).

Run with:  python -m pytest tests/test_live.py -v
Skipped automatically when the site is unreachable (network error).
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from defacto_mcp import http as H  # noqa: E402
from defacto_mcp import parse as P  # noqa: E402


def _live_or_skip():
    try:
        H.fetch_home_html()
    except H.DefactoError as e:
        pytest.skip(f"defacto.com.tr unreachable: {e}")


def test_live_search():
    _live_or_skip()
    res = P.parse_listing_html(H.fetch_search_html("elbise", page=1), query="elbise")
    assert res["exact_match"] is True
    assert res["total"] > 100
    assert res["page_count"] >= 5
    assert len(res["products"]) >= 10
    assert all(p["price_try"] and p["price_try"] > 0 for p in res["products"])
    assert all(p["url"] for p in res["products"])


def test_live_search_page2_differs():
    _live_or_skip()
    p1 = P.parse_listing_html(H.fetch_search_html("elbise", page=1), query="elbise")
    p2 = P.parse_listing_html(H.fetch_search_html("elbise", page=2), query="elbise")
    ids1 = {p["product_id"] for p in p1["products"]}
    ids2 = {p["product_id"] for p in p2["products"]}
    assert not ids1 & ids2  # pages must not repeat products


def test_live_search_nomatch():
    _live_or_skip()
    res = P.parse_listing_html(H.fetch_search_html("zzzzqqq", page=1), query="zzzzqqq")
    assert res["exact_match"] is False


def test_live_product_detail():
    _live_or_skip()
    res = P.parse_listing_html(H.fetch_search_html("elbise", page=1), query="elbise")
    url = res["products"][0]["url"]
    d = P.parse_product_page(H.fetch_product_html(url), url)
    assert d["name"]
    assert d["price_try"] and d["price_try"] > 0
    assert d["sizes"]
    assert d["images"]
    assert d["category"]


def test_live_categories():
    _live_or_skip()
    res = P.parse_categories_xml(H.fetch_categories_xml())
    assert res["total"] >= 200
    names = [d["name"] for d in res["departments"]]
    assert "Kadın" in names and "Erkek" in names
    assert any(
        c["slug"] == "kadin-tesettur-elbise"
        for d in res["departments"]
        for c in d["categories"]
    )


def test_live_category_products():
    _live_or_skip()
    res = P.parse_listing_html(H.fetch_category_html("/kadin-elbise", page=1))
    assert res["total"] > 10
    assert len(res["products"]) >= 10


def test_live_stores():
    _live_or_skip()
    res = P.parse_stores_html(H.fetch_stores_html())
    assert res["total"] > 100
    assert len(res["cities"]) >= 60
    istanbul = [s for s in res["stores"] if s["city"] == "İstanbul"]
    assert istanbul
    assert all(s["address"] for s in res["stores"][:20])


def test_live_health():
    _live_or_skip()
    assert H.health_check()["status"] == "ok"
