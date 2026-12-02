"""Provider TikTok Shop qua AccessTrade: dữ liệu thật, thời gian thực.

Khác TikTok API gốc: không lọc giá phía server -> provider tự lọc và lấy thêm trang
cho tới khi đủ `limit` sản phẩm hợp ngân sách (tối đa `max_pages` trang để giới hạn số request).
Sản phẩm lưu với platform="tiktok" (item_id là id TikTok thật) nên dùng chung cache / lịch sử giá
với provider TikTok gốc nếu sau này được duyệt.
"""
from __future__ import annotations

import threading
import time
from collections import OrderedDict

from sqlalchemy.orm import Session

from accesstrade.client import PAGE_SIZE_MAX, AccessTradeClient
from ingest.storage import upsert_products
from providers.base import SearchQuery
from tiktok.products import normalize_product

COMMISSION_SCALE = 100  # AccessTrade trả rate dạng thập phân: "0.05185" = 5.185%
CACHE_TTL = 30 * 60     # giây; giá trên TikTok không đổi từng phút, 20 người dùng hay hỏi trùng từ khoá
CACHE_MAX = 500         # số trang tối đa giữ trong bộ nhớ


class TTLCache:
    """Cache trong bộ nhớ có hạn dùng, bỏ mục cũ nhất khi đầy (đủ cho 1 tiến trình backend)."""

    def __init__(self, ttl: float = CACHE_TTL, maxsize: int = CACHE_MAX, clock=time.monotonic):
        self.ttl, self.maxsize, self.clock = ttl, maxsize, clock
        self._data: OrderedDict = OrderedDict()
        self._lock = threading.Lock()   # tool gọi nhiều câu từ khoá song song

    def get(self, key):
        with self._lock:
            item = self._data.get(key)
            if item is None:
                return None
            ts, value = item
            if self.clock() - ts > self.ttl:
                del self._data[key]
                return None
            self._data.move_to_end(key)
            return value

    def set(self, key, value) -> None:
        with self._lock:
            self._data[key] = (self.clock(), value)
            self._data.move_to_end(key)
            while len(self._data) > self.maxsize:
                self._data.popitem(last=False)


_page_cache = TTLCache()


def normalize_feed(data: dict, keyword: str | None = None) -> list[dict]:
    out, seen = [], set()
    for raw in data.get("products") or []:
        p = normalize_product(raw, keyword, commission_scale=COMMISSION_SCALE)
        if not p or p["item_id"] in seen:
            continue
        seen.add(p["item_id"])
        p["attributes"]["source"] = "accesstrade"
        out.append(p)
    return out


def in_budget(p: dict, price_min: int | None, price_max: int | None) -> bool:
    """Sản phẩm có ít nhất 1 phân loại nằm trong [price_min, price_max].

    TikTok trả khoảng giá theo phân loại (vd 109.999đ–219.900đ). Giá thấp nhất <= price_max
    là mua được trong ngân sách; giá cao nhất >= price_min là còn phân loại đủ đắt.
    """
    lo, hi = p["price"], p.get("price_max") or p["price"]
    if price_max and price_max > 0 and lo > price_max:   # 0 / None = không giới hạn
        return False
    if price_min and price_min > 0 and hi < price_min:
        return False
    return True


class AccessTradeTikTokProvider:
    platform = "tiktok"

    def __init__(self, session: Session | None = None, client: AccessTradeClient | None = None,
                 max_pages: int = 5, cache: TTLCache | None = None):
        self.session = session
        self.client = client or AccessTradeClient()
        self.max_pages = max_pages
        self.cache = cache if cache is not None else _page_cache

    def _page(self, keywords: list[str], sort: str | None, page_token: str | None) -> dict:
        key = (tuple(k.strip().lower() for k in keywords), sort, page_token)
        data = self.cache.get(key)
        if data is None:
            data = self.client.tiktok_search(keywords, sort=sort, limit=PAGE_SIZE_MAX, page_token=page_token)
            self.cache.set(key, data)
        return data

    def search(self, query: SearchQuery) -> list[dict]:
        """Tìm + lưu DB (cache, lịch sử giá)."""
        results = self.fetch(query)
        self.save(results)
        return results

    def save(self, products: list[dict]) -> None:
        if products and self.session is not None:
            upsert_products(self.session, products)  # cache + lịch sử giá

    def fetch(self, query: SearchQuery) -> list[dict]:
        """Chỉ gọi API, KHÔNG đụng DB -> an toàn khi chạy song song nhiều luồng."""
        keyword = " ".join(query.keywords)
        results, seen, page_token = [], set(), None
        max_pages = query.extra.get("max_pages") or self.max_pages   # câu từ khoá phụ chỉ cần 1 trang
        for _ in range(max_pages):
            data = self._page(query.keywords, query.sort, page_token)
            for p in normalize_feed(data, keyword):
                if p["item_id"] not in seen and in_budget(p, query.price_min, query.price_max):
                    seen.add(p["item_id"])
                    results.append(p)
            page_token = data.get("next_page_token")
            if len(results) >= query.limit or not page_token:
                break
        return results[: query.limit]
