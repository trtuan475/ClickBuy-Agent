"""Ghi sản phẩm vào DB theo lô: upsert theo (platform, shop_id, item_id) + ghi lịch sử giá.

Mỗi lô (BATCH_SIZE sản phẩm) chỉ tốn 4 truy vấn: upsert hàng loạt, lấy điểm giá gần nhất,
lấy danh sách SP đang được theo dõi, chèn lịch sử giá. Quan trọng khi DB ở cloud (độ trễ ~50ms/truy vấn):
vài nghìn SP chỉ tốn vài chục truy vấn.

Quy tắc ghi lịch sử giá (để DB vừa gói free):
  - Sản phẩm mới -> ghi điểm đầu tiên.
  - Giá (hoặc trạng thái flash sale) đổi -> ghi.
  - Giá không đổi -> chỉ ghi nếu sản phẩm đang nằm trong watchlist của ai đó
    và điểm gần nhất đã cũ >= 1 ngày (để biểu đồ của người theo dõi liên tục).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import insert as sa_insert, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import PriceHistory, Product, WatchlistItem

WATCHED_HEARTBEAT = timedelta(days=1)
BATCH_SIZE = 500

# Các cột được cập nhật khi nạp lại (không ghi đè first_seen_at, embedding...)
_UPDATABLE = [
    "name", "brand", "price", "price_min", "price_max", "price_before_discount",
    "discount_pct", "is_flash_sale", "rating", "rating_count", "sold", "image_url",
    "images", "url", "shop_name", "shop_location", "is_mall", "raw", "category", "attributes",
]


def _key(p: dict) -> tuple:
    return (p["platform"], p.get("shop_id", ""), str(p["item_id"]))


def upsert_products(session: Session, products: list[dict]) -> dict:
    stats = {"upserted": 0, "history_points": 0}
    now = datetime.now(timezone.utc)

    # bỏ trùng trong cùng lô (Postgres không cho ON CONFLICT cập nhật 1 dòng 2 lần), giữ bản sau cùng
    unique = list({_key(p): {**p, "shop_id": p.get("shop_id", "")} for p in products}.values())
    # gom theo tập cột: INSERT nhiều dòng cần mọi dòng cùng tập cột
    groups: dict[frozenset, list[dict]] = {}
    for p in unique:
        groups.setdefault(frozenset(p), []).append(p)

    for cols, rows in groups.items():
        for i in range(0, len(rows), BATCH_SIZE):
            batch = rows[i:i + BATCH_SIZE]
            stats["history_points"] += _upsert_batch(session, batch, cols, now)
            stats["upserted"] += len(batch)
    session.commit()
    return stats


def _upsert_batch(session: Session, batch: list[dict], cols: frozenset, now: datetime) -> int:
    stmt = insert(Product).values([{**p, "last_crawled_at": now} for p in batch])
    stmt = stmt.on_conflict_do_update(
        constraint="uq_product_platform_item",
        # chỉ cập nhật cột mà nguồn này thực sự cung cấp (không xoá dữ liệu nguồn khác đã bổ sung)
        set_={**{c: stmt.excluded[c] for c in _UPDATABLE if c in cols}, "last_crawled_at": now},
    ).returning(Product.id, Product.platform, Product.shop_id, Product.item_id)
    ids = {(r.platform, r.shop_id, r.item_id): r.id for r in session.execute(stmt)}
    pid_of = {_key(p): ids[_key(p)] for p in batch}
    all_ids = list(pid_of.values())

    last = {r.product_id: r for r in session.execute(
        select(PriceHistory.product_id, PriceHistory.price, PriceHistory.is_flash_sale,
               PriceHistory.recorded_at)
        .where(PriceHistory.product_id.in_(all_ids))
        .distinct(PriceHistory.product_id)
        .order_by(PriceHistory.product_id, PriceHistory.recorded_at.desc())
    )}
    stale_ids = [pid for pid, r in last.items() if now - r.recorded_at >= WATCHED_HEARTBEAT]
    watched = set(session.execute(
        select(WatchlistItem.product_id).where(WatchlistItem.product_id.in_(stale_ids)).group_by(WatchlistItem.product_id)
    ).scalars()) if stale_ids else set()

    points = []
    for p in batch:
        pid = pid_of[_key(p)]
        if _should_record(last.get(pid), p, now, pid in watched):
            points.append({"product_id": pid, "price": p["price"],
                           "price_before_discount": p.get("price_before_discount"),
                           "is_flash_sale": p.get("is_flash_sale", False), "recorded_at": now})
    if points:
        session.execute(sa_insert(PriceHistory), points)
    return len(points)


def _should_record(last, p: dict, now: datetime, watched: bool) -> bool:
    if last is None:
        return True
    if last.price != p["price"] or last.is_flash_sale != p.get("is_flash_sale", False):
        return True
    return watched and now - last.recorded_at >= WATCHED_HEARTBEAT
