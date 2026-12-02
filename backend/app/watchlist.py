"""Watchlist: người dùng theo dõi giá sản phẩm (cần đăng nhập).

Điều kiện báo (job alerts kiểm tra hằng ngày):
  - target_price: giá hiện tại <= mức này, hoặc
  - min_drop_pct: giá hiện tại giảm >= x% so với giá lúc bắt đầu theo dõi (price_at_add).
"""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import get_current_user, get_db
from app.models import Product, User, WatchlistItem

MAX_ITEMS_PER_USER = 50
router = APIRouter(prefix="/watchlist", tags=["watchlist"])


class WatchCreate(BaseModel):
    platform: str = Field(pattern="^tiktok$")
    item_id: str = Field(min_length=1, max_length=64)
    target_price: int | None = Field(default=None, gt=0)
    min_drop_pct: int = Field(default=10, ge=1, le=90)


class WatchUpdate(BaseModel):
    target_price: int | None = Field(default=None, gt=0)
    min_drop_pct: int | None = Field(default=None, ge=1, le=90)


class WatchOut(BaseModel):
    id: int
    platform: str
    item_id: str
    name: str
    url: str
    image_url: str | None
    price: int
    price_at_add: int
    change_pct: float          # âm = đã giảm so với lúc bắt đầu theo dõi
    target_price: int | None
    min_drop_pct: int
    last_checked_at: datetime
    created_at: datetime


def _out(w: WatchlistItem, p: Product) -> WatchOut:
    change = round((p.price - w.price_at_add) / w.price_at_add * 100, 1) if w.price_at_add else 0.0
    return WatchOut(id=w.id, platform=p.platform, item_id=p.item_id, name=p.name, url=p.url,
                    image_url=p.image_url, price=p.price, price_at_add=w.price_at_add, change_pct=change,
                    target_price=w.target_price, min_drop_pct=w.min_drop_pct,
                    last_checked_at=p.last_crawled_at, created_at=w.created_at)


def _owned(db: Session, user: User, watch_id: int) -> tuple[WatchlistItem, Product]:
    row = db.execute(select(WatchlistItem, Product).join(Product, Product.id == WatchlistItem.product_id)
                     .where(WatchlistItem.id == watch_id, WatchlistItem.user_id == user.id)).first()
    if row is None:  # không phân biệt "không tồn tại" và "của người khác"
        raise HTTPException(404, "Không tìm thấy mục theo dõi")
    return row


@router.get("", response_model=list[WatchOut])
def list_watch(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.execute(select(WatchlistItem, Product).join(Product, Product.id == WatchlistItem.product_id)
                      .where(WatchlistItem.user_id == user.id).order_by(WatchlistItem.created_at.desc())).all()
    return [_out(w, p) for w, p in rows]


@router.post("", response_model=WatchOut, status_code=201)
def add_watch(body: WatchCreate, response: Response, user: User = Depends(get_current_user),
              db: Session = Depends(get_db)):
    product = db.execute(select(Product).where(Product.platform == body.platform,
                                               Product.item_id == body.item_id).limit(1)).scalar_one_or_none()
    if product is None:
        raise HTTPException(404, "Sản phẩm chưa có trong hệ thống (hãy tìm sản phẩm qua Agent trước)")
    existing = db.execute(select(WatchlistItem).where(WatchlistItem.user_id == user.id,
                                                      WatchlistItem.product_id == product.id)).scalar_one_or_none()
    if existing:  # theo dõi lại -> cập nhật điều kiện, giữ giá gốc lúc bắt đầu theo dõi
        existing.target_price, existing.min_drop_pct = body.target_price, body.min_drop_pct
        db.commit()
        response.status_code = 200
        return _out(existing, product)
    count = db.execute(select(func.count()).where(WatchlistItem.user_id == user.id)).scalar_one()
    if count >= MAX_ITEMS_PER_USER:
        raise HTTPException(400, f"Tối đa {MAX_ITEMS_PER_USER} sản phẩm theo dõi")
    w = WatchlistItem(user_id=user.id, product_id=product.id, target_price=body.target_price,
                      min_drop_pct=body.min_drop_pct, price_at_add=product.price)
    db.add(w)
    db.commit()
    return _out(w, product)


@router.patch("/{watch_id}", response_model=WatchOut)
def update_watch(watch_id: int, body: WatchUpdate, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    w, p = _owned(db, user, watch_id)
    if "target_price" in body.model_fields_set:   # cho phép gửi null để bỏ giá mục tiêu
        w.target_price = body.target_price
    if body.min_drop_pct is not None:
        w.min_drop_pct = body.min_drop_pct
    db.commit()
    return _out(w, p)


@router.delete("/{watch_id}", status_code=204)
def delete_watch(watch_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    w, _ = _owned(db, user, watch_id)
    db.delete(w)
    db.commit()
