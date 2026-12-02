"""Test tích hợp với Postgres thật (docker compose up -d). Tự bỏ qua nếu DB không chạy."""
from datetime import timedelta

import pytest
from sqlalchemy import delete, select, update

from app.db import SessionLocal, engine, init_db
from app.models import PriceHistory, Product, User, WatchlistItem
from ingest.storage import upsert_products

PLATFORM = "test"


def make(item_id: str, price: int) -> dict:
    return {"platform": PLATFORM, "shop_id": "", "item_id": item_id, "name": f"SP {item_id}",
            "price": price, "url": f"https://example.test/{item_id}"}


@pytest.fixture
def session():
    try:
        engine.connect().close()
    except Exception:
        pytest.skip("Postgres chưa chạy")
    init_db()
    s = SessionLocal()

    def clean():
        s.execute(delete(Product).where(Product.platform == PLATFORM))
        s.execute(delete(User).where(User.email == "storage-test@example.test"))
        s.commit()

    clean()
    yield s
    clean()
    s.close()


def history(session, pid):
    return session.execute(
        select(PriceHistory.price).where(PriceHistory.product_id == pid).order_by(PriceHistory.id)
    ).scalars().all()


def age_history(session, pid, days=2):
    """Giả lập điểm giá gần nhất đã cũ."""
    session.execute(update(PriceHistory).where(PriceHistory.product_id == pid)
                    .values(recorded_at=PriceHistory.recorded_at - timedelta(days=days)))
    session.commit()


def test_upsert_is_idempotent_and_tracks_price_changes(session):
    upsert_products(session, [make("111", 159_000), make("222", 99_000)])
    upsert_products(session, [make("111", 159_000), make("222", 99_000)])  # giá không đổi
    rows = session.execute(select(Product).where(Product.platform == PLATFORM)).scalars().all()
    assert len(rows) == 2
    pid = next(r.id for r in rows if r.item_id == "111")
    assert history(session, pid) == [159_000]

    upsert_products(session, [make("111", 139_000)])  # giá giảm -> ghi thêm điểm
    assert history(session, pid) == [159_000, 139_000]
    session.expire_all()
    assert session.get(Product, pid).price == 139_000


def test_unchanged_price_recorded_daily_only_when_watched(session):
    upsert_products(session, [make("333", 200_000)])
    pid = session.execute(select(Product.id).where(Product.item_id == "333",
                                                   Product.platform == PLATFORM)).scalar_one()
    age_history(session, pid)
    upsert_products(session, [make("333", 200_000)])
    assert history(session, pid) == [200_000]          # không ai theo dõi -> không ghi

    user = User(email="storage-test@example.test", password_hash="x")
    session.add(user)
    session.flush()
    session.add(WatchlistItem(user_id=user.id, product_id=pid, price_at_add=200_000))
    session.commit()
    upsert_products(session, [make("333", 200_000)])
    assert history(session, pid) == [200_000, 200_000]  # đang được theo dõi + cũ >= 1 ngày -> ghi
    upsert_products(session, [make("333", 200_000)])
    assert history(session, pid) == [200_000, 200_000]  # vừa ghi hôm nay -> không ghi nữa


def test_batch_with_duplicates_and_many_rows(session):
    rows = [make(str(1000 + i), 10_000 + i) for i in range(1200)]   # > BATCH_SIZE -> nhiều lô
    rows.append(make("1000", 99_999))                                 # trùng key trong lô -> lấy bản sau
    stats = upsert_products(session, rows)
    assert stats["upserted"] == 1200 and stats["history_points"] == 1200
    p = session.execute(select(Product).where(Product.platform == PLATFORM, Product.item_id == "1000")).scalar_one()
    assert p.price == 99_999
