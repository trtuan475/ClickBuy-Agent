"""Test TikTok client không cần mạng: dùng httpx.MockTransport giả lập server TikTok."""
import hashlib
import hmac
import json
import time
from urllib.parse import parse_qsl, urlparse

import httpx
import pytest

from tiktok.client import TikTokAPIError, TikTokClient
from tiktok.products import SEARCH_PATH, normalize_search_response
from tiktok.signing import build_sign_string, sign

SECRET = "test_secret"

# Response mẫu theo đúng schema trong tài liệu, giá VND
SAMPLE = {
    "products": [
        {
            "id": "1729432087292775344", "title": "Áo khoác gió nữ màu trắng",
            "has_inventory": True, "units_sold": 2310, "sale_region": "VN",
            "main_image_url": "https://p16-oec-va.ibyteimg.com/x.webp",
            "detail_link": "https://shop.tiktok.com/view/product/1729432087292775344?region=VN",
            "shop": {"name": "Shop Thời Trang A"},
            "original_price": {"currency": "VND", "minimum_amount": "899000", "maximum_amount": "950000.00"},
            "sales_price": {"currency": "VND", "minimum_amount": "659000", "maximum_amount": "699000"},
            "commission": {"rate": 1250, "currency": "VND", "amount": "82375"},
            "category_chains": [
                {"id": "1", "local_name": "Trang phục nữ", "is_leaf": False},
                {"id": "2", "local_name": "Áo khoác", "is_leaf": True, "parent_id": "1"},
            ],
        },
        {"id": "2", "title": "Không có giá"},
        {"id": "1729432087292775344", "title": "trùng", "sales_price": {"minimum_amount": "1"}},
    ],
    "next_page_token": "", "total_count": 2,
}


def test_sign_string_follows_docs():
    s = build_sign_string("/a/b", {"timestamp": 2, "app_key": "k", "sign": "x", "access_token": "t"},
                          '{"q":1}', SECRET)
    # bỏ sign & access_token, sort key: app_key < timestamp, nối path + params + body, bọc secret
    assert s == 'test_secret/a/bapp_keyktimestamp2{"q":1}test_secret'
    assert sign("/a/b", {"timestamp": 2, "app_key": "k"}, '{"q":1}', SECRET) == hmac.new(
        SECRET.encode(), s.encode(), hashlib.sha256).hexdigest()


def test_request_signature_matches_sent_body():
    seen = {}

    def handler(req: httpx.Request):
        q = dict(parse_qsl(req.url.query.decode()))
        body = req.content.decode()
        seen.update(q=q, body=body, token=req.headers["x-tts-access-token"])
        expected = sign(req.url.path, {k: v for k, v in q.items() if k != "sign"}, body, SECRET)
        assert q["sign"] == expected  # server tự tính lại chữ ký và so khớp
        return httpx.Response(200, json={"code": 0, "data": SAMPLE})

    c = TikTokClient("key1", SECRET, http=httpx.Client(transport=httpx.MockTransport(handler)))
    data = c.request("POST", SEARCH_PATH, "TOKEN", query={"page_size": 20, "page_token": None},
                     body={"title_keywords": ["áo khoác", "trắng"]})
    assert data["total_count"] == 2
    assert seen["token"] == "TOKEN"
    assert "page_token" not in seen["q"]            # bỏ param None
    assert abs(int(seen["q"]["timestamp"]) - time.time()) < 5
    assert json.loads(seen["body"]) == {"title_keywords": ["áo khoác", "trắng"]}


def test_api_error_raises():
    c = TikTokClient("k", SECRET, http=httpx.Client(transport=httpx.MockTransport(
        lambda r: httpx.Response(200, json={"code": 105001, "message": "Invalid credentials", "request_id": "r"}))))
    with pytest.raises(TikTokAPIError, match="105001"):
        c.request("POST", SEARCH_PATH, "T", body={})


def test_normalize():
    items = normalize_search_response(SAMPLE, keyword="áo khoác trắng")
    assert len(items) == 1                         # bỏ sp không giá + bỏ trùng id
    p = items[0]
    assert p["platform"] == "tiktok" and p["item_id"] == "1729432087292775344"
    assert p["price"] == 659_000 and p["price_max"] == 699_000
    assert p["price_before_discount"] == 899_000 and p["discount_pct"] == 27
    assert p["category"] == "Áo khoác"
    assert p["sold"] == 2310 and p["shop_name"] == "Shop Thời Trang A"
    assert p["url"].startswith("https://shop.tiktok.com/view/product/")
    assert p["attributes"]["commission_rate_pct"] == 12.5
    assert p["rating"] is None


def test_token_exchange_uses_authorized_code_grant():
    def handler(req):
        q = dict(parse_qsl(urlparse(str(req.url)).query))
        assert req.url.path == "/api/v2/token/get"
        assert q["grant_type"] == "authorized_code" and q["auth_code"] == "CODE"
        return httpx.Response(200, json={"code": 0, "data": {"access_token": "A", "user_type": 1}})

    c = TikTokClient("k", SECRET, http=httpx.Client(transport=httpx.MockTransport(handler)))
    assert c.get_token("CODE")["access_token"] == "A"
