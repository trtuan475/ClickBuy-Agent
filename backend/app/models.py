"""Schema DB.

Nguyên tắc:
- Giá lưu bằng số nguyên VND (không dùng float để tránh sai số).
- `products` giữ trạng thái MỚI NHẤT; `price_history` giữ mọi lần ghi nhận giá.
- Thuộc tính thời trang (chất liệu, màu, kiểu dáng...) chưa cố định -> để trong JSONB `attributes`.
- Embedding để nullable: lúc lưu sản phẩm chưa có, sẽ điền sau nếu cần.
"""
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger, Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text,
    UniqueConstraint, func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.config import settings
from app.db import Base


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint("platform", "shop_id", "item_id", name="uq_product_platform_item"),
        Index("ix_products_category_price", "category", "price"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    platform: Mapped[str] = mapped_column(String(20))            # 'tiktok' (thiết kế sẵn cho nhiều sàn)
    item_id: Mapped[str] = mapped_column(String(40))             # id sản phẩm trên sàn
    shop_id: Mapped[str] = mapped_column(String(40))

    name: Mapped[str] = mapped_column(Text)
    brand: Mapped[str | None] = mapped_column(String(200))
    category: Mapped[str | None] = mapped_column(String(100))    # danh mục chuẩn hoá của hệ thống
    keyword: Mapped[str | None] = mapped_column(String(200))     # từ khoá đã tìm ra sản phẩm này

    price: Mapped[int] = mapped_column(BigInteger)               # giá hiện tại (VND)
    price_min: Mapped[int | None] = mapped_column(BigInteger)    # giá thấp nhất giữa các phân loại
    price_max: Mapped[int | None] = mapped_column(BigInteger)
    price_before_discount: Mapped[int | None] = mapped_column(BigInteger)
    discount_pct: Mapped[int | None] = mapped_column(Integer)
    is_flash_sale: Mapped[bool] = mapped_column(Boolean, default=False)

    rating: Mapped[float | None] = mapped_column(Float)
    rating_count: Mapped[int | None] = mapped_column(Integer)
    sold: Mapped[int | None] = mapped_column(Integer)            # lượt bán (tháng/lịch sử tuỳ sàn)

    image_url: Mapped[str | None] = mapped_column(Text)
    images: Mapped[list] = mapped_column(JSONB, default=list)
    url: Mapped[str] = mapped_column(Text)

    shop_name: Mapped[str | None] = mapped_column(String(200))
    shop_location: Mapped[str | None] = mapped_column(String(100))
    is_mall: Mapped[bool] = mapped_column(Boolean, default=False)

    attributes: Mapped[dict] = mapped_column(JSONB, default=dict)
    raw: Mapped[dict] = mapped_column(JSONB, default=dict)       # JSON gốc, để debug/chuẩn hoá lại

    text_embedding = mapped_column(Vector(settings.text_embed_dim), nullable=True)
    image_embedding = mapped_column(Vector(settings.image_embed_dim), nullable=True)

    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_crawled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    price_history: Mapped[list["PriceHistory"]] = relationship(back_populates="product")


class PriceHistory(Base):
    __tablename__ = "price_history"
    __table_args__ = (Index("ix_price_history_product_time", "product_id", "recorded_at"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"))
    price: Mapped[int] = mapped_column(BigInteger)
    price_before_discount: Mapped[int | None] = mapped_column(BigInteger)
    is_flash_sale: Mapped[bool] = mapped_column(Boolean, default=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    product: Mapped[Product] = relationship(back_populates="price_history")


class Review(Base):
    __tablename__ = "reviews"
    __table_args__ = (UniqueConstraint("product_id", "external_id", name="uq_review_external"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), index=True)
    external_id: Mapped[str] = mapped_column(String(40))
    rating: Mapped[int] = mapped_column(Integer)
    content: Mapped[str | None] = mapped_column(Text)
    variation: Mapped[str | None] = mapped_column(String(200))   # phân loại đã mua (màu/size)
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ReviewSummary(Base):
    """Cache kết quả LLM tóm tắt review -> không gọi lại LLM mỗi lần xem."""
    __tablename__ = "review_summaries"

    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), primary_key=True)
    summary: Mapped[dict] = mapped_column(JSONB)                 # {pros, cons, themes, quotes}
    review_count: Mapped[int] = mapped_column(Integer)
    model: Mapped[str] = mapped_column(String(100))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class UserProfile(Base):
    """Số đo người dùng tự lưu để tư vấn size (không bắt buộc, xoá được)."""
    __tablename__ = "user_profiles"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    height_cm: Mapped[int | None] = mapped_column(Integer)
    weight_kg: Mapped[int | None] = mapped_column(Integer)
    gender: Mapped[str | None] = mapped_column(String(10))            # "nam" | "nữ"
    fit_pref: Mapped[str | None] = mapped_column(String(10))          # kiểu mặc ưa thích: "ôm" | "vừa" | "rộng"
    chest_cm: Mapped[int | None] = mapped_column(Integer)             # số đo chi tiết, không bắt buộc
    waist_cm: Mapped[int | None] = mapped_column(Integer)
    hip_cm: Mapped[int | None] = mapped_column(Integer)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(),
                                                 onupdate=func.now())


class Conversation(Base):
    """Cuộc trò chuyện đã lưu: tin nhắn để hiển thị lại + trạng thái Agent để hỏi tiếp.

    Chủ sở hữu: tài khoản (user_id) hoặc trình duyệt chưa đăng nhập (client_id ngẫu nhiên do trình duyệt tạo).
    Không lưu ảnh người dùng gửi.
    """
    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    client_id: Mapped[str | None] = mapped_column(String(64), index=True)
    title: Mapped[str] = mapped_column(String(200))
    messages: Mapped[list] = mapped_column(JSONB, default=list)        # tin nhắn hiển thị trên UI
    agent_state: Mapped[dict] = mapped_column(JSONB, default=dict)     # lịch sử LLM + mã P1, P2...
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)


class WatchlistItem(Base):
    __tablename__ = "watchlist"
    __table_args__ = (UniqueConstraint("user_id", "product_id", name="uq_watch_user_product"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), index=True)
    target_price: Mapped[int | None] = mapped_column(BigInteger)        # báo khi giá <= mức này
    min_drop_pct: Mapped[int] = mapped_column(Integer, default=10)      # hoặc khi giảm >= x%
    notify_flash_sale: Mapped[bool] = mapped_column(Boolean, default=True)
    price_at_add: Mapped[int] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class OAuthToken(Base):
    """Token uỷ quyền của tài khoản dùng để gọi API sàn (vd creator TikTok của admin).

    Đây là bí mật: chỉ backend đọc, không trả ra API/giao diện.
    """
    __tablename__ = "oauth_tokens"

    provider: Mapped[str] = mapped_column(String(20), primary_key=True)   # 'tiktok'
    open_id: Mapped[str] = mapped_column(String(64))
    user_type: Mapped[int | None] = mapped_column(Integer)                 # 1 = creator
    access_token: Mapped[str] = mapped_column(Text)
    access_token_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    refresh_token: Mapped[str] = mapped_column(Text)
    refresh_token_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    scopes: Mapped[list] = mapped_column(JSONB, default=list)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(),
                                                 onupdate=func.now())


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(30))                # price_drop | target_hit | flash_sale | lowest_30d
    payload: Mapped[dict] = mapped_column(JSONB, default=dict)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
