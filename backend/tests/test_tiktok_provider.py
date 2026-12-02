"""Test tích hợp provider + token với Postgres thật (bỏ qua nếu DB không chạy)."""
import time
from urllib.parse import parse_qsl

import httpx
import pytest
from sqlalchemy import delete, select

from app.db import SessionLocal, engine, init_db
from app.models import OAuthToken, PriceHistory, Product
from providers.base import SearchQuery
from providers.tiktok import TikTokAffiliateProvider
from tests.test_tiktok import SAMPLE, SECRET
from tiktok.client import TikTokClient
from tiktok.tokens import PROVIDER, exchange_code


@pytest.fixture
def session():
    try:
        engine.connect().close()
    except Exception:
        pytest.skip("Postgres chưa chạy")
    init_db()
    s = SessionLocal()

    def clean():
        s.execute(delete(Product).where(Product.platform == "tiktok"))
        s.execute(delete(OAuthToken).where(OAuthToken.provider == PROVIDER))
        s.commit()

    clean()
    yield s
    clean()
    s.close()


def fake_tiktok(calls):
    now = int(time.time())

    def handler(req: httpx.Request):
        calls.append(req.url.path)
        if req.url.path.startswith("/api/v2/token/"):
            return httpx.Response(200, json={"code": 0, "data": {
                "access_token": "ACCESS_NEW" if "refresh" in req.url.path else "ACCESS",
                "access_token_expire_in": now + 7 * 86400,
                "refresh_token": "REFRESH", "refresh_token_expire_in": now + 365 * 86400,
                "open_id": "creator1", "user_type": 1,
                "granted_scopes": ["creator.affiliate_collaboration.read"]}})
        q = dict(parse_qsl(req.url.query.decode()))
        assert req.headers["x-tts-access-token"].startswith("ACCESS")
        assert "sign" in q
        return httpx.Response(200, json={"code": 0, "data": SAMPLE})

    return TikTokClient("key", SECRET, http=httpx.Client(transport=httpx.MockTransport(handler)))


def test_auth_then_search_caches_products(session):
    calls = []
    client = fake_tiktok(calls)
    tok = exchange_code(session, client, " CODE ")
    assert tok.open_id == "creator1" and tok.scopes == ["creator.affiliate_collaboration.read"]

    items = TikTokAffiliateProvider(session, client).search(
        SearchQuery(keywords=["áo khoác", "trắng"], price_max=700_000, limit=10))
    assert [i["item_id"] for i in items] == ["1729432087292775344"]

    row = session.execute(select(Product).where(Product.platform == "tiktok")).scalar_one()
    assert row.price == 659_000 and row.attributes["commission_rate_pct"] == 12.5
    hist = session.execute(select(PriceHistory).where(PriceHistory.product_id == row.id)).scalars().all()
    assert len(hist) == 1


def test_token_refreshed_when_near_expiry(session):
    calls = []
    client = fake_tiktok(calls)
    exchange_code(session, client, "CODE")
    tok = session.get(OAuthToken, PROVIDER)
    from datetime import datetime, timedelta, timezone
    tok.access_token_expires_at = datetime.now(timezone.utc) + timedelta(hours=2)  # sắp hết hạn
    session.commit()

    TikTokAffiliateProvider(session, client).search(SearchQuery(keywords=["áo"], limit=5))
    assert "/api/v2/token/refresh" in calls
    assert session.get(OAuthToken, PROVIDER).access_token == "ACCESS_NEW"


def test_rejects_non_creator(session):
    def handler(req):
        return httpx.Response(200, json={"code": 0, "data": {"user_type": 0, "access_token": "x"}})
    client = TikTokClient("k", SECRET, http=httpx.Client(transport=httpx.MockTransport(handler)))
    with pytest.raises(RuntimeError, match="creator"):
        exchange_code(session, client, "CODE")
