"""Client AccessTrade Publisher API.

Xác thực: header `Authorization: Token <api_key>` (key cố định của tài khoản publisher,
không cần OAuth/ký HMAC như gọi TikTok trực tiếp — AccessTrade đã làm phần đó phía họ).

Endpoint dùng:
  GET /v2/tiktokshop_product_feeds  — tìm sản phẩm TikTok Shop (chiến dịch TIKTOK SHOP CPS)
    params: title_keywords (lặp được), sort_field, limit, page_token
    KHÔNG có lọc giá phía server (đã thử price_from: bị bỏ qua).
Lỗi trả HTTP 200 kèm {"status": false, "message": "..."}.
"""
from __future__ import annotations

import time

import httpx

from app.config import settings

TIKTOK_FEED_PATH = "/v2/tiktokshop_product_feeds"
SORT_FIELDS = {
    None: "RECOMMENDED",
    "relevance": "RECOMMENDED",
    "units_sold": "BEST_SELLERS",
    "price": "LOW_PRICE",
    "price_desc": "HIGH_PRICE",
    "newest": "NEWLY_RELEASED",
    "commission": "HIGH_COMMISSION_RATE",
}
PAGE_SIZE_MAX = 20
MAX_RETRIES = 3


class AccessTradeAPIError(RuntimeError):
    pass


def _retry_after(r: httpx.Response) -> float:
    try:
        return max(float(r.json().get("retry_after", 1.0)), 0.5)
    except Exception:
        return 1.0


class AccessTradeClient:
    def __init__(self, token: str | None = None, http: httpx.Client | None = None,
                 base_url: str | None = None):
        self.token = token if token is not None else settings.accesstrade_token
        self.base_url = (base_url or settings.accesstrade_api_base).rstrip("/")
        self.http = http or httpx.Client(timeout=30)

    def _get(self, path: str, params: list[tuple[str, object]]) -> dict:
        """Endpoint bọc {"status", "data"} (vd TikTok feed) -> trả phần data."""
        j = self._get_raw(path, params)
        if j.get("status") is False or j.get("data") is None:
            raise AccessTradeAPIError(j.get("message") or f"Lỗi không rõ: {str(j)[:200]}")
        return j["data"]

    def _get_raw(self, path: str, params: list[tuple[str, object]]) -> dict:
        if not self.token:
            raise AccessTradeAPIError("Thiếu ACCESSTRADE_TOKEN trong .env")
        for attempt in range(MAX_RETRIES + 1):
            r = self.http.get(f"{self.base_url}{path}", params=params,
                              headers={"Authorization": f"Token {self.token}"})
            if r.status_code != 429 or attempt == MAX_RETRIES:
                break
            # giới hạn ~1 request/giây: chờ đúng thời gian server yêu cầu rồi thử lại
            time.sleep(_retry_after(r) * (attempt + 1))
        if r.status_code == 429:
            raise AccessTradeAPIError("Vượt giới hạn request (429), thử lại sau")
        if r.status_code in (401, 403):
            raise AccessTradeAPIError(f"HTTP {r.status_code}: token sai hoặc chưa tham gia chiến dịch")
        r.raise_for_status()
        return r.json()


    def tiktok_by_ids(self, product_ids: list[str]) -> dict:
        """Tra lại SP TikTok theo id (dùng cho job cập nhật giá watchlist).

        Đã kiểm chứng 30/11/2026: phải LẶP tham số product_ids=A&product_ids=B (gộp bằng dấu phẩy
        -> lỗi "product_id is invalid"); không cần title_keywords.
        """
        ids = [str(i) for i in product_ids if str(i).strip()][:PAGE_SIZE_MAX]
        if not ids:
            return {"products": []}
        params: list[tuple[str, object]] = [("product_ids", i) for i in ids]
        params += [("sort_field", "RECOMMENDED"), ("limit", PAGE_SIZE_MAX)]
        return self._get(TIKTOK_FEED_PATH, params)

    def tiktok_search(self, keywords: list[str], *, sort: str | None = None,
                      limit: int = PAGE_SIZE_MAX, page_token: str | None = None) -> dict:
        if sort not in SORT_FIELDS:
            raise ValueError(f"sort không hợp lệ: {sort}. Chọn: {[k for k in SORT_FIELDS if k]}")
        kws = [k.strip() for k in keywords if k and k.strip()]
        if not kws:
            raise ValueError("Cần ít nhất 1 từ khoá")
        params: list[tuple[str, object]] = [("title_keywords", k) for k in kws]
        params += [("sort_field", SORT_FIELDS[sort]), ("limit", min(limit, PAGE_SIZE_MAX))]
        if page_token:
            params.append(("page_token", page_token))
        return self._get(TIKTOK_FEED_PATH, params)
