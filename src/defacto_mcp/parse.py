"""Parsers for defacto_mcp — DeFacto product-list JSON, product detail
JS blob, category sitemap and the store-locator JSON. Stdlib only.
"""
from __future__ import annotations

import html as _html
import json
import math
import re
from urllib.parse import urlparse

BASE = "https://www.defacto.com.tr"
IMAGE_BASE = "https://dfcdn.defacto.com.tr/2"
PAGE_SIZE = 24  # window._SearchCatalogWebPageSize on the search page

# --- generic helpers -------------------------------------------------------

_TR_PRICE_RE = re.compile(r"([\d.]+,\d+|\d+(?:\.\d+)?)")
_TR_FOLD = str.maketrans(
    {
        "İ": "i",
        "I": "ı",
        "Ş": "ş",
        "Ğ": "ğ",
        "Ü": "ü",
        "Ö": "ö",
        "Ç": "ç",
    }
)


def _tr_fold(text: str) -> str:
    """Turkish-aware case folding for substring matching."""
    return text.translate(_TR_FOLD).casefold()


def parse_tr_price(text: str | None) -> float | None:
    """Parse a Turkish price string ("1.099,99 TL", "989,99 TL") to float.

    Returns None for empty/None input. Raises ValueError on garbage.
    """
    if not text:
        return None
    m = _TR_PRICE_RE.search(str(text).replace("\xa0", " ").strip())
    if not m:
        return None
    raw = m.group(1)
    if "," in raw:  # Turkish: dot = thousands, comma = decimal
        return float(raw.replace(".", "").replace(",", "."))
    return float(raw)


def _strip_tags(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", _html.unescape(text)).strip()


def _extract_braced_json(text: str, start_marker: str) -> str:
    """Extract the {...} JSON object following start_marker, brace-aware.

    Handles braces inside double-quoted strings and backslash escapes.
    Raises ValueError when the marker or a balanced object is missing.
    """
    i = text.find(start_marker)
    if i < 0:
        raise ValueError(f"marker not found: {start_marker!r}")
    j = text.find("{", i)
    if j < 0:
        raise ValueError(f"no JSON object after marker: {start_marker!r}")
    depth = 0
    instr = False
    esc = False
    k = j
    while k < len(text):
        c = text[k]
        if instr:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                instr = False
        else:
            if c == '"':
                instr = True
            elif c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    return text[j : k + 1]
        k += 1
    raise ValueError(f"unbalanced JSON object after marker: {start_marker!r}")


def _extract_bracketed_json(text: str, start_marker: str) -> str:
    """Extract the [...] JSON array following start_marker, bracket-aware."""
    i = text.find(start_marker)
    if i < 0:
        raise ValueError(f"marker not found: {start_marker!r}")
    j = text.find("[", i)
    if j < 0:
        raise ValueError(f"no JSON array after marker: {start_marker!r}")
    depth = 0
    instr = False
    esc = False
    k = j
    while k < len(text):
        c = text[k]
        if instr:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                instr = False
        else:
            if c == '"':
                instr = True
            elif c == "[":
                depth += 1
            elif c == "]":
                depth -= 1
                if depth == 0:
                    return text[j : k + 1]
        k += 1
    raise ValueError(f"unbalanced JSON array after marker: {start_marker!r}")


# --- search / category listings --------------------------------------------

_DOC_RE = re.compile(r"data-documents='(\{.*?\})'")
_TOTAL_RE = re.compile(r"totalCount[^>]*?value=\"?(\d+)")
_PAGE_SIZE_RE = re.compile(r"_SearchCatalogWebPageSize\s*=\s*(\d+)")


def _summarize_card(doc: dict) -> dict | None:
    name = (doc.get("Name") or "").strip()
    if not name:
        return None  # the "freeItem" promo card carries an empty document
    vid = doc.get("ProductVariantIndex")
    seo = doc.get("SeoName") or ""
    price = doc.get("Price")
    discounted = doc.get("DiscountedPrice")
    campaign = doc.get("CampaignDiscountedPrice")
    effective = campaign if campaign is not None else (
        discounted if discounted is not None else price
    )
    try:
        price = float(price) if price is not None else None
    except (TypeError, ValueError):
        price = None
    try:
        effective = float(effective) if effective is not None else None
    except (TypeError, ValueError):
        effective = None
    discount_pct = None
    if price is not None and effective is not None and price > effective:
        discount_pct = round((price - effective) / price * 100, 1)
    sizes = [
        s.get("SizeName")
        for s in (doc.get("Sizes") or [])
        if isinstance(s, dict) and s.get("SizeName")
    ]
    pic = doc.get("PictureName")
    badge = doc.get("CampaignBadge") or {}
    cat_levels = []
    for lvl in ("CategoriesLvl1", "CategoriesLvl2", "CategoriesLvl3"):
        node = doc.get(lvl) or {}
        if isinstance(node, dict) and node.get("CategoryName"):
            cat_levels.append(node["CategoryName"])
    return {
        "product_id": vid,
        "name": name,
        "url": f"{BASE}/{seo}-{vid}" if seo and vid else None,
        "price_try": effective,
        "list_price_try": price,
        "discount_pct": discount_pct,
        "campaign": badge.get("CampaignDescription"),
        "campaign_price_try": (
            float(badge["DiscountPrice"])
            if isinstance(badge.get("DiscountPrice"), (int, float))
            else None
        ),
        "color": doc.get("ColorName"),
        "color_code": doc.get("ColorCode"),
        "category": doc.get("CategoryName"),
        "category_path": " > ".join(cat_levels) if cat_levels else None,
        "division": doc.get("Division"),
        "subdivision": doc.get("SubDivision"),
        "product_class": doc.get("Class"),
        "sizes": sizes,
        "stock": doc.get("Stock"),
        "code": doc.get("LongCode"),
        "image": f"{IMAGE_BASE}/{pic}" if pic else None,
    }


def _page_size(html: str) -> int:
    m = _PAGE_SIZE_RE.search(html)
    if m:
        try:
            return int(m.group(1))
        except ValueError:
            pass
    return PAGE_SIZE


def parse_listing_html(html: str, query: str | None = None) -> dict:
    """Parse a server-rendered search or category page.

    Returns query, exact_match, total, page, page_count and product
    summaries (24 per page). Raises ValueError when no product cards
    are found at all.

    exact_match: the site answers a nonsense query with HTTP 200 and
    generic fallback products (verified live 2026-11-29: q=zzzzqqq
    returns 212 unrelated products, SearchResult=212) — so a page
    counts as an exact match only when at least one product name
    contains the query (Turkish-folded). Category pages always count
    as exact matches.
    """
    products = []
    for m in _DOC_RE.finditer(html):
        try:
            doc = json.loads(_html.unescape(m.group(1)))
        except json.JSONDecodeError:
            continue
        if not isinstance(doc, dict):
            continue
        item = _summarize_card(doc)
        if item is not None:
            products.append(item)
    if not products:
        raise ValueError("no product cards found on the listing page")
    total = None
    tm = _TOTAL_RE.search(html)
    if tm:
        total = int(tm.group(1))
    size = _page_size(html)
    exact = True
    if query:
        folded = _tr_fold(query.strip())
        exact = any(folded in _tr_fold(p["name"]) for p in products)
    return {
        "query": query,
        "exact_match": exact,
        "total": total if total is not None else len(products),
        "page_count": math.ceil(total / size) if total else 1,
        "page_size": size,
        "products": products,
    }


# --- product detail ----------------------------------------------------------

def _blob_str(html: str, key: str) -> str | None:
    """A "Key":"value" (or Key:'value' / Key='value') string in the detail JS blob."""
    m = re.search(
        rf'{re.escape(key)}["\']?\s*[:=]\s*["\'](.*?)["\']', html, re.S
    )
    if not m:
        return None
    return _html.unescape(m.group(1)) or None


def _blob_num(html: str, key: str) -> float | None:
    m = re.search(rf'{re.escape(key)}["\']?\s*[:=]\s*["\']?([\d.]+)', html)
    if not m:
        return None
    try:
        return float(m.group(1))
    except ValueError:
        return None


def parse_product_page(html: str, url: str) -> dict:
    """Parse a product detail page from its embedded JS object.

    Returns name, code, category breadcrumb, prices (list / discounted
    / campaign), sizes with per-size stock, colours, pictures,
    description, the Ürün Bilgileri attributes and the review summary
    (count + fit percentages — the average star rating and review
    texts load client-side and are not in the server HTML).
    Raises ValueError when the detail blob is missing.
    """
    name = _blob_str(html, "ProductVariantMiniProductName")
    if not name:
        raise ValueError("no product detail data found on the product page")
    price = _blob_num(html, "ProductVariantMiniProductPriceInclTax")
    discounted = _blob_num(html, "ProductVariantMiniDiscountedPriceInclTax")
    # CampaignBadge {..., "DiscountPrice":719.99, ...}
    campaign_price = None
    campaign_desc = None
    cb = re.search(r'CampaignBadge\s*:\s*\{([^}]*)\}', html)
    if cb:
        body = cb.group(1)
        dm = re.search(r'"DiscountPrice"\s*:\s*([\d.]+)', body)
        if dm:
            campaign_price = float(dm.group(1))
        sm = re.search(r'"CampaignDescription"\s*:\s*"([^"]*)"', body)
        if sm:
            campaign_desc = _html.unescape(sm.group(1)) or None
    effective = campaign_price if campaign_price is not None else (
        discounted if discounted is not None else price
    )
    discount_pct = None
    if price is not None and effective is not None and price > effective:
        discount_pct = round((price - effective) / price * 100, 1)
    # pictures
    pictures = []
    seen = set()
    for pm in re.finditer(
        r'"ProductPictureName"\s*:\s*"([^"]+)"', html
    ):
        pic = pm.group(1)
        if pic not in seen:
            seen.add(pic)
            pictures.append(f"{IMAGE_BASE}/{pic}")
    # colours
    colours = []
    cm = re.search(r'ProductDetailProductColors\s*:\s*\[', html)
    if cm:
        block = _extract_bracketed_json(html, "ProductDetailProductColors")
        try:
            for c in json.loads(block):
                colours.append(
                    {
                        "name": c.get("ProductVariantColorName"),
                        "product_id": c.get("ProductVariantIndex"),
                        "hex": c.get("ProductVariantLocalColorHtmlCode"),
                        "url": (
                            f"{BASE}/{c.get('ProductVariantSeoName')}-"
                            f"{c.get('ProductVariantIndex')}"
                            if c.get("ProductVariantSeoName")
                            and c.get("ProductVariantIndex")
                            else None
                        ),
                    }
                )
        except (json.JSONDecodeError, TypeError, AttributeError):
            pass
    # sizes with stock
    sizes = []
    sm2 = re.search(r'ProductDetailSize\s*:\s*\{', html)
    if sm2:
        for qm in re.finditer(
            r'"Quantity"\s*:\s*(\d+)\s*,\s*"Size"\s*:\s*"([^"]+)"', html
        ):
            sizes.append({"size": qm.group(2), "stock": int(qm.group(1))})
    # description
    description = None
    dm2 = re.search(
        r'product-detail__description>(.*?)</div>', html, re.S
    )
    if dm2:
        text = _strip_tags(dm2.group(1))
        for cut in ("ÖLÇÜLER", " / Ürün Kodu"):
            if cut in text:
                text = text.split(cut, 1)[0].strip()
        description = text or None
    # attributes (Ürün Bilgileri block)
    attributes = _parse_attributes(html)
    # review summary
    review_count = None
    rm = re.search(r'(\d+)\s*Değerlendirme', html)
    if rm:
        review_count = int(rm.group(1))
    fit = {}
    for label in ("Küçük Geldi", "Tam Oldu", "Büyük Geldi"):
        fm = re.search(
            rf'{re.escape(label)}\s*%([\d,]+)', html
        )
        if fm:
            fit[label] = float(fm.group(1).replace(",", "."))
    breadcrumb = None
    bm = re.search(r"PRODUCT_CATEGORY_BREADCRUMB\s*=\s*'([^']+)'", html)
    if bm:
        breadcrumb = _html.unescape(bm.group(1))
    return {
        "name": name,
        "url": url,
        "code": _blob_str(html, "ProductLongCode"),
        "main_code": _blob_str(html, "PRODUCT_MAIN_CODE"),
        "category": breadcrumb,
        "color": _blob_str(html, "ProductVariantMiniProductColorName"),
        "season": _blob_str(html, "ProductVariantMiniProductSeasonName"),
        "price_try": effective,
        "list_price_try": price,
        "discounted_price_try": discounted,
        "campaign_price_try": campaign_price,
        "campaign": campaign_desc,
        "discount_pct": discount_pct,
        "sizes": sizes,
        "total_stock": sum(s["stock"] for s in sizes) or None,
        "colours": colours,
        "description": description,
        "attributes": attributes,
        "review_count": review_count,
        "fit_pct": fit or None,
        "images": pictures,
    }


_ATTR_LABELS = (
    "Ürün Kodu",
    "Modelin Ölçüleri",
    "Ana Kumaş İçeriği",
    "Marka",
    "Menşei",
    "Ürün Grubu",
    "Özel Ürün",
    "Bel Detayı",
    "Renk",
    "Cinsiyet",
    "Kol Boyu",
    "Ürün Boyu",
    "Ürün Tipi",
    "Kalıp",
    "Yaka",
    "Desen",
    "Kumaş",
    "Cep",
    "Astar",
    "Kapanış",
)


def _parse_attributes(html: str) -> dict:
    """Parse the Ürün Bilgileri key/value block on a detail page.

    The block renders as flat text ("Ürün Kodu: I5054AXBK81 Modelin
    Ölçüleri 36 Beden - … Ana Kumaş İçeriği: : Pamuk 100% …") between
    the first "Ürün Kodu:" and "Bakım Talimatı" (or the review
    summary). Values are cut at the next known label; labels not
    present are skipped. When two labels overlap in the text (e.g.
    "Kumaş" inside "Ana Kumaş İçeriği") the longer label wins.
    """
    out: dict[str, str] = {}
    start = html.find("Ürün Kodu:")
    if start < 0:
        return out
    ends = [
        html.find(marker, start)
        for marker in ("Bakım Talimatı", "Değerlendirme", "Yorum Değerlendirme Özeti")
    ]
    ends = [e for e in ends if e > 0]
    # the review count ("9 Değerlendirme") sits just before the heading —
    # cut before its digits so no stray number leaks into the last value
    rm = re.search(r"\d+\s*Değerlendirme", html[start:])
    if rm:
        ends.append(start + rm.start())
    end = min(ends) if ends else start + 2000
    text = _strip_tags(html[start:end])
    # locate every known label in order
    hits = []
    for label in _ATTR_LABELS:
        for m in re.finditer(re.escape(label), text):
            hits.append((m.start(), m.end(), label))
    hits.sort(key=lambda h: (h[0], -(h[1] - h[0])))
    # drop a hit whose span overlaps an earlier (longer) label's span
    kept: list[tuple[int, int, str]] = []
    for s, e, label in hits:
        if kept and s < kept[-1][1]:
            continue  # inside the previous (longer) label
        kept.append((s, e, label))
    # keep the first occurrence of each label, in text order
    seen_labels: set[str] = set()
    ordered = []
    for s, e, label in kept:
        if label in seen_labels:
            continue
        seen_labels.add(label)
        ordered.append((s, e, label))
    ordered.sort()
    for i, (s, e, label) in enumerate(ordered):
        nxt = ordered[i + 1][0] if i + 1 < len(ordered) else len(text)
        raw = text[e:nxt]
        raw = re.sub(r"^[\s:]+", "", raw).strip()
        raw = re.sub(r"\s+", " ", raw)
        if raw:
            out[label] = raw
    return out


# --- categories --------------------------------------------------------------

_DEPT_PREFIXES = (
    ("kiz-cocuk", "Kız Çocuk"),
    ("erkek-cocuk", "Erkek Çocuk"),
    ("kiz-bebek", "Kız Bebek"),
    ("erkek-bebek", "Erkek Bebek"),
    ("kadin", "Kadın"),
    ("erkek", "Erkek"),
    ("bebek", "Bebek"),
    ("ev", "Ev"),
    ("kozmetik", "Kozmetik"),
    ("ayakkabi", "Ayakkabı"),
    ("canta", "Çanta"),
    ("aksesuar", "Aksesuar"),
)


def _dept_of(slug: str) -> str:
    for prefix, name in _DEPT_PREFIXES:
        if slug == prefix or slug.startswith(prefix + "-"):
            return name
    return "Diğer"


def parse_categories_xml(xml: str) -> dict:
    """Parse the category sitemap into departments.

    Returns {"departments": [{"name", "categories": [{"name", "slug",
    "url"}]}], "total": N}. Names are derived from the slug
    (hyphens → spaces, title-cased) — the sitemap carries no display
    names. Raises ValueError when no category URLs are found.
    """
    urls = re.findall(r"<loc>([^<]+)</loc>", xml)
    departments: dict[str, list[dict]] = {}
    order: list[str] = []
    for u in urls:
        parsed = urlparse(u)
        slug = parsed.path.strip("/")
        if not slug or "/" in slug:
            continue
        dept = _dept_of(slug)
        if dept not in departments:
            departments[dept] = []
            order.append(dept)
        departments[dept].append(
            {
                "name": slug.replace("-", " ").title(),
                "slug": slug,
                "url": u,
            }
        )
    if not departments:
        raise ValueError("no category URLs found in the sitemap")
    total = sum(len(v) for v in departments.values())
    return {
        "departments": [
            {"name": d, "categories": departments[d]} for d in order
        ],
        "total": total,
    }


def resolve_category(value: str) -> str:
    """Resolve a category reference to a site path ("/kadin-elbise").

    Accepts a full defacto.com.tr URL, a site path or a bare slug.
    Raises ValueError otherwise.
    """
    v = (value or "").strip()
    if v.startswith("http"):
        parsed = urlparse(v)
        if "defacto.com.tr" not in parsed.netloc:
            raise ValueError("category must be a defacto.com.tr URL or path")
        v = parsed.path
    if not v.startswith("/"):
        v = "/" + v
    slug = v.strip("/")
    if not slug or "/" in slug or not re.fullmatch(r"[a-z0-9][a-z0-9\-]*", slug):
        raise ValueError(
            "category must look like '/kadin-elbise' (find one with "
            "defacto_list_categories first)"
        )
    return "/" + slug


# --- stores ------------------------------------------------------------------

def parse_stores_html(html: str) -> dict:
    """Parse the /magazalar page's window.STORES JSON.

    Returns {"cities": [{"name", "latitude", "longitude"}], "stores":
    [{store_index, name, city, address, phone, opening_hour,
    closing_hour, latitude, longitude, url, is_outlet}], "total": N}.
    Raises ValueError when the STORES blob is missing.
    """
    raw = _extract_braced_json(html, "window.STORES=")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        raise ValueError(f"STORES blob is not valid JSON: {e}") from e
    cities = {}
    for c in data.get("Cities") or []:
        cid = c.get("Id")
        if cid and c.get("CityName"):
            cities[cid] = c.get("CityName")
    stores = []
    for s in data.get("Stores") or []:
        def _time(v: str | None) -> str | None:
            if not v:
                return None
            m = re.search(r"T(\d{2}:\d{2})", v)
            return m.group(1) if m else v

        stores.append(
            {
                "store_index": s.get("StoreIndex"),
                "name": s.get("StoreName"),
                "city": cities.get(s.get("CityId")),
                "address": (s.get("Address") or "").strip() or None,
                "phone": s.get("Phone"),
                "opening_hour": _time(s.get("OpeningHour")),
                "closing_hour": _time(s.get("ClosingHour")),
                "latitude": s.get("Latitude"),
                "longitude": s.get("Longitude"),
                "url": f"{BASE}{s['SeoUrl']}" if s.get("SeoUrl") else None,
                "is_outlet": bool(s.get("IsOutlet")),
            }
        )
    if not stores:
        raise ValueError("no stores found in the STORES blob")
    return {
        "cities": [
            {"name": n} for n in sorted(set(cities.values()))
        ],
        "stores": stores,
        "total": len(stores),
    }
