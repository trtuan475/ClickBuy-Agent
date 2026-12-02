"""Test AccessTrade client/provider không cần mạng. Response mẫu lấy đúng cấu trúc API thật (29/11/2026)."""
import httpx
import pytest

from accesstrade.client import AccessTradeAPIError, AccessTradeClient
from providers.accesstrade import AccessTradeTikTokProvider, TTLCache, in_budget, normalize_feed
from providers.base import SearchQuery


def product(pid, title, lo, hi, sold=10, rate="0.05185"):
    return {
        "category_chains": [], "commission": {"amount": "518.5", "currency": "VND", "rate": rate},
        "commission_rate": rate, "detail_link": f"https://shop.tiktok.com/view/product/{pid}?region=VN&local=en",
        "has_inventory": True, "id": pid, "main_image_url": f"https://img/{pid}.jpeg",
        "original_price": {"currency": "VND", "maximum_amount": str(hi), "minimum_amount": str(lo)},
        "rating_star": "", "sale_region": None,
        "sales_price": {"currency": "VND", "maximum_amount": str(hi), "minimum_amount": str(lo)},
        "shop": {"id": "", "name": "Shop A"}, "title": title, "units_sold": sold,
    }


PAGES = {
    None: {"code": "0", "next_page_token": "p2", "total_count": 4, "products": [
        product("1", "Áo khoác trắng nam", 659000, 699000, sold=100),
        product("2", "Áo khoác da cao cấp", 900000, 1200000),          # vượt ngân sách
    ]},
    "p2": {"code": "0", "next_page_token": "", "total_count": 4, "products": [
        product("3", "Áo khoác gió trắng", 10000, 700000),              # có phân loại trong ngân sách
        product("1", "trùng id", 1, 1),
    ]},
}


def make_client(calls):
    def handler(req: httpx.Request):
        calls.append(req)
        assert req.headers["authorization"] == "Token TEST"
        return httpx.Response(200, json={"code": "0", "status": True,
                                         "data": PAGES[req.url.params.get("page_token")]})
    return AccessTradeClient("TEST", http=httpx.Client(transport=httpx.MockTransport(handler)))


def test_request_params():
    calls = []
    make_client(calls).tiktok_search(["áo khoác", " trắng ", ""], sort="units_sold")
    p = calls[0].url.params
    assert calls[0].url.path == "/v2/tiktokshop_product_feeds"
    assert p.get_list("title_keywords") == ["áo khoác", "trắng"]
    assert p["sort_field"] == "BEST_SELLERS" and p["limit"] == "20"


def test_normalize_real_shape():
    items = normalize_feed(PAGES[None], keyword="áo khoác")
    p = items[0]
    assert p["platform"] == "tiktok" and p["item_id"] == "1"
    assert p["price"] == 659000 and p["price_max"] == 699000
    assert p["attributes"]["commission_rate_pct"] == 5.185   # "0.05185" -> 5.185%
    assert p["attributes"]["source"] == "accesstrade"
    assert p["rating"] is None and p["url"].startswith("https://shop.tiktok.com/view/product/1")


def test_budget_filter_and_pagination():
    calls = []
    items = AccessTradeTikTokProvider(client=make_client(calls), cache=TTLCache()).search(
        SearchQuery(keywords=["áo khoác"], price_max=700_000, limit=10))
    assert [i["item_id"] for i in items] == ["1", "3"]       # bỏ sp vượt ngân sách + trùng id
    assert len(calls) == 2                                     # tự lấy trang 2 vì chưa đủ


def test_in_budget_range():
    p = {"price": 300_000, "price_max": 500_000}
    assert in_budget(p, None, 300_000) and not in_budget(p, None, 299_999)
    assert in_budget(p, 500_000, None) and not in_budget(p, 500_001, None)


def test_api_error():
    c = AccessTradeClient("T", http=httpx.Client(transport=httpx.MockTransport(
        lambda r: httpx.Response(200, json={"data": None, "status": False, "message": "Invalid sort type"}))))
    with pytest.raises(AccessTradeAPIError, match="Invalid sort"):
        c.tiktok_search(["áo"])


def test_missing_token():
    with pytest.raises(AccessTradeAPIError, match="ACCESSTRADE_TOKEN"):
        AccessTradeClient("").tiktok_search(["áo"])


def test_page_cache_avoids_repeat_calls_and_expires():
    now = [0.0]
    cache = TTLCache(ttl=60, clock=lambda: now[0])
    calls = []
    provider = AccessTradeTikTokProvider(client=make_client(calls), cache=cache)
    q = SearchQuery(keywords=["Áo khoác"], price_max=700_000, limit=10)
    provider.search(q)
    provider.search(SearchQuery(keywords=["áo khoác "], price_max=700_000, limit=10))  # cùng từ khoá
    assert len(calls) == 2            # 2 trang lần đầu, lần sau lấy từ cache
    now[0] = 61
    provider.search(q)
    assert len(calls) == 4            # hết hạn -> gọi lại API


def test_stops_after_first_page_when_enough():
    calls = []
    AccessTradeTikTokProvider(client=make_client(calls), cache=TTLCache()).search(
        SearchQuery(keywords=["x"], limit=1))
    assert len(calls) == 1
