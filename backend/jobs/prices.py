"""Job theo dõi giá: cập nhật giá SP trong watchlist rồi gửi email khi đạt điều kiện.

Chạy hằng ngày (cron), theo thứ tự:
  1. refresh_tiktok     — tra lại giá các SP TikTok đang được theo dõi (theo product_ids, 20 SP/lần)
  2. send_alerts        — so điều kiện từng mục watchlist, gửi email, ghi bảng notifications

Chống gửi trùng: chỉ báo lại cùng 1 SP cho cùng 1 người khi giá xuống THẤP HƠN lần báo trước.
"""
from __future__ import annotations

import html
import logging
import time
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from accesstrade.client import PAGE_SIZE_MAX, AccessTradeClient
from app.config import settings
from app.models import Notification, Product, User, WatchlistItem
from ingest.storage import upsert_products
from jobs.mailer import Mailer
from providers.accesstrade import normalize_feed

log = logging.getLogger(__name__)
REQUEST_DELAY = 1.2  # API ~1 request/giây


def refresh_tiktok(session: Session, client: AccessTradeClient | None = None,
                   delay: float = REQUEST_DELAY) -> dict:
    client = client or AccessTradeClient()
    ids = session.execute(
        select(Product.item_id).join(WatchlistItem, WatchlistItem.product_id == Product.id)
        .where(Product.platform == "tiktok").distinct()
    ).scalars().all()
    stats = {"watched": len(ids), "updated": 0, "missing": 0, "history_points": 0}
    for i in range(0, len(ids), PAGE_SIZE_MAX):
        if i:
            time.sleep(delay)
        batch = ids[i:i + PAGE_SIZE_MAX]
        products = normalize_feed(client.tiktok_by_ids(batch))
        found = {p["item_id"] for p in products}
        stats["missing"] += len(set(batch) - found)  # SP ngừng bán / rời chương trình affiliate
        if products:
            r = upsert_products(session, products)
            stats["updated"] += r["upserted"]
            stats["history_points"] += r["history_points"]
    return stats


@dataclass
class Alert:
    kind: str          # target_hit | price_drop
    watch: WatchlistItem
    product: Product
    user: User
    drop_pct: float


def evaluate(w: WatchlistItem, p: Product) -> tuple[str, float] | None:
    """Điều kiện báo của 1 mục watchlist. Trả (kind, % giảm) hoặc None."""
    drop = (w.price_at_add - p.price) / w.price_at_add * 100 if w.price_at_add else 0.0
    if w.target_price and p.price <= w.target_price:
        return "target_hit", drop
    if w.min_drop_pct and drop >= w.min_drop_pct:
        return "price_drop", drop
    return None


def find_alerts(session: Session) -> list[Alert]:
    rows = session.execute(
        select(WatchlistItem, Product, User)
        .join(Product, Product.id == WatchlistItem.product_id)
        .join(User, User.id == WatchlistItem.user_id)
    ).all()
    alerts = []
    for w, p, u in rows:
        hit = evaluate(w, p)
        if not hit:
            continue
        last = session.execute(
            select(Notification).where(Notification.user_id == u.id, Notification.product_id == p.id,
                                       Notification.kind.in_(["target_hit", "price_drop"]))
            .order_by(Notification.created_at.desc()).limit(1)
        ).scalar_one_or_none()
        if last and p.price >= int(last.payload.get("price", 0)):
            continue  # đã báo ở mức giá này (hoặc thấp hơn) rồi
        alerts.append(Alert(hit[0], w, p, u, round(hit[1], 1)))
    return alerts


def _vnd(v: int) -> str:
    return f"{v:,}đ".replace(",", ".")


def render_email(a: Alert) -> tuple[str, str, str]:
    p, w = a.product, a.watch
    platform = "TikTok Shop"
    if a.kind == "target_hit":
        subject = f"Đạt giá mục tiêu: {p.name[:60]} còn {_vnd(p.price)}"
        reason = f"Giá hiện tại {_vnd(p.price)} đã chạm mức bạn đặt ({_vnd(w.target_price)})."
    else:
        subject = f"Giảm {a.drop_pct:g}%: {p.name[:60]} còn {_vnd(p.price)}"
        reason = f"Giá giảm {a.drop_pct:g}% so với lúc bạn bắt đầu theo dõi ({_vnd(w.price_at_add)})."
    manage = f"{settings.app_base_url.rstrip('/')}/watchlist"
    text = (f"{p.name}\n{reason}\nSàn: {platform}\nXem sản phẩm: {p.url}\n\n"
            f"Quản lý danh sách theo dõi: {manage}\n"
            "Giá có thể thay đổi bất kỳ lúc nào; kiểm tra lại trên trang sản phẩm trước khi mua.")
    e = html.escape
    body = (f"<p><strong>{e(p.name)}</strong></p><p>{e(reason)}</p><p>Sàn: {platform}</p>"
            f'<p><a href="{e(p.url)}">Xem sản phẩm trên {platform}</a></p>'
            f'<p style="color:#666;font-size:13px">Giá có thể thay đổi bất kỳ lúc nào; kiểm tra lại trên trang '
            f'sản phẩm trước khi mua. <a href="{e(manage)}">Quản lý danh sách theo dõi</a></p>')
    return subject, text, body


def send_alerts(session: Session, mailer: Mailer | None = None) -> dict:
    mailer = mailer or Mailer()
    stats = {"alerts": 0, "sent": 0, "failed": 0, "dry_run": mailer.dry_run}
    for a in find_alerts(session):
        stats["alerts"] += 1
        subject, text, body = render_email(a)
        n = Notification(user_id=a.user.id, product_id=a.product.id, kind=a.kind,
                         payload={"price": a.product.price, "drop_pct": a.drop_pct,
                                  "target_price": a.watch.target_price, "dry_run": mailer.dry_run})
        try:
            n.payload["delivery"] = mailer.send(a.user.email, subject, text, body)
            n.sent_at = datetime.now(timezone.utc)
            stats["sent"] += 1
        except Exception as e:  # 1 email lỗi không chặn các email khác; lưu lại để lần sau thử tiếp
            log.exception("gửi email lỗi: %s", a.user.email)
            n.payload["error"] = f"{type(e).__name__}: {e}"[:300]
            stats["failed"] += 1
        if n.sent_at:  # chỉ ghi khi gửi được -> lỗi thì lần chạy sau tự thử lại
            session.add(n)
            session.commit()
    return stats
