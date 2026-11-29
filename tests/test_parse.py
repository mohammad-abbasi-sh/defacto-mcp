"""Offline tests for defacto_mcp parsers (recorded fixtures, no network).

Fixtures (recorded 2026-11-29 from www.defacto.com.tr, trimmed to the
fragments the parsers read; the site's own Google Maps / Firebase keys
were never in the trimmed fixtures):
- search-elbise.html — /arama?q=elbise page 1 (first 8 product cards;
  totalCount 716, 24 per page, 30 pages). One card per page is the
  empty "freeItem" promo card (Name "") and is skipped.
- search-nomatch.html — /arama?q=zzzzqqq (first 8 cards; the site
  answers HTTP 200 with 212 generic fallback products — exact_match
  must be False).
- category-kadin-elbise.html — /kadin-elbise (first 8 cards;
  totalCount 73, 4 pages).
- product-3511234.html — "%100 Pamuk Bisiklet Yaka Kolsuz Mıdı
  Elbise" detail page (detail JS blob + description + Ürün Bilgileri
  + review summary + breadcrumb var).
- category.xml — the category sitemap, trimmed to 30 URLs.
- stores.html — /magazalar window.STORES blob, trimmed to the first
  6 stores (Cities kept, 67 cities).

Run with:  python -m pytest tests/test_parse.py -v
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from defacto_mcp import parse as P  # noqa: E402

FIX = Path(__file__).resolve().parent / "fixtures"


def _read(name: str) -> str:
    return (FIX / name).read_text(encoding="utf-8")


# --- prices -----------------------------------------------------------------

def test_parse_tr_price():
    assert P.parse_tr_price("1.099,99 TL") == 1099.99
    assert P.parse_tr_price("989,99 TL") == 989.99
    assert P.parse_tr_price("649.99") == 649.99
    assert P.parse_tr_price(None) is None
    assert P.parse_tr_price("") is None


# --- search listing ----------------------------------------------------------

def test_search_listing():
    res = P.parse_listing_html(_read("search-elbise.html"), query="elbise")
    assert res["exact_match"] is True
    assert res["total"] == 716
    assert res["page_count"] == 30
    assert res["page_size"] == 24
    assert len(res["products"]) == 7  # 8 cards, 1 empty freeItem promo
    first = res["products"][0]
    assert first["name"] == "%100 Pamuk Uzun Kollu Poplin Maxi Elbise"
    assert first["list_price_try"] == 1699.99
    assert first["price_try"] == 816.0
    assert first["discount_pct"] == 52.0
    assert first["color"] == "Haki"
    assert first["category"] == "Tesettür Elbise"
    assert first["sizes"] == ["38", "42"]
    assert first["stock"] == 14
    assert first["url"].endswith("-3494968")
    assert first["image"].startswith("https://dfcdn.defacto.com.tr/2/")
    # a product without a campaign keeps list price as effective price
    plain = [p for p in res["products"] if p["campaign_price_try"] is None]
    assert plain
    assert plain[0]["price_try"] == plain[0]["list_price_try"]
    assert plain[0]["discount_pct"] is None


def test_search_nomatch_is_not_exact():
    res = P.parse_listing_html(_read("search-nomatch.html"), query="zzzzqqq")
    assert res["exact_match"] is False
    assert res["total"] == 212
    assert len(res["products"]) == 7
    assert not any("zzzzqqq" in p["name"].casefold() for p in res["products"])


def test_listing_without_cards_raises():
    try:
        P.parse_listing_html("<html><body>no cards here</body></html>", query="elbise")
    except ValueError as e:
        assert "no product cards" in str(e)
    else:
        raise AssertionError("expected ValueError")


# --- category listing ---------------------------------------------------------

def test_category_listing():
    res = P.parse_listing_html(_read("category-kadin-elbise.html"))
    assert res["exact_match"] is True
    assert res["total"] == 73
    assert res["page_count"] == 4
    assert len(res["products"]) == 7
    assert all(p["name"] for p in res["products"])


# --- product detail -----------------------------------------------------------

def test_product_detail():
    d = P.parse_product_page(
        _read("product-3511234.html"),
        "https://www.defacto.com.tr/100-pamuk-bisiklet-yaka-kolsuz-midi-elbise-3511234",
    )
    assert d["name"] == "%100 Pamuk Bisiklet Yaka Kolsuz Mıdı Elbise"
    assert d["code"] == "I5054AX26AUBK81"
    assert d["main_code"] == "I5054AXBK81"
    assert d["category"] == "Kadın>Giyim>Elbise"
    assert d["color"] == "Siyah"
    assert d["season"] == "26AU"
    assert d["list_price_try"] == 1499.99
    assert d["campaign_price_try"] == 719.99
    assert d["price_try"] == 719.99
    assert d["discount_pct"] == 52.0
    assert d["campaign"] == "Sepette"
    assert d["sizes"] == [
        {"size": "36", "stock": 63},
        {"size": "38", "stock": 33},
        {"size": "40", "stock": 35},
        {"size": "42", "stock": 26},
    ]
    assert d["total_stock"] == 157
    assert len(d["colours"]) == 2
    assert d["colours"][0]["name"] == "Siyah"
    assert d["colours"][0]["product_id"] == 3511234
    assert d["colours"][0]["hex"] == "#000000"
    assert d["colours"][1]["name"] == "Kırmızı"
    assert d["colours"][1]["product_id"] == 3511235
    assert d["description"] == (
        "%100 Pamuk kumaştan üretilmiş bisiklet yaka kollsuz mıdı elbise."
    )
    assert d["attributes"]["Ürün Kodu"] == "I5054AXBK81"
    assert d["attributes"]["Ana Kumaş İçeriği"] == "Pamuk 100%"
    assert d["attributes"]["Marka"] == "Defacto"
    assert d["attributes"]["Ürün Tipi"] == "Elbise"
    assert d["review_count"] == 9
    assert d["fit_pct"] == {"Küçük Geldi": 60.0, "Tam Oldu": 40.0}
    assert len(d["images"]) == 7
    assert d["images"][0].endswith("I5054AX_26AU_BK81_01_02.jpg")


def test_product_detail_without_blob_raises():
    try:
        P.parse_product_page("<html><body>empty</body></html>", "https://x/")
    except ValueError as e:
        assert "no product detail data" in str(e)
    else:
        raise AssertionError("expected ValueError")


# --- categories ----------------------------------------------------------------

def test_categories_xml():
    res = P.parse_categories_xml(_read("category.xml"))
    assert res["total"] == 30
    depts = {d["name"]: len(d["categories"]) for d in res["departments"]}
    assert depts["Kız Çocuk"] == 10
    assert depts["Kadın"] == 8
    assert depts["Erkek Çocuk"] == 5
    first = res["departments"][0]["categories"][0]
    assert first["slug"] == "kiz-cocuk-genc-kiz-semsiye"
    assert first["url"] == "https://www.defacto.com.tr/kiz-cocuk-genc-kiz-semsiye"


def test_resolve_category():
    assert P.resolve_category("kadin-elbise") == "/kadin-elbise"
    assert P.resolve_category("/kadin-elbise") == "/kadin-elbise"
    assert (
        P.resolve_category("https://www.defacto.com.tr/kadin-elbise")
        == "/kadin-elbise"
    )
    for bad in ("", "kadin/elbise", "Kadin Elbise", "https://example.com/x"):
        try:
            P.resolve_category(bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f"expected ValueError for {bad!r}")


# --- stores ---------------------------------------------------------------------

def test_stores():
    res = P.parse_stores_html(_read("stores.html"))
    assert res["total"] == 6
    assert len(res["cities"]) == 67
    assert res["cities"][0] == {"name": "Adana"}
    first = res["stores"][0]
    assert first["store_index"] == 2134
    assert first["name"] == "CAKMAK CAD"
    assert first["city"] == "Adana"
    assert first["address"].startswith("Kuruköprü Mah.")
    assert first["phone"] == "03223633931"
    assert first["opening_hour"] == "10:00"
    assert first["closing_hour"] == "22:00"
    assert first["latitude"] == "36.98845500"
    assert first["url"] == "https://www.defacto.com.tr/cakmak-cad-2134"
    assert first["is_outlet"] is False


def test_stores_without_blob_raises():
    try:
        P.parse_stores_html("<html><body>empty</body></html>")
    except ValueError as e:
        assert "STORES" in str(e)
    else:
        raise AssertionError("expected ValueError")
