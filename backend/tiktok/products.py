"""API sản phẩm affiliate của creator + chuẩn hoá về schema Product.

Tài liệu: Search Open Collaboration Products (202405)
  POST /affiliate_creator/202405/open_collaborations/products/search
  scope: creator.affiliate_collaboration.read
Các trường response (theo tài liệu): id, title, main_image_url, detail_link, units_sold, has_inventory,
  sale_region, shop.name, original_price{currency,minimum_amount,maximum_amount},
  sales_price{...}, commission{rate,currency,amount}, category_chains[{id,local_name,is_leaf,parent_id}]
Không có rating / nội dung review.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation

from tiktok.client import TikTokClient

SEARCH_PATH = "/affiliate_creator/202405/open_collaborations/products/search"
PAGE_SIZE_MAX = 20
SORT_FIELDS = {"units_sold": "units_sold", "price": "product_sales_price", "commission": "commission"}


def search_raw(client: TikTokClient, access_token: str, *, keywords: list[str],
               price_min: int | None = None, price_max: int | None = None,
               category_id: str | None = None, sort: str | None = None,
               page_size: int = PAGE_SIZE_MAX, page_token: str | None = None) -> dict:
    body: dict = {"title_keywords": [k for k in keywords if k.strip()][:20]}
    price_range = {}
    if price_min and price_min > 0:
        price_range["amount_ge"] = str(price_min)
    if price_max and price_max > 0:
        price_range["amount_lt"] = str(price_max + 1)  # API dùng "<", +1 để bao gồm đúng price_max
    if price_range:
        body["sales_price_range"] = price_range
    if category_id:
        body["category"] = {"id": category_id}

    query = {"page_size": min(page_size, PAGE_SIZE_MAX), "page_token": page_token}
    if sort in SORT_FIELDS:
        query["sort_field"] = SORT_FIELDS[sort]
        query["sort_order"] = "ASC" if sort == "price" else "DESC"
    return client.request("POST", SEARCH_PATH, access_token, query=query, body=body)


def _amount(obj: dict | None, key: str) -> int | None:
    """'199000' / '199000.00' -> 199000 (VND, làm tròn)."""
    if not obj or obj.get(key) in (None, ""):
        return None
    try:
        v = int(Decimal(str(obj[key])).quantize(Decimal(1)))
    except InvalidOperation:
        return None
    return v if v > 0 else None


def _commission_pct(rate, scale: float) -> float | None:
    """API TikTok gốc: rate=1250 nghĩa là 12.5% (scale=0.01). AccessTrade: "0.125" (scale=100)."""
    try:
        v = float(rate) * scale
    except (TypeError, ValueError):
        return None
    return round(v, 3) or None


def normalize_product(p: dict, keyword: str | None = None, commission_scale: float = 0.01) -> dict | None:
    pid, title = p.get("id"), (p.get("title") or "").strip()
    original, sales = p.get("original_price") or {}, p.get("sales_price") or {}
    price = _amount(sales, "minimum_amount") or _amount(original, "minimum_amount")
    if not (pid and title and price):
        return None

    orig_min = _amount(original, "minimum_amount")
    before = orig_min if orig_min and orig_min > price else None
    chains = p.get("category_chains") or []
    leaf = next((c for c in chains if c.get("is_leaf")), chains[-1] if chains else {})
    commission = p.get("commission") or {}

    return {
        "platform": "tiktok",
        "item_id": str(pid),
        "shop_id": "",  # API không trả shop id; item_id của TikTok đã là duy nhất
        "name": title,
        "brand": None,
        "category": leaf.get("local_name"),
        "keyword": keyword,
        "price": price,
        "price_min": price,
        "price_max": _amount(sales, "maximum_amount") or _amount(original, "maximum_amount"),
        "price_before_discount": before,
        "discount_pct": round((1 - price / before) * 100) if before else None,
        "is_flash_sale": False,
        "rating": None,          # API không cung cấp
        "rating_count": None,
        "sold": p.get("units_sold"),
        "image_url": p.get("main_image_url"),
        "images": [p["main_image_url"]] if p.get("main_image_url") else [],
        "url": p.get("detail_link") or f"https://shop.tiktok.com/view/product/{pid}",
        "shop_name": (p.get("shop") or {}).get("name"),
        "shop_location": None,
        "is_mall": False,
        "attributes": {
            "has_inventory": p.get("has_inventory"),
            "sale_region": p.get("sale_region"),
            "currency": sales.get("currency") or original.get("currency"),
            "commission_rate_pct": _commission_pct(commission.get("rate"), commission_scale),
            "commission_amount": commission.get("amount"),
            "category_chain": [c.get("local_name") for c in chains],
        },
        "raw": p,
    }


def normalize_search_response(data: dict, keyword: str | None = None) -> list[dict]:
    out, seen = [], set()
    for p in data.get("products") or []:
        n = normalize_product(p, keyword)
        if n and n["item_id"] not in seen:
            seen.add(n["item_id"])
            out.append(n)
    return out
