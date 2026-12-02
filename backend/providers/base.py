"""Interface chung cho mọi nguồn sản phẩm (hiện tại: TikTok Shop qua AccessTrade).

Agent chỉ biết `ProductSearchProvider.search(SearchQuery)` -> list[dict sản phẩm chuẩn hoá],
không cần biết dữ liệu đến từ sàn nào. Thêm sàn mới = viết thêm 1 provider.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


@dataclass
class SearchQuery:
    keywords: list[str]                 # vd ["áo khoác", "trắng"] -> TikTok ghép AND
    price_min: int | None = None        # VND
    price_max: int | None = None        # VND, bao gồm cả giá này
    category_id: str | None = None      # id danh mục cấp 1 của sàn (nếu biết)
    sort: str | None = None             # 'units_sold' | 'price' | None
    limit: int = 40
    extra: dict = field(default_factory=dict)


class ProductSearchProvider(Protocol):
    platform: str

    def search(self, query: SearchQuery) -> list[dict]:
        """Trả về list dict khớp các cột của model Product (platform, item_id, name, price, url...)."""
        ...
