"""Daily smoke probe (CI): search + one product + categories + stores + health.

Run with:  python tests/smoke_live.py
Exit 0 = site reachable, exit 1 = blocked/error (visible in CI).
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from defacto_mcp.server import (  # noqa: E402
    defacto_category_products,
    defacto_get_product,
    defacto_health,
    defacto_list_categories,
    defacto_list_stores,
    defacto_search_products,
)


def main() -> int:
    try:
        res = json.loads(defacto_search_products("elbise", limit=5))
        assert "error" not in res, res.get("error")
        assert res["exact_match"] is True
        assert res["count"] == 5
        assert res["total"] > 100
        pr = json.loads(defacto_get_product(res["products"][0]["url"]))
        assert "error" not in pr, pr.get("error")
        assert pr["price_try"] > 0
        assert pr["sizes"]
        cats = json.loads(defacto_list_categories())
        assert "error" not in cats, cats.get("error")
        assert cats["total"] >= 200
        cat = json.loads(defacto_category_products("kadin-elbise", limit=3))
        assert "error" not in cat, cat.get("error")
        assert cat["count"] == 3
        stores = json.loads(defacto_list_stores(city="İstanbul", limit=3))
        assert "error" not in stores, stores.get("error")
        assert stores["count"] == 3
        assert stores["total"] > 10
        health = json.loads(defacto_health())
        assert health["status"] == "ok", health
        print(
            f"SMOKE OK: search elbise total={res['total']} | "
            f"product {pr['name'][:40]} {pr['price_try']} TL | "
            f"categories={cats['total']} | İstanbul stores={stores['total']} | "
            f"health ok"
        )
        return 0
    except Exception as e:  # noqa: BLE001 — smoke probe reports and exits 1
        print(f"SMOKE FAIL: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
