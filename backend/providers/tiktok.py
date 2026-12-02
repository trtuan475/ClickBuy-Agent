"""Provider TikTok: tìm qua API affiliate creator, lưu cache vào DB (kèm lịch sử giá), trả kết quả."""
from __future__ import annotations

from sqlalchemy.orm import Session

from ingest.storage import upsert_products
from providers.base import SearchQuery
from tiktok.client import TikTokClient
from tiktok.products import PAGE_SIZE_MAX, normalize_search_response, search_raw
from tiktok.tokens import get_valid_access_token


class TikTokAffiliateProvider:
    platform = "tiktok"

    def __init__(self, session: Session, client: TikTokClient | None = None):
        self.session = session
        self.client = client or TikTokClient()

    def search(self, query: SearchQuery) -> list[dict]:
        token = get_valid_access_token(self.session, self.client)
        keyword = " ".join(query.keywords)
        results, page_token = [], None
        while len(results) < query.limit:
            data = search_raw(
                self.client, token, keywords=query.keywords,
                price_min=query.price_min, price_max=query.price_max,
                category_id=query.category_id, sort=query.sort,
                page_size=min(PAGE_SIZE_MAX, query.limit - len(results)), page_token=page_token,
            )
            results += normalize_search_response(data, keyword=keyword)
            page_token = data.get("next_page_token")
            if not page_token:
                break
        results = results[: query.limit]
        if results:
            upsert_products(self.session, results)  # cache + ghi lịch sử giá
        return results
