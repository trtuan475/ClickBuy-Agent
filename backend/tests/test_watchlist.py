"""Test tài khoản + watchlist + job báo giá với Postgres thật; email ở chế độ thử (ghi file)."""
import email
import email.policy
from datetime import datetime, timezone
from types import SimpleNamespace as NS

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from accesstrade.client import AccessTradeClient
from app import main
from app.auth import create_token
from app.db import SessionLocal, engine
from app.models import Notification, PriceHistory, Product, User
from ingest.storage import upsert_products
from jobs.mailer import Mailer
from jobs.prices import evaluate, refresh_tiktok, send_alerts
from tests.test_accesstrade import product as tiktok_raw

EMAILS = ["wl-a@example.com", "wl-b@example.com"]
PLATFORM_ITEMS = [("tiktok", "9900000000000000001"), ("tiktok", "9900000000000000002")]


@pytest.fixture
def db():
    try:
        engine.connect().close()
    except Exception:
        pytest.skip("Postgres chưa chạy")
    s = SessionLocal()

    def clean():
        s.execute(delete(User).where(User.email.in_(EMAILS)))
        for plat, item in PLATFORM_ITEMS:
            s.execute(delete(Product).where(Product.platform == plat, Product.item_id == item))
        s.commit()

    clean()
    upsert_products(s, [
        {"platform": "tiktok", "shop_id": "", "item_id": PLATFORM_ITEMS[0][1], "name": "Áo khoác test",
         "price": 500_000, "url": f"https://shop.tiktok.com/view/product/{PLATFORM_ITEMS[0][1]}"},
        {"platform": "tiktok", "shop_id": "", "item_id": PLATFORM_ITEMS[1][1], "name": "Váy test",
         "price": 300_000, "url": f"https://shop.tiktok.com/view/product/{PLATFORM_ITEMS[1][1]}"},
    ])
    yield s
    clean()
    s.close()


@pytest.fixture
def api(db):
    with TestClient(main.app) as c:
        yield c


def register(api, email_addr, pw="matkhau123"):
    r = api.post("/auth/register", json={"email": email_addr, "password": pw})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


# ---------- tài khoản ----------

def test_register_login_me(api):
    h = register(api, "WL-A@Example.com")                         # email lưu chữ thường
    assert api.get("/auth/me", headers=h).json()["email"] == "wl-a@example.com"
    assert api.post("/auth/register", json={"email": "wl-a@example.com", "password": "khac12345"}).status_code == 409
    assert api.post("/auth/login", json={"email": "wl-a@example.com", "password": "saimatkhau"}).status_code == 401
    assert api.post("/auth/login", json={"email": "wl-a@example.com", "password": "matkhau123"}).status_code == 200
    assert api.post("/auth/register", json={"email": "wl-b@example.com", "password": "ngan"}).status_code == 422
    assert api.get("/auth/me").status_code == 401
    assert api.get("/auth/me", headers={"Authorization": "Bearer abc.def.ghi"}).status_code == 401


def test_expired_token_rejected(api, db):
    register(api, EMAILS[0])
    uid = db.execute(select(User.id).where(User.email == EMAILS[0])).scalar_one()
    old = create_token(uid, now=datetime(2020, 1, 1, tzinfo=timezone.utc))
    assert api.get("/auth/me", headers={"Authorization": f"Bearer {old}"}).status_code == 401


# ---------- watchlist ----------

def test_watchlist_crud_and_ownership(api):
    a, b = register(api, EMAILS[0]), register(api, EMAILS[1])
    item = PLATFORM_ITEMS[0][1]
    r = api.post("/watchlist", headers=a, json={"platform": "tiktok", "item_id": item, "target_price": 450_000})
    assert r.status_code == 201 and r.json()["price_at_add"] == 500_000
    wid = r.json()["id"]
    # thêm lại -> cập nhật điều kiện, không tạo bản ghi mới
    r = api.post("/watchlist", headers=a, json={"platform": "tiktok", "item_id": item, "min_drop_pct": 20})
    assert r.status_code == 200 and r.json()["id"] == wid and r.json()["min_drop_pct"] == 20
    assert [w["id"] for w in api.get("/watchlist", headers=a).json()] == [wid]

    assert api.post("/watchlist", headers=a, json={"platform": "tiktok", "item_id": "khong-co"}).status_code == 404
    assert api.get("/watchlist").status_code == 401
    # người khác không thấy / không sửa / không xoá được
    assert api.get("/watchlist", headers=b).json() == []
    assert api.patch(f"/watchlist/{wid}", headers=b, json={"min_drop_pct": 5}).status_code == 404
    assert api.delete(f"/watchlist/{wid}", headers=b).status_code == 404

    assert api.patch(f"/watchlist/{wid}", headers=a, json={"target_price": None}).json()["target_price"] is None
    assert api.delete(f"/watchlist/{wid}", headers=a).status_code == 204
    assert api.get("/watchlist", headers=a).json() == []


# ---------- điều kiện báo ----------

def test_evaluate_rules():
    w = NS(price_at_add=500_000, target_price=450_000, min_drop_pct=10)
    assert evaluate(w, NS(price=460_000)) is None                    # giảm 8%, chưa tới mục tiêu
    assert evaluate(w, NS(price=450_000))[0] == "target_hit"
    assert evaluate(NS(price_at_add=500_000, target_price=None, min_drop_pct=10), NS(price=449_000)) == \
        ("price_drop", pytest.approx(10.2))
    assert evaluate(NS(price_at_add=500_000, target_price=None, min_drop_pct=10), NS(price=520_000)) is None


def set_price(db, item_id, price):
    upsert_products(db, [{"platform": "tiktok", "shop_id": "", "item_id": item_id, "name": "Áo khoác test",
                          "price": price, "url": f"https://shop.tiktok.com/view/product/{item_id}"}])


def test_alerts_sent_once_per_price_level(api, db, tmp_path):
    h = register(api, EMAILS[0])
    item = PLATFORM_ITEMS[0][1]
    api.post("/watchlist", headers=h, json={"platform": "tiktok", "item_id": item, "target_price": 450_000})
    mailer = Mailer(host="", outbox=tmp_path)

    assert send_alerts(db, mailer)["alerts"] == 0                   # giá vẫn 500k
    set_price(db, item, 440_000)
    stats = send_alerts(db, mailer)
    assert stats == {"alerts": 1, "sent": 1, "failed": 0, "dry_run": True}
    msg = email.message_from_bytes(next(tmp_path.glob("*.eml")).read_bytes(), policy=email.policy.default)
    assert msg["To"] == EMAILS[0] and "440.000đ" in msg["Subject"]
    assert send_alerts(db, mailer)["alerts"] == 0                   # cùng mức giá -> không gửi lại
    set_price(db, item, 420_000)
    assert send_alerts(db, mailer)["sent"] == 1                     # giảm tiếp -> báo tiếp
    kinds = db.execute(select(Notification.kind).join(User).where(User.email == EMAILS[0])).scalars().all()
    assert kinds == ["target_hit", "target_hit"]


def test_failed_email_is_retried_next_run(api, db, tmp_path):
    h = register(api, EMAILS[0])
    item = PLATFORM_ITEMS[1][1]
    api.post("/watchlist", headers=h, json={"platform": "tiktok", "item_id": item, "min_drop_pct": 10})
    set_price(db, item, 200_000)

    class Broken(Mailer):
        def send(self, *a, **k):
            raise OSError("smtp down")

    assert send_alerts(db, Broken(host="", outbox=tmp_path))["failed"] == 1
    assert send_alerts(db, Mailer(host="", outbox=tmp_path))["sent"] == 1   # lần sau gửi lại được


# ---------- cập nhật giá TikTok ----------

def test_refresh_tiktok_updates_watched_prices(api, db):
    h = register(api, EMAILS[0])
    item = PLATFORM_ITEMS[0][1]
    api.post("/watchlist", headers=h, json={"platform": "tiktok", "item_id": item})
    seen = []

    def handler(req: httpx.Request):
        seen.append(req.url.params.get_list("product_ids"))
        return httpx.Response(200, json={"status": True, "data": {"products": [
            tiktok_raw(item, "Áo khoác test", 399_000, 399_000)]}})

    client = AccessTradeClient("T", http=httpx.Client(transport=httpx.MockTransport(handler)))
    stats = refresh_tiktok(db, client, delay=0)
    assert seen == [[item]] and stats["updated"] == 1 and stats["missing"] == 0
    db.expire_all()
    p = db.execute(select(Product).where(Product.item_id == item)).scalar_one()
    assert p.price == 399_000
    assert db.execute(select(PriceHistory.price).where(PriceHistory.product_id == p.id)
                      .order_by(PriceHistory.id)).scalars().all() == [500_000, 399_000]
